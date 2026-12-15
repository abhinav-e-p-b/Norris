"""Relational database schema for the HL7 Integration Gateway (Week 1 deliverable)."""

from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Room(Base):
    """Hospital ward, room, and bed mapped to Norris bed labels (e.g., 104-B)."""

    __tablename__ = "room"
    __table_args__ = (
        UniqueConstraint("ward", "room", "bed", name="uq_room_ward_room_bed"),
        CheckConstraint("status IN ('empty', 'occupied')", name="ck_room_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ward: Mapped[str] = mapped_column(String(64), nullable=False)
    room: Mapped[str] = mapped_column(String(64), nullable=False)
    bed: Mapped[str] = mapped_column(String(32), nullable=False)
    bed_label: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="empty")

    stays: Mapped[list["PatientStay"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )
    call_events: Mapped[list["CallEvent"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )
    mappings: Mapped[list["RoomMapping"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )


class RoomMapping(Base):
    """Maps incoming HL7 PV1-3 location codes (e.g. WARD1^101^A) to a Norris Room."""

    __tablename__ = "room_mapping"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hospital_code: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("room.id", ondelete="CASCADE"), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    room: Mapped[Room] = relationship(back_populates="mappings")


class PatientStay(Base):
    """Links an admitted synthetic patient to a bed until discharge."""

    __tablename__ = "patient_stay"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    precautions: Mapped[str | None] = mapped_column(Text, nullable=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("room.id", ondelete="RESTRICT"), nullable=False)
    admitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    room: Mapped[Room] = relationship(back_populates="stays")
    assignments: Mapped[list["Assignment"]] = relationship(
        back_populates="stay", cascade="all, delete-orphan"
    )


class Assignment(Base):
    """Local fallback nurse assignment for a patient stay when FHIR CareTeam is unavailable."""

    __tablename__ = "assignment"
    __table_args__ = (CheckConstraint("role IN ('primary', 'backup')", name="ck_assignment_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stay_id: Mapped[int] = mapped_column(
        ForeignKey("patient_stay.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nurse_name: Mapped[str] = mapped_column(String(160), nullable=False)
    practitioner_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="primary")

    stay: Mapped[PatientStay] = relationship(back_populates="assignments")


class CallEvent(Base):
    """Tracks patient bedside button call alerts and resolutions."""

    __tablename__ = "call_event"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'resolved')", name="ck_call_event_status"),
        CheckConstraint(
            "priority IN ('routine', 'urgent', 'emergency')", name="ck_call_event_priority"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("room.id", ondelete="RESTRICT"), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="routine")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fhir_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    room: Mapped[Room] = relationship(back_populates="call_events")


class MessageLog(Base):
    """Audit log of inbound/outbound HL7 messages, deduplicated by (direction, control_id)."""

    __tablename__ = "message_log"
    __table_args__ = (
        UniqueConstraint("direction", "control_id", name="uq_message_log_direction_control_id"),
        CheckConstraint("direction IN ('in', 'out')", name="ck_message_log_direction"),
        CheckConstraint(
            "ack_code IS NULL OR ack_code IN ('AA', 'AE', 'AR')",
            name="ck_message_log_ack_code",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    control_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    message_type: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    ack_code: Mapped[str | None] = mapped_column(String(4), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Outbox(Base):
    """Persistent retry queue for outbound HL7 ORU^R01 and FHIR R4 writes."""

    __tablename__ = "outbox"
    __table_args__ = (
        CheckConstraint("target IN ('hl7', 'fhir')", name="ck_outbox_target"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'acknowledged', 'failed')",
            name="ck_outbox_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    control_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)

    dead_letter: Mapped["DeadLetter | None"] = relationship(
        back_populates="outbox_item", uselist=False, cascade="all, delete-orphan"
    )


class DeadLetter(Base):
    """Quarantine table for outbound alerts that exceeded max retry attempts or received AR."""

    __tablename__ = "dead_letter"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    outbox_id: Mapped[int] = mapped_column(
        ForeignKey("outbox.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    outbox_item: Mapped[Outbox] = relationship(back_populates="dead_letter")
