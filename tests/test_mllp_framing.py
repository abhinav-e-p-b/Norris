"""Unit tests for MLLP framing, line-ending normalization, and incremental decoding."""

import pytest

from app.mllp import (
    CR,
    EB,
    MLLP_END,
    SB,
    MLLPFrameDecoder,
    MLLPFramingError,
    decode_mllp_frame,
    encode_mllp_frame,
    normalize_hl7_payload,
)


def test_normalize_hl7_payload_converts_lf_and_crlf_to_cr() -> None:
    raw = "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|MSG001|P|2.5\r\nPID|1||12345\n"
    normalized = normalize_hl7_payload(raw)
    assert "\n" not in normalized
    assert normalized.endswith("\r")
    assert normalized.count("\r") == 2


def test_encode_and_decode_roundtrip() -> None:
    msg = "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|MSG001|P|2.5\nPID|1||MRN1"
    framed = encode_mllp_frame(msg)
    assert framed.startswith(SB)
    assert framed.endswith(MLLP_END)
    assert b"\n" not in framed

    decoded = decode_mllp_frame(framed)
    expected = (
        "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|MSG001|P|2.5\rPID|1||MRN1\r"
    )
    assert decoded == expected


def test_encode_rejects_empty_or_control_byte_payloads() -> None:
    with pytest.raises(MLLPFramingError):
        encode_mllp_frame("")
    with pytest.raises(MLLPFramingError):
        encode_mllp_frame("   \n\r  ")
    with pytest.raises(MLLPFramingError):
        encode_mllp_frame("MSH|BAD\x0bPAYLOAD")
    with pytest.raises(MLLPFramingError):
        encode_mllp_frame("MSH|BAD\x1cPAYLOAD")


def test_decode_handles_invalid_utf8_with_replacement() -> None:
    framed = SB + b"MSH|^~\\&|EHR\xffBAD\r" + MLLP_END
    decoded = decode_mllp_frame(framed)
    assert "\ufffd" in decoded
    assert decoded.startswith("MSH|")


def test_decode_rejects_malformed_frames() -> None:
    with pytest.raises(MLLPFramingError):
        decode_mllp_frame(b"MSH|NO_START_BLOCK" + MLLP_END)
    with pytest.raises(MLLPFramingError):
        decode_mllp_frame(SB + b"MSH|NO_END_BLOCK")
    with pytest.raises(MLLPFramingError):
        decode_mllp_frame(SB + b"   \r" + MLLP_END)
    with pytest.raises(MLLPFramingError):
        decode_mllp_frame(SB + b"MSH|" + SB + b"NESTED" + MLLP_END)


def test_decoder_handles_multiple_frames_in_single_chunk() -> None:
    f1 = encode_mllp_frame("MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|M1|P|2.5")
    f2 = encode_mllp_frame("MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093100||ADT^A03|M2|P|2.5")

    decoder = MLLPFrameDecoder()
    frames = decoder.feed(f1 + f2)
    decoder.finalize()

    assert len(frames) == 2
    assert "|M1|" in frames[0]
    assert "|M2|" in frames[1]
    assert not decoder.has_pending_data


def test_decoder_handles_arbitrary_byte_splits_including_eb_cr_boundary() -> None:
    payload = "MSH|^~\\&|EHR|HOSP|SNCS|HOSP|20261109093000||ADT^A01|SPLIT1|P|2.5\rPID|1||MRN1\r"
    framed = encode_mllp_frame(payload)
    # Split explicitly between EB (0x1C) and CR (0x0D) and in tiny slices.
    chunks = [
        framed[:1],
        framed[1:12],
        framed[12:-2],
        framed[-2:-1],  # 0x1C only
        framed[-1:],    # 0x0D
    ]
    assert chunks[3] == EB
    assert chunks[4] == CR

    decoder = MLLPFrameDecoder()
    collected: list[str] = []
    for chunk in chunks[:-1]:
        assert decoder.feed(chunk) == []
        assert decoder.has_pending_data
    collected.extend(decoder.feed(chunks[-1]))
    decoder.finalize()

    assert collected == [payload]
    assert not decoder.has_pending_data


def test_decoder_rejects_bad_framing_and_truncation() -> None:
    decoder = MLLPFrameDecoder()
    with pytest.raises(MLLPFramingError):
        decoder.feed(b"NOT_MLLP_START")

    decoder = MLLPFrameDecoder()
    with pytest.raises(MLLPFramingError):
        decoder.feed(SB + b"MSH|OPEN" + SB + b"NESTED" + MLLP_END)

    decoder = MLLPFrameDecoder()
    with pytest.raises(MLLPFramingError):
        decoder.feed(SB + b"MSH|BAD_END" + EB + b"X")

    decoder = MLLPFrameDecoder(max_frame_bytes=16)
    with pytest.raises(MLLPFramingError):
        decoder.feed(SB + b"A" * 32)

    decoder = MLLPFrameDecoder()
    decoder.feed(SB + b"MSH|TRUNCATED")
    with pytest.raises(MLLPFramingError):
        decoder.finalize()
