"""Initial Week 1 schema for gateway tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "room",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ward", sa.String(length=64), nullable=False),
        sa.Column("room", sa.String(length=64), nullable=False),
        sa.Column("bed", sa.String(length=32), nullable=False),
        sa.Column("bed_label", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="empty"),
        sa.CheckConstraint("status IN ('empty', 'occupied')", name="ck_room_status"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ward", "room", "bed", name="uq_room_ward_room_bed"),
    )
    op.create_index(op.f("ix_room_bed_label"), "room", ["bed_label"], unique=True)

    op.create_table(
        "room_mapping",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("hospital_code", sa.String(length=128), nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_room_mapping_hospital_code"), "room_mapping", ["hospital_code"], unique=True
    )

    op.create_table(
        "patient_stay",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("gender", sa.String(length=16), nullable=True),
        sa.Column("precautions", sa.Text(), nullable=True),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("admitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discharged_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_stay_patient_id"), "patient_stay", ["patient_id"], unique=False
    )

    op.create_table(
        "assignment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("stay_id", sa.Integer(), nullable=False),
        sa.Column("nurse_name", sa.String(length=160), nullable=False),
        sa.Column("practitioner_ref", sa.String(length=128), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="primary"),
        sa.CheckConstraint("role IN ('primary', 'backup')", name="ck_assignment_role"),
        sa.ForeignKeyConstraint(["stay_id"], ["patient_stay.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_assignment_stay_id"), "assignment", ["stay_id"], unique=False)

    op.create_table(
        "call_event",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="routine"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fhir_task_id", sa.String(length=128), nullable=True),
        sa.CheckConstraint("status IN ('active', 'resolved')", name="ck_call_event_status"),
        sa.CheckConstraint(
            "priority IN ('routine', 'urgent', 'emergency')", name="ck_call_event_priority"
        ),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "message_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("control_id", sa.String(length=64), nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("raw_payload", sa.Text(), nullable=False),
        sa.Column("ack_code", sa.String(length=4), nullable=True),
        sa.Column("error_code", sa.String(length=16), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('in', 'out')", name="ck_message_log_direction"),
        sa.CheckConstraint(
            "ack_code IS NULL OR ack_code IN ('AA', 'AE', 'AR')",
            name="ck_message_log_ack_code",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("direction", "control_id", name="uq_message_log_direction_control_id"),
    )
    op.create_index(op.f("ix_message_log_control_id"), "message_log", ["control_id"], unique=False)

    op.create_table(
        "outbox",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("target", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("control_id", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.CheckConstraint("target IN ('hl7', 'fhir')", name="ck_outbox_target"),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'acknowledged', 'failed')",
            name="ck_outbox_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_outbox_control_id"), "outbox", ["control_id"], unique=False)
    op.create_index(op.f("ix_outbox_next_attempt_at"), "outbox", ["next_attempt_at"], unique=False)
    op.create_index(op.f("ix_outbox_status"), "outbox", ["status"], unique=False)
    op.create_index(op.f("ix_outbox_target"), "outbox", ["target"], unique=False)

    op.create_table(
        "dead_letter",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("outbox_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["outbox_id"], ["outbox.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outbox_id"),
    )


def downgrade() -> None:
    op.drop_table("dead_letter")
    op.drop_index(op.f("ix_outbox_target"), table_name="outbox")
    op.drop_index(op.f("ix_outbox_status"), table_name="outbox")
    op.drop_index(op.f("ix_outbox_next_attempt_at"), table_name="outbox")
    op.drop_index(op.f("ix_outbox_control_id"), table_name="outbox")
    op.drop_table("outbox")
    op.drop_index(op.f("ix_message_log_control_id"), table_name="message_log")
    op.drop_table("message_log")
    op.drop_table("call_event")
    op.drop_index(op.f("ix_assignment_stay_id"), table_name="assignment")
    op.drop_table("assignment")
    op.drop_index(op.f("ix_patient_stay_patient_id"), table_name="patient_stay")
    op.drop_table("patient_stay")
    op.drop_index(op.f("ix_room_mapping_hospital_code"), table_name="room_mapping")
    op.drop_table("room_mapping")
    op.drop_index(op.f("ix_room_bed_label"), table_name="room")
    op.drop_table("room")
