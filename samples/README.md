# Synthetic HL7 v2.5 Sample Corpus

> **Synthetic data only.** All patient names, MRNs, addresses, and clinician names in this directory are completely fabricated for safe offline testing. Never place real hospital or patient data (PHI) in this repository.

## Structure

- `valid/` — Standard HL7 v2.5 `ADT^A01`, `ADT^A02`, `ADT^A03`, `ADT^A08`, `ORU^R01`, and `ACK` (`AA`/`AE`/`AR`) reference payloads.
- `invalid/` — Negative test cases covering missing required segments (`101`), unsupported events/types/versions/processing IDs (`200`–`203`), unparseable payloads (`100`), and duplicate `MSH-10` control IDs.
- `manifest.json` — Machine-readable index mapping each file to its expected `ACK` code and HL7 Table 0357 `ERR` code.

## Line Endings

Sample files use LF (`\n`) on disk for readability. When transmitting over MLLP or parsing with `python-hl7`, normalize segment separators to CR (`\r`) and wrap with `0x0B ... 0x1C 0x0D`.
