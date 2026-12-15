"""Pydantic v2 schemas defining the planned Norris Nurse Screen REST API contract."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class NurseAssignmentOut(BaseModel):
    """Assigned nurse details returned on bed/roster lookups."""

    nurse_name: str = Field(..., examples=["Jane Doe"])
    practitioner_ref: str | None = Field(default=None, examples=["Practitioner/nurse-jane"])
    role: Literal["primary", "backup"] = "primary"


class RosterEntryOut(BaseModel):
    """Single occupied or empty bed entry in the Norris Nurse Screen roster."""

    bed_label: str = Field(..., examples=["104-B"])
    ward: str = Field(..., examples=["WARD1"])
    room: str = Field(..., examples=["104"])
    bed: str = Field(..., examples=["B"])
    room_status: Literal["empty", "occupied"]
    patient_id: str | None = Field(default=None, examples=["MRN10001"])
    patient_name: str | None = Field(default=None, examples=["SMITH^JOHN"])
    age: int | None = Field(default=None, examples=[66])
    gender: str | None = Field(default=None, examples=["M"])
    precautions: list[str] = Field(default_factory=list, examples=[["FALL_RISK"]])
    admitted_at: datetime | None = None
    assigned_nurses: list[NurseAssignmentOut] = Field(default_factory=list)


class ActiveRosterResponse(BaseModel):
    """Response model for GET /roster/active."""

    count: int
    beds: list[RosterEntryOut]


class CallAlertRequest(BaseModel):
    """Request payload for POST /events/call-alert."""

    bed_id: str = Field(..., description="Norris bed label (e.g., 104-B)", examples=["104-B"])
    priority: Literal["routine", "urgent", "emergency"] = "urgent"
    triggered_at: datetime | None = None


class CallResolvedRequest(BaseModel):
    """Request payload for POST /events/call-resolved."""

    call_event_id: int | None = Field(default=None, examples=[1])
    bed_id: str = Field(..., description="Norris bed label (e.g., 104-B)", examples=["104-B"])
    resolved_at: datetime | None = None


class CallEventResponse(BaseModel):
    """Response model for bedside call alert / resolution events."""

    call_event_id: int
    bed_id: str
    priority: Literal["routine", "urgent", "emergency"]
    status: Literal["active", "resolved"]
    created_at: datetime
    resolved_at: datetime | None = None
    outbox_queued: bool = True


class GatewayHealthResponse(BaseModel):
    """Response model for GET /gateway/health."""

    status: Literal["ok", "degraded"]
    service: str = "norris-hl7-gateway"
    version: str
    database_ok: bool
    hl7_version: str
    mllp_port: int
    fhir_enabled: bool
