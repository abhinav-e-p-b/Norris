# Norris HL7 Integration Gateway

> **Synthetic data only.** This is an academic/development prototype for **Norris Automation** (Team: Abhinave P B & Sreehari P S). Never connect it to a live hospital EHR or store real patient information (PHI).

## Overview

The **Norris HL7 Integration Gateway** acts as the bidirectional translator between hospital information systems (**HL7 v2.5 over MLLP** and **HL7 FHIR R4**) and the **Norris Smart Nurse Call System (SNCS)**:

1. **Inbound (EHR → Gateway):** Receives hospital `ADT` messages (`A01`, `A02`, `A03`, `A08`) over MLLP (TCP port `2575`), validates them, prevents duplicates (`MSH-10`), updates the live room/bed roster, and replies with `AA`/`AE`/`AR` acknowledgements (`ERR` Table 0357).
2. **Southbound REST API (Gateway → Norris Nurse Screen):** Exposes clean JSON endpoints via FastAPI (`/roster/active`, `/roster/bed/{bed_id}`, `/events/call-alert`, `/events/call-resolved`, `/gateway/health`).
3. **Outbound & FHIR Sync (Gateway → EHR / HAPI FHIR):** Formats bedside call events as `ORU^R01` messages and FHIR R4 resources (`Patient`, `Location`, `Encounter`, `Task`) backed by a persistent `outbox` retry queue and `dead_letter` quarantine.

---

## Project Progress: Week 1 & Week 2

### Week 1 — Setup, HL7 Study, Sample Corpus & DB/API Plan *(Completed)*
- **HL7 v2.5 & Standards Study:** Documented `ADT^A01/A02/A03/A08`, `ORU^R01`, `ACK` (`AA`/`AE`/`AR`), Table 0357 `ERR` codes, and MLLP framing (`0x0B ... 0x1C 0x0D`) in [01_hl7_v2_study_notes.md](docs/03_technical_specs/01_hl7_v2_study_notes.md).
- **Project Workspace & Docker Setup:** Created Python 3.12+ package layout (`pyproject.toml`, `.env.example`, Typer CLI) and [docker-compose.yml](docker-compose.yml) for **PostgreSQL 16** and **HAPI FHIR R4**.
- **Database Schema & Migrations:** Implemented the relational schema in [app/db/models.py](app/db/models.py) (`room`, `room_mapping`, `patient_stay`, `assignment`, `call_event`, `message_log`, `outbox`, `dead_letter`) and initial Alembic migration [0001_initial_schema.py](alembic/versions/0001_initial_schema.py).
- **Synthetic HL7 v2.5 Sample Corpus:** Built 8 valid and 8 invalid/edge-case test payloads in [samples/](samples/README.md) indexed by [samples/manifest.json](samples/manifest.json).
- **Nurse Screen REST API Plan:** Defined Pydantic v2 schemas in [app/api/schemas.py](app/api/schemas.py), route contracts in [app/api/routes.py](app/api/routes.py) (`GET /gateway/health` live; Week 5 routes returning `501` in OpenAPI), and [03_nurse_screen_api_plan.md](docs/03_technical_specs/03_nurse_screen_api_plan.md).
- **Automated Verification:** Added unit tests (`tests/test_models.py`, `tests/test_samples.py`, `tests/test_api_plan.py`) and verified `pytest` and `ruff`.

