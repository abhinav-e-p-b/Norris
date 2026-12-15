"""Tests validating the synthetic HL7 v2.5 sample corpus and manifest."""

import json
from pathlib import Path

import hl7

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def _load_manifest() -> dict:
    return json.loads((SAMPLES_DIR / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_marks_synthetic_only_and_all_files_exist() -> None:
    manifest = _load_manifest()
    assert manifest["synthetic_only"] is True
    assert len(manifest["samples"]) >= 12

    for entry in manifest["samples"]:
        sample_path = SAMPLES_DIR / entry["file"]
        assert sample_path.exists(), f"Missing sample file: {sample_path}"
        assert sample_path.read_text(encoding="utf-8").strip() != ""


def test_valid_samples_parse_with_python_hl7() -> None:
    manifest = _load_manifest()
    valid_entries = [e for e in manifest["samples"] if e["category"] == "valid"]
    assert len(valid_entries) >= 5

    for entry in valid_entries:
        raw = (SAMPLES_DIR / entry["file"]).read_text(encoding="utf-8")
        normalized = raw.replace("\r\n", "\r").replace("\n", "\r").strip("\r") + "\r"
        parsed = hl7.parse(normalized)
        msh = parsed.segment("MSH")
        assert str(msh[9]) == entry["message_type"]
        assert str(msh[10]) == entry["control_id"]
        assert str(msh[12]) == "2.5"


def test_invalid_samples_have_expected_characteristics() -> None:
    def _parse(rel_path: str) -> hl7.Message:
        raw = (SAMPLES_DIR / rel_path).read_text(encoding="utf-8")
        normalized = raw.replace("\r\n", "\r").replace("\n", "\r").strip("\r") + "\r"
        return hl7.parse(normalized)

    missing_pv1 = _parse("invalid/adt_a01_missing_pv1.hl7")
    assert all(seg[0][0] != "PV1" for seg in missing_pv1)

    missing_pid = _parse("invalid/adt_missing_pid.hl7")
    assert all(seg[0][0] != "PID" for seg in missing_pid)

    bad_version = _parse("invalid/adt_a01_unsupported_version.hl7")
    assert str(bad_version.segment("MSH")[12]) != "2.5"

    bad_proc = _parse("invalid/adt_a01_unsupported_proc_id.hl7")
    assert str(bad_proc.segment("MSH")[11]) not in {"P", "T"}

    malformed_raw = (SAMPLES_DIR / "invalid/malformed_unparseable.hl7").read_text(encoding="utf-8")
    assert not malformed_raw.startswith("MSH|")
