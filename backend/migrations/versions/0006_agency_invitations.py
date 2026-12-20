"""verified invitation linking (REQ-IDN-003)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20

An NGO invites a person by phone or email. Only a hash of the contact and a masked hint are stored, plus a hash
of the one-time link token. Rows are scoped to the inviting agency by row-level security; the person accepting is
matched through the system scope by token, and only if their own verified phone or email has the same hash.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"


def upgrade() -> None:
    op.create_table(
        "agency_invitations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("target_hash", sa.String(length=64), nullable=False),
        sa.Column("target_hint", sa.String(length=80), nullable=False),
        sa.Column("roles", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("invited_by", sa.String(length=200), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_agency_invitations_agency_id", "agency_invitations", ["agency_id"])
    op.create_index("ix_agency_invitations_target_hash", "agency_invitations", ["target_hash"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON agency_invitations TO {APP}")
    op.execute("ALTER TABLE agency_invitations ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON agency_invitations USING {AGENCY} WITH CHECK {AGENCY}")


def downgrade() -> None:
    op.drop_table("agency_invitations")
