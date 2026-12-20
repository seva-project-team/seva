"""append-only outcome store (ADR-030, REQ-LRN-001)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20

Outcome signals from every run (replies, confirmations, no-shows, cancellations, suggestion decisions, Steward
denials, hours corrections, latency, cost), scoped to one agency by row-level security. The application role may
insert and read but never update or delete, so the evidence the learning loop relies on cannot be rewritten.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"


def upgrade() -> None:
    op.create_table(
        "outcome_signals",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=True),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("lane", sa.String(length=40), nullable=False),
        sa.Column("signal", sa.String(length=40), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("skill_id", sa.String(length=60), nullable=False),
        sa.Column("skill_version", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(length=80), nullable=False),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key"),
    )
    op.create_index("ix_outcome_signals_agency_id", "outcome_signals", ["agency_id"])
    op.create_index("ix_outcome_signals_run_id", "outcome_signals", ["run_id"])
    op.create_index("ix_outcome_signals_signal", "outcome_signals", ["signal"])
    op.execute(f"GRANT SELECT, INSERT ON outcome_signals TO {APP}")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE outcome_signals_id_seq TO {APP}")
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON outcome_signals FROM {APP}")
    op.execute("ALTER TABLE outcome_signals ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON outcome_signals USING {AGENCY} WITH CHECK {AGENCY}")


def downgrade() -> None:
    op.drop_table("outcome_signals")
