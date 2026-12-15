"""Synthetic Hospital EHR MLLP sender simulator for testing inbound gateway ingestion.

All patient records transmitted by this simulator come strictly from synthetic fixtures.
"""

import argparse
import asyncio
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings
from app.mllp.client import MLLPClient

DEFAULT_SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


@dataclass(frozen=True, slots=True)
class SampleMessage:
    """Metadata and payload for a synthetic HL7 sample message."""

    file: str
    category: str
    message_type: str
    control_id: str
    expected_ack: str
    expected_err: str | None
    description: str
    raw_payload: str


@dataclass(frozen=True, slots=True)
class TransmissionResult:
    """Result recorded when transmitting one HL7 message over MLLP."""

    file: str
    control_id: str
    message_type: str
    ack_payload: str
    ack_code: str
    ack_control_id: str
    latency_ms: float


def extract_ack_summary(ack_payload: str) -> tuple[str, str]:
    """Extract (ack_code, acknowledged_control_id) from an HL7 ACK payload."""
    normalized = ack_payload.replace("\r\n", "\r").replace("\n", "\r")
    for segment in normalized.split("\r"):
        if segment.startswith("MSA|"):
            fields = segment.split("|")
            ack_code = fields[1] if len(fields) > 1 and fields[1] else "UNKNOWN"
            ack_control_id = fields[2] if len(fields) > 2 and fields[2] else "UNKNOWN"
            return ack_code, ack_control_id
    return ("UNKNOWN", "UNKNOWN")


def extract_message_header(raw_payload: str) -> tuple[str, str]:
    """Extract (message_type, control_id) from MSH if present."""
    normalized = raw_payload.replace("\r\n", "\r").replace("\n", "\r")
    first = normalized.split("\r", 1)[0]
    if not first.startswith("MSH") or len(first) < 4:
        return ("UNKNOWN", "UNKNOWN")
    fields = first.split(first[3])
    msg_type = fields[8] if len(fields) > 8 and fields[8] else "UNKNOWN"
    control_id = fields[9] if len(fields) > 9 and fields[9] else "UNKNOWN"
    return (msg_type, control_id)


def load_sample_messages(
    samples_dir: Path | None = None,
    *,
    category: str = "adt",
    file_path: Path | None = None,
) -> list[SampleMessage]:
    """Load synthetic HL7 samples from a single file or from samples/manifest.json."""
    if file_path is not None:
        raw = file_path.read_text(encoding="utf-8")
        msg_type, control_id = extract_message_header(raw)
        return [
            SampleMessage(
                file=str(file_path),
                category="custom",
                message_type=msg_type,
                control_id=control_id,
                expected_ack="AA",
                expected_err=None,
                description=f"Custom sample file {file_path.name}",
                raw_payload=raw,
            )
        ]

    base_dir = samples_dir or DEFAULT_SAMPLES_DIR
    manifest_path = base_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    selected: list[SampleMessage] = []
    for entry in manifest["samples"]:
        entry_cat = entry["category"]
        entry_type = entry["message_type"]
        if category == "adt":
            if not (entry_cat == "valid" and entry_type.startswith("ADT^")):
                continue
        elif category in {"valid", "invalid"}:
            if entry_cat != category:
                continue
        elif category != "all":
            raise ValueError(f"Unsupported sample category: {category}")

        payload = (base_dir / entry["file"]).read_text(encoding="utf-8")
        selected.append(
            SampleMessage(
                file=entry["file"],
                category=entry_cat,
                message_type=entry_type,
                control_id=entry["control_id"],
                expected_ack=entry["expected_ack"],
                expected_err=entry["expected_err"],
                description=entry["description"],
                raw_payload=payload,
            )
        )
    return selected


