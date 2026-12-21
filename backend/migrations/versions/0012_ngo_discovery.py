"""The NGO discovery agent (REQ-NGO-006, ADR-025, ADR-031)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-21

ngo_prospects: NGOs found in a (fictional) public registry, with the drafted invitation and its fate.
do_not_contact: organizations that must never be contacted again.
Both are platform tables: only platform code (a bypass session behind the reviewer check) may read or write
them, so a normal app session sees no rows.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
BYPASS_ONLY = "(current_setting('app.bypass_rls', true) = 'on')"


def upgrade() -> None:
    op.create_table(
        "ngo_prospects",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("registry_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("agency_type", sa.String(length=30), nullable=False),
        sa.Column("district", sa.String(length=120), nullable=False),
        sa.Column("causes", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("contact", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("draft", sa.Text(), nullable=False),
        sa.Column("draft_edited_by", sa.String(length=200), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False),
        sa.Column("decided_reason", sa.String(length=500), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_message", sa.Text(), nullable=False),
        sa.Column("agency_id", sa.UUID(), nullable=True),
        sa.Column("run", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("registry_id"),
    )
    op.create_index("ix_ngo_prospects_agency_id", "ngo_prospects", ["agency_id"])
    op.create_index("ix_ngo_prospects_token_hash", "ngo_prospects", ["token_hash"])
    op.create_table(
        "do_not_contact",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("registry_id", sa.String(length=40), nullable=False),
        sa.Column("contact_hash", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("added_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_do_not_contact_registry_id", "do_not_contact", ["registry_id"])
    op.create_index("ix_do_not_contact_contact_hash", "do_not_contact", ["contact_hash"])
    for table in ("ngo_prospects", "do_not_contact"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO {APP}")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY platform_only ON {table} USING {BYPASS_ONLY} WITH CHECK {BYPASS_ONLY}")


def downgrade() -> None:
    op.drop_table("do_not_contact")
    op.drop_table("ngo_prospects")
