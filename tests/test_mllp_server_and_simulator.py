"""Async integration tests for the Week 2 MLLP TCP server and Hospital EHR simulator."""

import asyncio
from pathlib import Path

import hl7
import pytest
from typer.testing import CliRunner

from app.cli import cli
from app.mllp import (
    MLLPClient,
    MLLPServer,
    encode_mllp_frame,
    send_mllp_message,
)
from simulators import EHRSimulator, extract_ack_summary, load_sample_messages

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


async def test_mllp_server_receives_single_sample_and_replies_ack() -> None:
    received: list[str] = []

    def handler(raw_msg: str, _peer: tuple[str, int] | None) -> str:
        received.append(raw_msg)
        from app.mllp import build_transport_ack

        return build_transport_ack(raw_msg, ack_code="AA", text="OK")

    async with MLLPServer("127.0.0.1", 0, handler=handler, read_timeout=2.0) as server:
        port = server.bound_port
        assert port is not None

        admit_raw = (SAMPLES_DIR / "valid/adt_a01_admit.hl7").read_text(encoding="utf-8")
        reply = await send_mllp_message("127.0.0.1", port, admit_raw, timeout=2.0)

        assert len(received) == 1
        assert "SMITH^JOHN" in received[0]
        assert "\n" not in received[0]

        parsed_ack = hl7.parse(reply)
        assert str(parsed_ack.segment("MSH")[9]) == "ACK^A01"
        assert str(parsed_ack.segment("MSA")[1]) == "AA"
        assert str(parsed_ack.segment("MSA")[2]) == "MSG001"


async def test_ehr_simulator_streams_all_adt_samples_over_persistent_socket() -> None:
    async with MLLPServer("127.0.0.1", 0, read_timeout=2.0) as server:
        port = server.bound_port
        assert port is not None

        adt_samples = load_sample_messages(SAMPLES_DIR, category="adt")
        assert len(adt_samples) == 4  # A01, A02, A03, A08

        simulator = EHRSimulator("127.0.0.1", port, timeout=2.0)
        results = await simulator.send_batch(adt_samples, persistent_connection=True)

        assert len(results) == 4
        assert server.messages_received == 4
        for sample, result in zip(adt_samples, results, strict=True):
            assert result.control_id == sample.control_id
            assert result.ack_code == "AA"
            assert result.ack_control_id == sample.control_id
            assert result.latency_ms >= 0.0


async def test_ehr_simulator_per_message_teardown_mode() -> None:
    async with MLLPServer("127.0.0.1", 0, read_timeout=2.0) as server:
        port = server.bound_port
        assert port is not None

        valid_samples = load_sample_messages(SAMPLES_DIR, category="valid")
        simulator = EHRSimulator("127.0.0.1", port, timeout=2.0)
        results = await simulator.send_batch(valid_samples, persistent_connection=False)

        assert len(results) == len(valid_samples)
        assert server.messages_received == len(valid_samples)
        assert all(res.ack_code == "AA" for res in results)


async def test_mllp_server_handles_split_tcp_chunks_and_concurrent_clients() -> None:
    async with MLLPServer("127.0.0.1", 0, read_timeout=2.0) as server:
        port = server.bound_port
        assert port is not None

        # 1. Send one message fragmented into tiny 5-byte chunks over raw TCP.
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        try:
            framed = encode_mllp_frame(
                "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|CHUNK01|P|2.5\rPID|1||MRN99\r"
            )
            for idx in range(0, len(framed), 5):
                writer.write(framed[idx : idx + 5])
                await writer.drain()
                await asyncio.sleep(0)

            reply_bytes = await asyncio.wait_for(reader.readuntil(b"\x1c\x0d"), timeout=2.0)
            reply_text = reply_bytes[1:-2].decode("utf-8")
            assert extract_ack_summary(reply_text) == ("AA", "CHUNK01")
        finally:
            writer.close()
            await writer.wait_closed()

        # 2. Launch 10 concurrent EHR clients simultaneously.
        async def _send_concurrent(idx: int) -> tuple[str, str]:
            payload = (
                f"MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|CONC{idx:03d}|P|2.5\r"
                f"PID|1||MRN{idx:05d}\r"
            )
            async with MLLPClient("127.0.0.1", port, timeout=2.0) as client:
                ack = await client.send_and_receive(payload)
            return extract_ack_summary(ack)

        summaries = await asyncio.gather(*(_send_concurrent(i) for i in range(10)))
        assert summaries == [("AA", f"CONC{i:03d}") for i in range(10)]
        assert server.messages_received == 11


async def test_mllp_server_isolates_framing_errors_without_crashing() -> None:
    async with MLLPServer("127.0.0.1", 0, read_timeout=2.0) as server:
        port = server.bound_port
        assert port is not None

        # Misbehaving client sends raw bytes without MLLP Start Block (0x0B).
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        try:
            writer.write(b"NOT_FRAMED_MLLP_GARBAGE\x1c\x0d")
            await writer.drain()
            reply_bytes = await asyncio.wait_for(reader.readuntil(b"\x1c\x0d"), timeout=2.0)
            reply_text = reply_bytes[1:-2].decode("utf-8")
            ack_code, _ = extract_ack_summary(reply_text)
            assert ack_code == "AR"
            assert "ERR|||100^^HL70357|E" in reply_text
        finally:
            writer.close()
            await writer.wait_closed()

        # Healthy client immediately succeeds afterward.
        sim = EHRSimulator("127.0.0.1", port, timeout=2.0)
        healthy = await sim.send_payload(
            "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|HEALTHY1|P|2.5\r"
        )
        assert healthy.ack_code == "AA"
        assert healthy.ack_control_id == "HEALTHY1"


async def test_mllp_server_closes_idle_client_after_read_timeout() -> None:
    async with MLLPServer("127.0.0.1", 0, read_timeout=0.1) as server:
        port = server.bound_port
        assert port is not None

        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        try:
            eof_data = await asyncio.wait_for(reader.read(1024), timeout=2.0)
            assert eof_data == b""
        finally:
            writer.close()
            await writer.wait_closed()


def test_cli_samples_list_and_config_show() -> None:
    runner = CliRunner()
    samples_res = runner.invoke(cli, ["samples-list"])
    assert samples_res.exit_code == 0
    assert "adt_a01_admit.hl7" in samples_res.stdout

    cfg_res = runner.invoke(cli, ["config-show"])
    assert cfg_res.exit_code == 0
    assert "mllp=" in cfg_res.stdout


def test_load_sample_messages_supports_custom_file_and_invalid_filter() -> None:
    custom = load_sample_messages(file_path=SAMPLES_DIR / "valid/adt_a01_admit.hl7")
    assert len(custom) == 1
    assert custom[0].control_id == "MSG001"

    with pytest.raises(ValueError):
        load_sample_messages(SAMPLES_DIR, category="nonexistent")
