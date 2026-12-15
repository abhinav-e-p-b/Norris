# Norris HL7 Integration Gateway

> **Synthetic data only.** This is an academic/development prototype for Norris Automation. Never connect it to a live hospital EHR or store real patient information (PHI).

## Overview
Bridges hospital EHR updates (**HL7 v2.5 over MLLP**) and modern **HL7 FHIR R4** with the **Norris Smart Nurse Call System** via clean REST APIs.

## Current Status: Week 1 Complete
- Python 3.12+ project structure (`app/`, `alembic/`, `simulators/`, `samples/`, `tests/`, `docs/`)
- Docker Compose configuration for **PostgreSQL 16** and **HAPI FHIR R4** (`docker-compose.yml`)
- SQLAlchemy 2.0 relational schema + initial Alembic migration (`0001_initial_schema`)
- Synthetic HL7 v2.5 sample corpus (`samples/valid/` & `samples/invalid/` + `samples/manifest.json`)
- Nurse Screen REST API contract (`app/api/schemas.py`, `app/api/routes.py`, `GET /gateway/health` live)
- HL7 v2.5 study notes, database ERD, API plan, proposals, and reports organized in [docs/](docs/README.md)

## Quick Start

```powershell
# 1. Create and activate virtual environment (already created at .venv)
.\.venv\Scripts\Activate.ps1

# 2. Copy environment configuration
Copy-Item .env.example .env

# 3. Initialize local SQLite database via Alembic
alembic upgrade head

# 4. Run tests & linter
pytest
ruff check .

# 5. Start FastAPI (check /gateway/health and /docs)
uvicorn app.main:app --reload
```

### Start Local PostgreSQL & HAPI FHIR Containers
```powershell
docker compose up -d
```
