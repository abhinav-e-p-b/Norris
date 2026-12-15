"""Asyncio MLLP TCP server supporting concurrent connections and multi-message streams."""

import asyncio
import inspect
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from app.config import get_settings
from app.mllp.framing import (
    MLLPConnectionReader,
    MLLPFramingError,
    write_mllp_frame,
)

logger = logging.getLogger(__name__)

MessageHandler = Callable[
    [str, tuple[str, int] | None],
    Awaitable[str | None] | str | None,
]


def _extract_msh_metadata(raw_message: str) -> tuple[str, str, str, str, str, str]:
    """Best-effort extraction of MSH header fields without assuming valid HL7 structure."""
    normalized = raw_message.replace("\r\n", "\r").replace("\n", "\r")
    first_segment = normalized.split("\r", 1)[0]
    if not first_segment.startswith("MSH") or len(first_segment) < 4:
        return ("UNKNOWN", "UNKNOWN", "A01", "UNKNOWN", "P", "2.5")

    sep = first_segment[3]
    fields = first_segment.split(sep)
    # In HL7 MSH, field indices map cleanly when MSH-1 is the separator character:
    # fields[0]='MSH', fields[1]='^~\\&' (MSH-2), fields[2]=MSH-3, ...
    sending_app = fields[2] if len(fields) > 2 and fields[2] else "UNKNOWN"
    sending_fac = fields[3] if len(fields) > 3 and fields[3] else "UNKNOWN"
    msg_type_raw = fields[8] if len(fields) > 8 and fields[8] else ""
    control_id = fields[9] if len(fields) > 9 and fields[9] else "UNKNOWN"
    proc_id = fields[10] if len(fields) > 10 and fields[10] else "P"
    version = fields[11] if len(fields) > 11 and fields[11] else "2.5"

    event = "A01"
    if "^" in msg_type_raw:
        parts = msg_type_raw.split("^")
        if len(parts) > 1 and parts[1]:
            event = parts[1]

    return (sending_app, sending_fac, event, control_id, proc_id, version)


def build_transport_ack(
    raw_message: str,
    *,
    ack_code: str = "AA",
    text: str = "Message received",
    err_code: str | None = None,
    sending_app: str | None = None,
    sending_facility: str | None = None,
) -> str:
    """Build a minimal HL7 v2 ACK/NACK reply for Week 2 MLLP transport verification."""
    settings = get_settings()
    app_name = sending_app or settings.hl7_sending_app
    facility = sending_facility or settings.hl7_sending_facility

    recv_app, recv_fac, event, control_id, proc_id, version = _extract_msh_metadata(raw_message)
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    ack_control_id = f"ACK{uuid.uuid4().hex[:10].upper()}"

    segments = [
        f"MSH|^~\\&|{app_name}|{facility}|{recv_app}|{recv_fac}|{timestamp}||"
        f"ACK^{event}|{ack_control_id}|{proc_id}|{version}",
        f"MSA|{ack_code}|{control_id}|{text}",
    ]
    if err_code:
        segments.append(f"ERR|||{err_code}^^HL70357|E")
    return "\r".join(segments) + "\r"


def default_mllp_handler(raw_message: str, _peer: tuple[str, int] | None) -> str:
    """Week 2 transport handler acknowledging MLLP-framed messages with AA."""
    return build_transport_ack(raw_message, ack_code="AA", text="MLLP frame received")