### Week 2 — Network Listener (MLLP) & Hospital EHR Simulator *(Completed)*
- **MLLP Framing & Async Client ([app/mllp/framing.py](app/mllp/framing.py), [app/mllp/client.py](app/mllp/client.py)):** Implemented `0x0B ... 0x1C 0x0D` encoding/decoding, line-ending normalization (`\r`), incremental chunked-TCP frame decoding, size/timeout guards, and persistent `MLLPClient`.
- **Async MLLP TCP Server ([app/mllp/server.py](app/mllp/server.py)):** Built concurrent `asyncio` MLLP listener (`MLLPServer`) supporting multi-message persistent connections, pluggable message handlers, transport `AA`/`AE`/`AR` acknowledgements, and graceful teardown.
- **Hospital EHR Simulator & CLI ([simulators/ehr_sender.py](simulators/ehr_sender.py), [app/cli.py](app/cli.py)):** Built synthetic EHR MLLP sender (`EHRSimulator`) with single-file/manifest batch streaming (`adt`, `valid`, `invalid`, `all`), persistent vs. per-message modes, and CLI commands (`hl7-gateway mllp-serve`, `hl7-gateway ehr-simulate`).
- **Connection & Framing Tests ([tests/test_mllp_framing.py](tests/test_mllp_framing.py), [tests/test_mllp_server_and_simulator.py](tests/test_mllp_server_and_simulator.py)):** Verified chunked frames, multi-frame packets, 10x concurrent clients, framing-error isolation, idle timeouts, and simulator round-trips; documented in [04_mllp_transport_and_ehr_simulator.md](docs/03_technical_specs/04_mllp_transport_and_ehr_simulator.md) and [week_02_progress_report.pdf](docs/02_weekly_reports/week_02_progress_report.pdf).

### Week 3 — HL7 v2.5 Parser & Admit/Discharge (`A01`/`A03`) *(Next)*
- **HL7 Parser & DB Handlers (`app/v2/`, `app/handlers/`):** Parse incoming `ADT^A01` (Admit) and `ADT^A03` (Discharge) payloads with `python-hl7` and persist live room/bed occupancy into `patient_stay` and `room`.
- **Positive Reply (`ACK AA`) Generator (`app/v2/ack.py`):** Plug full HL7 `ACK` generation into `MLLPServer` and test end-to-end admit/discharge flows with the EHR simulator.

> Full 10-week schedule & milestones: [01_hl7_10week_master_plan.pdf](docs/01_plans_and_proposals/01_hl7_10week_master_plan.pdf)

---

## Detailed Project Structure

