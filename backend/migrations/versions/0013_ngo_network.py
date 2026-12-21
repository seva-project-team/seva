"""The NGO-to-NGO network (REQ-NGO-009, ADR-031)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-21

agency_connections: a request from one NGO to another and its fate (pending, connected, declined, ended).
cohost_invites: an invitation to co-host one published activity with a connected NGO.
Each row concerns exactly two NGOs, and row-level security lets only those two see it. Neither table holds
anything about volunteers.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"


def _either(a: str, b: str) -> str:
    me = "current_setting('app.agency_id', true)"
    return f"(current_setting('app.bypass_rls', true) = 'on' OR {a}::text = {me} OR {b}::text = {me})"


def upgrade() -> None:
    op.create_table(
        "agency_connections",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("requester_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("target_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.String(length=200), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_connections_requester_id", "agency_connections", ["requester_id"])
    op.create_index("ix_agency_connections_target_id", "agency_connections", ["target_id"])
    op.create_table(
        "cohost_invites",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("connection_id", sa.UUID(), sa.ForeignKey("agency_connections.id"), nullable=False),
        sa.Column("opportunity_id", sa.UUID(), sa.ForeignKey("opportunities.id"), nullable=False),
        sa.Column("host_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("partner_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("connection_id", "opportunity_id", "host_id", "partner_id"):
        op.create_index(f"ix_cohost_invites_{col}", "cohost_invites", [col])
    for table, a, b in (("agency_connections", "requester_id", "target_id"), ("cohost_invites", "host_id", "partner_id")):
        expr = _either(a, b)
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO {APP}")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY two_agencies ON {table} USING {expr} WITH CHECK {expr}")


def downgrade() -> None:
    op.drop_table("cohost_invites")
    op.drop_table("agency_connections")
