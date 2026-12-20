"""NGO-scoped skill versions (ADR-029, REQ-SKL-004/005)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20

An NGO's own wording for a runtime message skill, versioned and reversible. Row-level security keeps each
NGO's versions to itself (same agency policy as the other agency tables).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"


def upgrade() -> None:
    op.create_table(
        "skill_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("agency_id", sa.UUID(), sa.ForeignKey("agencies.id"), nullable=False),
        sa.Column("skill_id", sa.String(length=60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("body", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agency_id", "skill_id", "version"),
    )
    op.create_index("ix_skill_versions_agency_id", "skill_versions", ["agency_id"])
    op.create_index("ix_skill_versions_status", "skill_versions", ["status"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON skill_versions TO {APP}")
    op.execute("ALTER TABLE skill_versions ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON skill_versions USING {AGENCY} WITH CHECK {AGENCY}")


def downgrade() -> None:
    op.drop_table("skill_versions")
