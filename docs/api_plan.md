# Nurse Screen REST API Plan (Week 1 Deliverable)

Southbound FastAPI contract defined in [schemas.py](file:///C:/Users/abhin/Downloads/Norris/app/api/schemas.py) and [routes.py](file:///C:/Users/abhin/Downloads/Norris/app/api/routes.py).
When running the FastAPI server (`uvicorn app.main:app --reload`), interactive OpenAPI/Swagger documentation is available at `/docs`.

## Planned Endpoints

| Method | Path | Week Implemented | Purpose |
|---|---|---|---|
| `GET` | `/gateway/health` | Week 1 (Live) | Checks gateway version, HL7/FHIR config, and database connectivity |
| `GET` | `/roster/active` | Week 5 | Lists all active occupied beds with patient details, precautions, and assigned nurses |
| `GET` | `/roster/bed/{bed_id}` | Week 5 | Fetches patient details, risk tags, and nurse assignment for a Norris `bed_label` (e.g. `104-B`) |
| `POST` | `/events/call-alert` | Week 5 / 6 | Records a bedside button alert (`routine` / `urgent` / `emergency`) and queues outbound `ORU^R01` + FHIR `Task` |
| `POST` | `/events/call-resolved` | Week 5 / 6 | Marks an active call event as `resolved` and queues outbound status update |

## Example Payloads

### `POST /events/call-alert`
```json
{
  "bed_id": "104-B",
  "priority": "urgent"
}
```

### `GET /roster/bed/104-B`
```json
{
  "bed_label": "104-B",
  "ward": "WARD1",
  "room": "104",
  "bed": "B",
  "room_status": "occupied",
  "patient_id": "MRN10001",
  "patient_name": "SMITH^JOHN",
  "age": 66,
  "gender": "M",
  "precautions": ["FALL_RISK"],
  "admitted_at": "2026-11-09T09:30:00Z",
  "assigned_nurses": [
    {
      "nurse_name": "Jane Doe",
      "practitioner_ref": "Practitioner/nurse-jane",
      "role": "primary"
    }
  ]
}
```
