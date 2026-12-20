"""Manager suggestions (ADR-021, REQ-AGT-010)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-20

One row per change the Manager proposes for a lane: what it would change, the evidence, the Steward's verdict and
the owner's answer. Denied rows stay for the audit trail and are never shown to owners. Agency-scoped, so it gets
the agency row-level security policy like every other agency table.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"


def upgrade() -> None:
    op.create_table(
        "manager_suggestions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("lane", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("change", postgresql.JSONB(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("steward_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("applied", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_manager_suggestions_agency_id", "manager_suggestions", ["agency_id"])
    op.create_index("ix_manager_suggestions_fingerprint", "manager_suggestions", ["fingerprint"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON manager_suggestions TO {APP}")
    op.execute("ALTER TABLE manager_suggestions ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON manager_suggestions USING {AGENCY} WITH CHECK {AGENCY}")


def downgrade() -> None:
    op.drop_table("manager_suggestions")
