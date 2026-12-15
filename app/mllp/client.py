"""Async MLLP TCP client for persistent and single-message transmissions."""

import asyncio

from app.mllp.framing import (
    DEFAULT_MAX_FRAME_BYTES,
    MLLPConnectionReader,
    MLLPFramingError,
    write_mllp_frame,
)


class MLLPClient:
    """Reusable async TCP client speaking MLLP over a persistent socket connection."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        timeout: float = 5.0,
        max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
        encoding: str = "utf-8",
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.max_frame_bytes = max_frame_bytes
        self.encoding = encoding
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._conn_reader: MLLPConnectionReader | None = None

    @property
    def is_connected(self) -> bool:
        """Return True when the underlying TCP transport is open."""
        return self._writer is not None and not self._writer.is_closing()

    async def connect(self) -> None:
        """Open a TCP connection to the target MLLP server."""
        if self.is_connected:
            return
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port),
            timeout=self.timeout,
        )
        self._conn_reader = MLLPConnectionReader(
            self._reader,
            max_frame_bytes=self.max_frame_bytes,
            encoding=self.encoding,
            read_timeout=self.timeout,
        )

    async def send_and_receive(self, payload: str | bytes) -> str:
        """Send one MLLP-framed HL7 message and return the decoded ACK/NACK reply."""
        if not self.is_connected:
            await self.connect()
        assert self._writer is not None and self._conn_reader is not None

        await write_mllp_frame(self._writer, payload, encoding=self.encoding)
        reply = await self._conn_reader.read_frame()
        if reply is None:
            raise MLLPFramingError("MLLP peer closed connection without sending an ACK reply.")
        return reply

    async def close(self) -> None:
        """Close the underlying TCP socket gracefully."""
        if self._writer is not None:
            if not self._writer.is_closing():
                self._writer.close()
            try:
                await asyncio.wait_for(self._writer.wait_closed(), timeout=self.timeout)
            except (TimeoutError, OSError):
                pass
        self._writer = None
        self._reader = None
        self._conn_reader = None

    async def __aenter__(self) -> "MLLPClient":
        await self.connect()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()


async def send_mllp_message(
    host: str,
    port: int,
    payload: str | bytes,
    *,
    timeout: float = 5.0,
    max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
    encoding: str = "utf-8",
) -> str:
    """Open a connection, transmit a single MLLP message, read the reply, and close."""
    async with MLLPClient(
        host,
        port,
        timeout=timeout,
        max_frame_bytes=max_frame_bytes,
        encoding=encoding,
    ) as client:
        return await client.send_and_receive(payload)