class EHRSimulator:
    """Async Hospital EHR simulator transmitting HL7 v2.5 messages over MLLP."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 2575,
        *,
        timeout: float = 5.0,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    async def send_payload(
        self,
        payload: str,
        *,
        file_label: str = "custom",
    ) -> TransmissionResult:
        """Send a single raw HL7 payload over MLLP and return its parsed ACK summary."""
        msg_type, control_id = extract_message_header(payload)
        async with MLLPClient(self.host, self.port, timeout=self.timeout) as client:
            return await self._transmit_on_client(
                client,
                payload=payload,
                file_label=file_label,
                control_id=control_id,
                message_type=msg_type,
            )

    async def send_batch(
        self,
        messages: Sequence[SampleMessage],
        *,
        persistent_connection: bool = True,
        delay_seconds: float = 0.0,
    ) -> list[TransmissionResult]:
        """Transmit a sequence of synthetic HL7 messages over one or multiple TCP sockets."""
        results: list[TransmissionResult] = []
        if not messages:
            return results

        if persistent_connection:
            async with MLLPClient(self.host, self.port, timeout=self.timeout) as client:
                for idx, sample in enumerate(messages):
                    res = await self._transmit_on_client(
                        client,
                        payload=sample.raw_payload,
                        file_label=sample.file,
                        control_id=sample.control_id,
                        message_type=sample.message_type,
                    )
                    results.append(res)
                    if delay_seconds > 0 and idx < len(messages) - 1:
                        await asyncio.sleep(delay_seconds)
            return results

        for idx, sample in enumerate(messages):
            async with MLLPClient(self.host, self.port, timeout=self.timeout) as client:
                res = await self._transmit_on_client(
                    client,
                    payload=sample.raw_payload,
                    file_label=sample.file,
                    control_id=sample.control_id,
                    message_type=sample.message_type,
                )
                results.append(res)
            if delay_seconds > 0 and idx < len(messages) - 1:
                await asyncio.sleep(delay_seconds)

        return results

    async def _transmit_on_client(
        self,
        client: MLLPClient,
        *,
        payload: str,
        file_label: str,
        control_id: str,
        message_type: str,
    ) -> TransmissionResult:
        started = time.perf_counter()
        ack_payload = await client.send_and_receive(payload)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        ack_code, ack_control_id = extract_ack_summary(ack_payload)
        return TransmissionResult(
            file=file_label,
            control_id=control_id,
            message_type=message_type,
            ack_payload=ack_payload,
            ack_code=ack_code,
            ack_control_id=ack_control_id,
            latency_ms=elapsed_ms,
        )


def _build_arg_parser() -> argparse.ArgumentParser:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Synthetic Hospital EHR MLLP sender simulator (Norris HL7 Gateway)."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Target MLLP server host")
    parser.add_argument("--port", type=int, default=settings.mllp_port, help="Target MLLP TCP port")
    parser.add_argument(
        "--category",
        choices=["adt", "valid", "invalid", "all"],
        default="adt",
        help="Sample subset from samples/manifest.json (ignored if --file is provided)",
    )
    parser.add_argument("--file", type=Path, default=None, help="Send a specific HL7 sample file")
    parser.add_argument(
        "--per-message",
        action="store_true",
        help="Open a separate TCP connection per message instead of streaming on one socket",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Seconds to pause between messages",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Number of times to repeat the selected batch",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="Socket I/O timeout in seconds")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the EHR simulator CLI."""
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    messages = load_sample_messages(category=args.category, file_path=args.file)
    if not messages:
        print("No sample messages selected.")
        return 1

    batch = messages * max(1, args.repeat)
    sim = EHRSimulator(host=args.host, port=args.port, timeout=args.timeout)
    results = asyncio.run(
        sim.send_batch(
            batch,
            persistent_connection=not args.per_message,
            delay_seconds=args.delay,
        )
    )

    for res in results:
        print(
            f"[EHR-SIM] {res.file} ({res.message_type}, MSH-10={res.control_id}) -> "
            f"ACK={res.ack_code} (MSA-2={res.ack_control_id}) in {res.latency_ms:.2f} ms"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
