"""MLLP (Minimum Lower Layer Protocol) framing, encoding, and incremental decoding.

Standard MLLP framing wraps each HL7 v2 message over TCP as:
    <SB: 0x0B><HL7 payload with CR (0x0D) segment separators><EB: 0x1C><CR: 0x0D>
"""

import asyncio
from collections import deque

SB: bytes = b"\x0b"
EB: bytes = b"\x1c"
CR: bytes = b"\x0d"
MLLP_END: bytes = EB + CR
DEFAULT_MAX_FRAME_BYTES: int = 1_048_576


class MLLPFramingError(ValueError):
    """Raised when an incoming or outgoing MLLP byte stream violates framing rules."""


def normalize_hl7_payload(payload: str) -> str:
    """Normalize line endings in an HL7 v2 message to CR (0x0D) segment separators."""
    normalized = payload.replace("\r\n", "\r").replace("\n", "\r").strip("\r")
    if not normalized:
        return ""
    return f"{normalized}\r"


def encode_mllp_frame(
    payload: str | bytes,
    *,
    encoding: str = "utf-8",
    normalize_endings: bool = True,
) -> bytes:
    """Wrap an HL7 v2 payload inside MLLP start/end frame markers."""
    if isinstance(payload, str):
        text = normalize_hl7_payload(payload) if normalize_endings else payload
        payload_bytes = text.encode(encoding)
    else:
        payload_bytes = payload

    if not payload_bytes.strip(b"\r\n\t "):
        raise MLLPFramingError("MLLP payload cannot be empty.")
    if SB in payload_bytes or EB in payload_bytes:
        raise MLLPFramingError("MLLP payload must not contain framing control bytes (0x0B/0x1C).")

    return SB + payload_bytes + MLLP_END


def decode_mllp_frame(frame: bytes, *, encoding: str = "utf-8") -> str:
    """Validate and unwrap a complete MLLP frame into decoded HL7 text."""
    if not frame.startswith(SB) or not frame.endswith(MLLP_END):
        raise MLLPFramingError("MLLP frame must begin with 0x0B and end with 0x1C 0x0D.")

    body = frame[len(SB) : -len(MLLP_END)]
    if SB in body or EB in body:
        raise MLLPFramingError("MLLP frame contains unexpected nested control bytes.")
    if not body.strip(b"\r\n\t "):
        raise MLLPFramingError("MLLP frame payload cannot be empty.")

    return body.decode(encoding, errors="replace")


class MLLPFrameDecoder:
    """Incremental stateful parser extracting complete MLLP frames from TCP byte chunks."""

    def __init__(
        self,
        *,
        max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
        encoding: str = "utf-8",
    ) -> None:
        if max_frame_bytes <= 0:
            raise ValueError("max_frame_bytes must be positive.")
        self.max_frame_bytes = max_frame_bytes
        self.encoding = encoding
        self._buffer = bytearray()
        self._in_frame = False

    @property
    def has_pending_data(self) -> bool:
        """Return True if any partial frame or unconsumed bytes remain buffered."""
        return self._in_frame or len(self._buffer) > 0

    def reset(self) -> None:
        """Clear buffered bytes and framing state."""
        self._buffer.clear()
        self._in_frame = False

    def feed(self, chunk: bytes) -> list[str]:
        """Consume a TCP byte chunk and return all complete decoded HL7 messages."""
        if chunk:
            self._buffer.extend(chunk)

        frames: list[str] = []
        while self._buffer:
            if not self._in_frame:
                if self._buffer[:1] != SB:
                    self.reset()
                    raise MLLPFramingError(
                        "Unexpected byte stream before MLLP start block (0x0B)."
                    )
                del self._buffer[:1]
                self._in_frame = True

            if len(self._buffer) > self.max_frame_bytes:
                self.reset()
                raise MLLPFramingError(
                    f"MLLP frame exceeds maximum allowed size ({self.max_frame_bytes} bytes)."
                )

            sb_idx = self._buffer.find(SB)
            eb_idx = self._buffer.find(EB)

            if sb_idx != -1 and (eb_idx == -1 or sb_idx < eb_idx):
                self.reset()
                raise MLLPFramingError("Unexpected MLLP start block (0x0B) inside open frame.")

            if eb_idx == -1:
                break

            if eb_idx == len(self._buffer) - 1:
                # 0x1C arrived at the chunk boundary; wait for trailing 0x0D.
                break

            if self._buffer[eb_idx + 1 : eb_idx + 2] != CR:
                self.reset()
                raise MLLPFramingError("MLLP end block (0x1C) must be followed by CR (0x0D).")

            body = bytes(self._buffer[:eb_idx])
            del self._buffer[: eb_idx + 2]
            self._in_frame = False

            if not body.strip(b"\r\n\t "):
                raise MLLPFramingError("Empty MLLP frame received.")

            frames.append(body.decode(self.encoding, errors="replace"))

        return frames

    def finalize(self) -> None:
        """Validate that the stream ended cleanly on a frame boundary."""
        if self.has_pending_data:
            self.reset()
            raise MLLPFramingError("Truncated MLLP frame before connection closed.")


class MLLPConnectionReader:
    """Async stream reader yielding one decoded MLLP message per read_frame() call."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        *,
        max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
        encoding: str = "utf-8",
        read_timeout: float | None = None,
        chunk_size: int = 4096,
    ) -> None:
        self._reader = reader
        self._read_timeout = read_timeout
        self._chunk_size = chunk_size
        self._decoder = MLLPFrameDecoder(max_frame_bytes=max_frame_bytes, encoding=encoding)
        self._pending: deque[str] = deque()

    async def read_frame(self) -> str | None:
        """Read and return the next MLLP-framed message, or None on clean EOF."""
        if self._pending:
            return self._pending.popleft()

        while True:
            read_coro = self._reader.read(self._chunk_size)
            chunk = (
                await asyncio.wait_for(read_coro, timeout=self._read_timeout)
                if self._read_timeout is not None
                else await read_coro
            )
            if chunk == b"":
                self._decoder.finalize()
                return None

            decoded = self._decoder.feed(chunk)
            if decoded:
                self._pending.extend(decoded[1:])
                return decoded[0]


async def write_mllp_frame(
    writer: asyncio.StreamWriter,
    payload: str | bytes,
    *,
    encoding: str = "utf-8",
    normalize_endings: bool = True,
    drain: bool = True,
) -> None:
    """Encode and write a single MLLP-framed message to an asyncio StreamWriter."""
    frame = encode_mllp_frame(
        payload,
        encoding=encoding,
        normalize_endings=normalize_endings,
    )
    writer.write(frame)
    if drain:
        await writer.drain()
