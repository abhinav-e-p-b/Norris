"""FastAPI routes for the Norris Nurse Screen REST API (planned Week 1 contract)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.api.schemas import (
    ActiveRosterResponse,
    CallAlertRequest,
    CallEventResponse,
    CallResolvedRequest,
    GatewayHealthResponse,
    RosterEntryOut,
)
from app.config import get_settings
from app.db import get_db

router = APIRouter()


@router.get(
    "/gateway/health",
    response_model=GatewayHealthResponse,
    tags=["Gateway"],
    summary="Check gateway and database health",
)
def gateway_health(db: Annotated[Session, Depends(get_db)]) -> GatewayHealthResponse:
    """Verify gateway service configuration and database connectivity."""
    settings = get_settings()
    database_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database_ok = False

    return GatewayHealthResponse(
        status="ok" if database_ok else "degraded",
        version=__version__,
        database_ok=database_ok,
        hl7_version=settings.hl7_version,
        mllp_port=settings.mllp_port,
        fhir_enabled=settings.fhir_enabled,
    )


@router.get(
    "/roster/active",
    response_model=ActiveRosterResponse,
    tags=["Roster"],
    summary="List currently active occupied beds (planned for Week 5)",
)
def get_active_roster() -> ActiveRosterResponse:
    """Return active patient stays enriched with precautions and nurse assignments (Week 5)."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Planned for Week 5: active roster query endpoint.",
    )


@router.get(
    "/roster/bed/{bed_id}",
    response_model=RosterEntryOut,
    tags=["Roster"],
    summary="Fetch patient details for a single bed (planned for Week 5)",
)
def get_bed_roster(bed_id: str) -> RosterEntryOut:
    """Return patient name, risk tags, and assigned nurse for a Norris bed label (Week 5)."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"Planned for Week 5: bed lookup endpoint for bed '{bed_id}'.",
    )


@router.post(
    "/events/call-alert",
    response_model=CallEventResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Events"],
    summary="Record a bedside call button alert (planned for Week 5/6)",
)
def create_call_alert(payload: CallAlertRequest) -> CallEventResponse:
    """Record an active bedside call alert and enqueue outbound ORU^R01 + FHIR Task (Week 5/6)."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"Planned for Week 5/6: call alert recording for bed '{payload.bed_id}'.",
    )


@router.post(
    "/events/call-resolved",
    response_model=CallEventResponse,
    status_code=status.HTTP_200_OK,
    tags=["Events"],
    summary="Resolve an active bedside call alert (planned for Week 5/6)",
)
def resolve_call_alert(payload: CallResolvedRequest) -> CallEventResponse:
    """Mark an active call event as resolved and enqueue outbound status update (Week 5/6)."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"Planned for Week 5/6: call resolution for bed '{payload.bed_id}'.",
    )
