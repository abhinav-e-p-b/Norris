# Database Schema Design (Week 1 Deliverable)

Implemented in [models.py](file:///C:/Users/abhin/Downloads/Norris/app/db/models.py) and migrated via [0001_initial_schema.py](file:///C:/Users/abhin/Downloads/Norris/alembic/versions/0001_initial_schema.py).
Supports **PostgreSQL 16** for Docker/deployment and **SQLite** for fast local unit tests.

## Tables

| Table | Purpose | Key Columns & Constraints |
|---|---|---|
| `room` | Tracks ward, room, bed, and occupancy | `id` (PK), `ward`, `room`, `bed`, `bed_label` (unique, e.g. `104-B`), `status` (`empty` / `occupied`), unique `(ward, room, bed)` |
| `room_mapping` | Translates HL7 `PV1-3` location strings to Norris beds | `id` (PK), `hospital_code` (unique, e.g. `WARD1^101^A`), `room_id` (FK -> `room.id`), `notes` |
| `patient_stay` | Active/historical patient admissions | `id` (PK), `patient_id` (MRN, indexed), `name`, `age`, `gender`, `precautions`, `room_id` (FK -> `room.id`), `admitted_at`, `discharged_at` |
| `assignment` | Local fallback nurse assignment if FHIR is unavailable | `id` (PK), `stay_id` (FK -> `patient_stay.id`), `nurse_name`, `practitioner_ref`, `role` (`primary` / `backup`) |
| `call_event` | Bedside call button alerts and resolutions | `id` (PK), `room_id` (FK -> `room.id`), `priority` (`routine` / `urgent` / `emergency`), `status` (`active` / `resolved`), `created_at`, `resolved_at`, `fhir_task_id` |
| `message_log` | Full HL7 audit trail & duplicate detection | `id` (PK), `direction` (`in` / `out`), `control_id`, `message_type`, `raw_payload`, `ack_code`, `error_code`, `received_at`, unique `(direction, control_id)` |
| `outbox` | Persistent retry queue for HL7 `ORU^R01` & FHIR R4 | `id` (PK), `target` (`hl7` / `fhir`), `payload`, `control_id`, `attempts`, `next_attempt_at`, `status` (`pending` / `sent` / `acknowledged` / `failed`) |
| `dead_letter` | Quarantine for failed outbound alerts after max retries | `id` (PK), `outbox_id` (FK -> `outbox.id`, unique), `reason`, `failed_at` |

## Relationships

```mermaid
erDiagram
    ROOM ||--o{ ROOM_MAPPING : "resolved by"
    ROOM ||--o{ PATIENT_STAY : "hosts"
    ROOM ||--o{ CALL_EVENT : "triggers"
    PATIENT_STAY ||--o{ ASSIGNMENT : "assigned to"
    OUTBOX ||--o| DEAD_LETTER : "quarantined in"
```