class MLLPServer:
    """Concurrent asyncio TCP server reading and writing MLLP-framed HL7 messages."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        handler: MessageHandler | None = None,
        *,
        read_timeout: float | None = None,
        max_frame_bytes: int | None = None,
        encoding: str = "utf-8",
    ) -> None:
        settings = get_settings()
        self.host = settings.mllp_host if host is None else host
        self.port = settings.mllp_port if port is None else port
        self.handler = handler or default_mllp_handler
        self.read_timeout = (
            settings.mllp_read_timeout if read_timeout is None else read_timeout
        )
        self.max_frame_bytes = (
            settings.mllp_max_frame_bytes if max_frame_bytes is None else max_frame_bytes
        )
        self.encoding = encoding

        self._server: asyncio.Server | None = None
        self._client_tasks: set[asyncio.Task[None]] = set()
        self._client_writers: set[asyncio.StreamWriter] = set()
        self.messages_received: int = 0

    @property
    def is_serving(self) -> bool:
        """Return True while the server socket is actively listening."""
        return self._server is not None and self._server.is_serving()

    @property
    def address(self) -> tuple[str, int] | None:
        """Return the bound (host, port) tuple once started, or None if stopped."""
        if self._server is None or not self._server.sockets:
            return None
        sockname = self._server.sockets[0].getsockname()
        return (str(sockname[0]), int(sockname[1]))

    @property
    def bound_port(self) -> int | None:
        """Return the active listening TCP port (useful when started with port=0)."""
        addr = self.address
        return addr[1] if addr is not None else None

    async def start(self) -> None:
        """Start listening for incoming MLLP TCP connections."""
        if self._server is not None:
            return
        self._server = await asyncio.start_server(self._on_client_connected, self.host, self.port)
        logger.info("MLLP server listening on %s", self.address)

    async def serve_forever(self) -> None:
        """Start the server if needed and run until cancelled."""
        await self.start()
        assert self._server is not None
        async with self._server:
            await self._server.serve_forever()

    async def stop(self, *, timeout: float = 5.0) -> None:
        """Stop accepting new connections and close active client sessions gracefully."""
        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=timeout)
            except TimeoutError:
                pass
            self._server = None

        for writer in list(self._client_writers):
            if not writer.is_closing():
                writer.close()

        pending = list(self._client_tasks)
        if pending:
            _, still_running = await asyncio.wait(pending, timeout=timeout)
            for task in still_running:
                task.cancel()
            if still_running:
                await asyncio.gather(*still_running, return_exceptions=True)

        self._client_writers.clear()
        self._client_tasks.clear()
        logger.info("MLLP server stopped")

    def _on_client_connected(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.create_task(self._handle_client(reader, writer))
        self._client_tasks.add(task)
        task.add_done_callback(self._client_tasks.discard)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peer_info = writer.get_extra_info("peername")
        peer: tuple[str, int] | None = (
            (str(peer_info[0]), int(peer_info[1])) if isinstance(peer_info, tuple) else None
        )
        self._client_writers.add(writer)
        conn_reader = MLLPConnectionReader(
            reader,
            max_frame_bytes=self.max_frame_bytes,
            encoding=self.encoding,
            read_timeout=self.read_timeout,
        )

        try:
            while True:
                try:
                    raw_message = await conn_reader.read_frame()
                except MLLPFramingError as exc:
                    logger.warning("MLLP framing error from %s: %s", peer, exc)
                    reject_reply = build_transport_ack(
                        "",
                        ack_code="AR",
                        text=str(exc),
                        err_code="100",
                    )
                    await write_mllp_frame(writer, reject_reply, encoding=self.encoding)
                    break
                except TimeoutError:
                    logger.info("Closing idle MLLP connection from %s after timeout", peer)
                    break

                if raw_message is None:
                    break

                self.messages_received += 1
                _, _, event, control_id, _, _ = _extract_msh_metadata(raw_message)
                logger.info(
                    "MLLP message received peer=%s event=%s control_id=%s",
                    peer,
                    event,
                    control_id,
                )

                try:
                    result = self.handler(raw_message, peer)
                    reply = await result if inspect.isawaitable(result) else result
                except Exception:
                    logger.exception(
                        "Unhandled error in MLLP message handler control_id=%s",
                        control_id,
                    )
                    reply = build_transport_ack(
                        raw_message,
                        ack_code="AE",
                        text="Internal server error",
                        err_code="207",
                    )

                if reply is not None:
                    await write_mllp_frame(writer, reply, encoding=self.encoding)
        except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
            pass
        finally:
            self._client_writers.discard(writer)
            if not writer.is_closing():
                writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
            except (TimeoutError, OSError):
                pass

    async def __aenter__(self) -> "MLLPServer":
        await self.start()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.stop()
