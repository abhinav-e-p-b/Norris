"""Tests for the Week 1 relational database schema and constraints."""

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import (
    Assignment,
    CallEvent,
    DeadLetter,
    MessageLog,
    Outbox,
    PatientStay,
    Room,
    RoomMapping,
)

EXPECTED_TABLES = {
    "room",
    "room_mapping",
    "patient_stay",
    "assignment",
    "call_event",
    "message_log",
    "outbox",
    "dead_letter",
}


def test_all_planned_tables_exist(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(table_names)


def test_room_stay_assignment_and_call_event_relationships(db_session: Session) -> None:
    room = Room(ward="WARD1", room="104", bed="B", bed_label="104-B", status="occupied")
    db_session.add(room)
    db_session.flush()

    mapping = RoomMapping(hospital_code="WARD1^104^B", room_id=room.id, notes="Standard bed")
    stay = PatientStay(
        patient_id="MRN10001",
        name="SMITH^JOHN",
        age=66,
        gender="M",
        precautions="FALL_RISK",
        room_id=room.id,
    )
    db_session.add_all([mapping, stay])
    db_session.flush()

    assignment = Assignment(
        stay_id=stay.id,
        nurse_name="Jane Doe",
        practitioner_ref="Practitioner/nurse-jane",
        role="primary",
    )
    call = CallEvent(room_id=room.id, priority="urgent", status="active")
    db_session.add_all([assignment, call])
    db_session.commit()

    db_session.refresh(room)
    assert len(room.stays) == 1
    assert room.stays[0].assignments[0].nurse_name == "Jane Doe"
    assert room.mappings[0].hospital_code == "WARD1^104^B"
    assert room.call_events[0].priority == "urgent"


def test_message_log_enforces_unique_control_id_per_direction(db_session: Session) -> None:
    db_session.add(
        MessageLog(
            direction="in",
            control_id="MSG001",
            message_type="ADT^A01",
            raw_payload="MSH|...",
            ack_code="AA",
        )
    )
    db_session.commit()

    # Same control_id in the opposite direction ('out') is allowed.
    db_session.add(
        MessageLog(
            direction="out",
            control_id="MSG001",
            message_type="ORU^R01",
            raw_payload="MSH|...",
            ack_code="AA",
        )
    )
    db_session.commit()

    # Duplicate (direction='in', control_id='MSG001') must raise IntegrityError.
    db_session.add(
        MessageLog(
            direction="in",
            control_id="MSG001",
            message_type="ADT^A01",
            raw_payload="MSH|...",
            ack_code="AA",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_outbox_and_dead_letter_link(db_session: Session) -> None:
    item = Outbox(
        target="hl7",
        payload="MSH|^~\\&|SNCS|HOSP|EHR|HOSP|20261109093500||ORU^R01|CALL0001|P|2.5",
        control_id="CALL0001",
        attempts=4,
        status="failed",
    )
    db_session.add(item)
    db_session.flush()

    dead = DeadLetter(outbox_id=item.id, reason="Max retries exceeded (4/4)")
    db_session.add(dead)
    db_session.commit()

    db_session.refresh(item)
    assert item.dead_letter is not None
    assert "Max retries" in item.dead_letter.reason
