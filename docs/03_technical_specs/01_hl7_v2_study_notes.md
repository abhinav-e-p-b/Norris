# HL7 v2.5 Study Notes & Gateway Mapping Reference

## 1. MLLP Framing (Minimum Lower Layer Protocol)
HL7 v2 messages travel over TCP wrapped in control bytes:
- Start Block (`SB`): `0x0B` (vertical tab)
- Payload: UTF-8 HL7 message with segments separated by Carriage Return (`0x0D` / `\r`)
- End Block (`EB`): `0x1C` (file separator) followed immediately by `0x0D` (`\r`)

## 2. Inbound ADT Events (`MSH-9`)
| Event | Meaning | Required Segments | Gateway Action |
|---|---|---|---|
| `ADT^A01` | Admit | `MSH`, `PID`, `PV1` | Create `patient_stay`, mark `room.status = 'occupied'` |
| `ADT^A02` | Transfer | `MSH`, `PID`, `PV1` | Move `patient_stay` to new `room_id`, free old room |
| `ADT^A03` | Discharge | `MSH`, `PID` | Set `discharged_at`, mark `room.status = 'empty'` |
| `ADT^A08` | Update Patient Info | `MSH`, `PID` | Refresh demographics / precautions on active stay |

## 3. Key Segment & Field Mapping
- `MSH-3` / `MSH-4`: Sending application / facility
- `MSH-7`: Message timestamp (`YYYYMMDDHHMMSS`)
- `MSH-9`: Message type & trigger (`ADT^A01`, `ORU^R01`, `ACK^A01`)
- `MSH-10`: Message Control ID (unique per message, deduplicated in `message_log`)
- `MSH-11`: Processing ID (`P` production, `T` test)
- `MSH-12`: HL7 Version (`2.5`)
- `PID-3`: Patient Identifier / MRN (`patient_id`)
- `PID-5`: Patient Name (`FAMILY^GIVEN`)
- `PID-7`: Date of birth (used to compute `age`)
- `PID-8`: Sex (`M`, `F`, `O`, `U`)
- `PV1-3`: Assigned Patient Location (`WARD^ROOM^BED`, resolved via `room_mapping` to Norris `bed_label`)
- `AL1-3`: Allergy / Risk Flag (`precautions`)

## 4. Acknowledgements (`ACK`) & HL7 Table 0357 `ERR` Codes
| `MSA-1` Code | Name | When Returned | Table 0357 `ERR-3` Codes |
|---|---|---|---|
| `AA` | Application Accept | Valid message processed, or duplicate `MSH-10` replay | — |
| `AE` | Application Error | Recoverable data/internal error; sender may fix/retry | `101` (missing required segment/field), `102` (data type), `103` (table value), `207` (internal/DB error) |
| `AR` | Application Reject | Unprocessable structure/type/version; do not resend unchanged | `100` (segment sequence/unparseable), `200` (unsupported message type), `201` (unsupported event), `202` (unsupported processing ID), `203` (unsupported version) |

## 5. Outbound Call Event (`ORU^R01`)
- `PID` & `PV1`: Populated from active `patient_stay` and `room`.
- `OBR-4`: `NURSECALL^Nurse call event^L`
- `OBR-7`: Call timestamp (`created_at` / `resolved_at`)
- `OBX-1`: `PRIORITY` (`ROUTINE`, `URGENT`, `EMERGENCY`)
- `OBX-2`: `STATUS` (`REQUESTED`, `ACKNOWLEDGED`, `COMPLETED`)