```text
Norris/
├── .env.example                          # Sample environment variables (DB URL, MLLP/FHIR settings)
├── .gitignore                            # Excludes .venv, caches, local SQLite DBs, and build artifacts
├── README.md                             # Project overview, weekly status, structure, and quick start
├── alembic.ini                           # Alembic migration configuration
├── docker-compose.yml                    # Local PostgreSQL 16 + HAPI FHIR R4 test containers
├── pyproject.toml                        # Dependencies, CLI script (hl7-gateway), pytest & ruff config
│
├── alembic/                              # Database migration scripts
│   ├── env.py                            # Alembic environment wired to app.config & app.db.Base
│   ├── script.py.mako                    # Template for new migrations
│   └── versions/
│       └── 0001_initial_schema.py        # Initial migration creating all 8 gateway tables
│
├── app/                                  # Main Python gateway application
│   ├── __init__.py                       # Package metadata & version
│   ├── cli.py                            # Typer CLI (db-init, samples-list, config-show, mllp-serve, ehr-simulate)
│   ├── config.py                         # Pydantic Settings configuration loader
│   ├── main.py                           # FastAPI application factory & router registration
│   ├── api/                              # Southbound Nurse Screen REST API
│   │   ├── __init__.py
│   │   ├── routes.py                     # /gateway/health (live) + Week 5 roster/event contracts
│   │   └── schemas.py                    # Pydantic v2 request/response schemas
│   ├── db/                               # Persistence layer (SQLAlchemy 2.0)
│   │   ├── __init__.py
│   │   ├── base.py                       # Engine, SQLite FK pragma, and session factory helpers
│   │   └── models.py                     # 8 ORM tables + constraints & relationships
│   ├── mllp/                             # [Week 2/6] MLLP framing, async TCP server & client
│   │   ├── __init__.py
│   │   ├── client.py                     # Reusable persistent/single-shot async MLLP TCP client
│   │   ├── framing.py                    # 0x0B..0x1C0x0D encode/decode & incremental stream decoder
│   │   └── server.py                     # Concurrent asyncio MLLP TCP server & transport ACK builder
│   ├── v2/                               # [Week 3/4/6] HL7 v2.5 parser, validator, ACK & ORU builders
│   │   └── __init__.py
│   ├── handlers/                         # [Week 3/4] Inbound ADT handlers (A01, A02, A03, A08)
│   │   └── __init__.py
│   ├── outbox/                           # [Week 6] Persistent outbox, backoff retry & dead-letter worker
│   │   └── __init__.py
│   └── fhir/                             # [Week 7] HL7 v2-to-FHIR R4 mapper & conditional REST client
│       └── __init__.py
│
├── docs/                                 # Organized project documentation (see docs/README.md)
│   ├── README.md                         # Documentation index
│   ├── 01_plans_and_proposals/           # Master execution plan & project proposals (.pdf / .tex)
│   │   ├── 01_hl7_10week_master_plan.pdf
│   │   ├── 01_hl7_10week_master_plan.tex
│   │   ├── 02_hl7_gateway_3month_proposal.pdf
│   │   ├── 03_hl7_communication_module_proposal.pdf
│   │   ├── 03_hl7_communication_module_proposal.tex
│   │   ├── 04_smart_nurse_call_system_proposal.pdf
│   │   └── 04_smart_nurse_call_system_proposal.tex
│   ├── 02_weekly_reports/                # Weekly progress reports
│   │   ├── week_01_progress_report.pdf
│   │   ├── week_02_progress_report.pdf
│   │   └── week_02_progress_report.tex
│   ├── 03_technical_specs/               # Engineering specs & design docs
│   │   ├── 01_hl7_v2_study_notes.md      # HL7 v2.5 message anatomy, ACK/ERR codes & MLLP framing
│   │   ├── 02_database_schema.md         # Table reference & Mermaid ERD
│   │   ├── 03_nurse_screen_api_plan.md   # Southbound REST API contract & example payloads
│   │   └── 04_mllp_transport_and_ehr_simulator.md  # Week 2 MLLP & EHR simulator technical spec
│   └── 04_reference_materials/           # Background HL7 standards material
│       ├── hl7_standards_overview.docx
│       └── hl7_standards_overview.pdf
│
├── samples/                              # Synthetic HL7 v2.5 test corpus (no real PHI)
│   ├── README.md                         # Corpus conventions & line-ending notes
│   ├── manifest.json                     # Machine-readable sample catalog & expected ACK/ERR codes
│   ├── valid/                            # Valid ADT (A01/A02/A03/A08), ORU^R01 & ACK (AA/AE/AR) files
│   └── invalid/                          # Missing segments, bad version/type/proc ID, malformed & replay
│
├── simulators/                           # [Week 2/6] EHR sender & downstream receiver simulators
│   ├── __init__.py
│   └── ehr_sender.py                     # Synthetic Hospital EHR MLLP TCP sender & CLI
│
└── tests/                                # Automated pytest suite
    ├── conftest.py                       # Isolated SQLite DB & FastAPI TestClient fixtures
    ├── test_api_plan.py                  # Tests /gateway/health, OpenAPI routes & 501 stubs
    ├── test_mllp_framing.py              # Unit tests for MLLP framing & incremental decoding
    ├── test_mllp_server_and_simulator.py # Integration tests for MLLP server, EHR sim & CLI
    ├── test_models.py                    # Tests schema creation, relationships & MSH-10 uniqueness
    └── test_samples.py                   # Validates sample manifest & python-hl7 parsing
```

---

## Quick Start

```powershell
# 1. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Copy environment configuration
Copy-Item .env.example .env

# 3. Initialize local SQLite database via Alembic
alembic upgrade head

# 4. Run tests & linter
pytest -v
ruff check .

# 5. Inspect CLI & start FastAPI (check /gateway/health and /docs)
hl7-gateway samples-list
hl7-gateway config-show
uvicorn app.main:app --reload

# 6. Run Week 2 MLLP listener & Hospital EHR simulator (in two terminals)
hl7-gateway mllp-serve
hl7-gateway ehr-simulate --category adt
# Or directly: python -m simulators.ehr_sender --category valid
```

### Start Local PostgreSQL & HAPI FHIR Containers
```powershell
docker compose up -d
```
