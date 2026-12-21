"""The recursive self-learning loop (ADR-030, REQ-LRN-002 to REQ-LRN-010)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-20

learning_states: one row per NGO with the active, versioned configuration the agents use, the loop's own
thresholds, how each proposal kind has fared (the recursive step) and whether the NGO paused learning.
learning_proposals: every proposal and its fate, with the evidence, replay and slice numbers behind it.
Both are agency-scoped with row-level security. Neither holds personal data: only settings and counts.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"


def upgrade() -> None:
    op.create_table(
        "learning_states",
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("config_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("loop_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("kind_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cycle", sa.Integer(), server_default="0", nullable=False),
        sa.Column("paused", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("paused_by", sa.String(length=200), server_default="", nullable=False),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("agency_id"),
    )
    op.create_table(
        "learning_proposals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("artefact", sa.String(length=40), nullable=False),
        sa.Column("scope", sa.String(length=20), server_default="agency", nullable=False),
        sa.Column("old", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("new", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expected", sa.String(length=40), server_default="", nullable=False),
        sa.Column("rank_score", sa.Float(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason_code", sa.String(length=40), server_default="", nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("replay", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("slice", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("config_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_by", sa.String(length=200), server_default="agent:learning", nullable=False),
        sa.Column("decided_by", sa.String(length=200), server_default="", nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_proposals_agency_id", "learning_proposals", ["agency_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON learning_states TO {APP}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON learning_proposals TO {APP}")
    for table in ("learning_states", "learning_proposals"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY scope_isolation ON {table} USING {AGENCY} WITH CHECK {AGENCY}")


def downgrade() -> None:
    op.drop_table("learning_proposals")
    op.drop_table("learning_states")
