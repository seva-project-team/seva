"""QR check-in for attendance (REQ-PAS-004, issue #46)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-20

checkin_codes: short-lived codes an NGO shows at the venue (hash only; agency row-level security).
checkins: one self check-in per commitment, readable by the NGO and by the volunteer it is about (dual policy).
A check-in never creates hours; only coordinator verification does. No volunteer location is stored.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"
DUAL = ("(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true)"
        " OR user_id::text = current_setting('app.user_id', true))")


def upgrade() -> None:
    op.create_table(
        "checkin_codes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("shift_id", sa.UUID(), sa.ForeignKey("shifts.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("anchor_lat", sa.Float(), nullable=True),
        sa.Column("anchor_lng", sa.Float(), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_checkin_codes_agency_id", "checkin_codes", ["agency_id"])
    op.create_index("ix_checkin_codes_shift_id", "checkin_codes", ["shift_id"])
    op.create_table(
        "checkins",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("shift_id", sa.UUID(), sa.ForeignKey("shifts.id"), nullable=False),
        sa.Column("commitment_id", sa.UUID(), sa.ForeignKey("commitments.id"), nullable=False),
        sa.Column("code_id", sa.UUID(), sa.ForeignKey("checkin_codes.id"), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("near_venue", sa.Boolean(), nullable=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("commitment_id"),
    )
    op.create_index("ix_checkins_agency_id", "checkins", ["agency_id"])
    op.create_index("ix_checkins_user_id", "checkins", ["user_id"])
    op.create_index("ix_checkins_shift_id", "checkins", ["shift_id"])
    op.execute(f"GRANT SELECT, INSERT ON checkin_codes TO {APP}")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON checkins TO {APP}")
    for table, rule in (("checkin_codes", AGENCY), ("checkins", DUAL)):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY scope_isolation ON {table} USING {rule} WITH CHECK {rule}")


def downgrade() -> None:
    op.drop_table("checkins")
    op.drop_table("checkin_codes")
