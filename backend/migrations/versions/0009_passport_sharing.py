"""Passport certificates and share links (ADR-018, REQ-PAS-002, REQ-PAS-003)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-20

A verified service record is the NGO's certificate. The issuing NGO can withdraw it with a reason, so the record
gains revoked_reason / revoked_by / revoked_at. Volunteers share parts of their passport through share_links: only
a hash of the link token is stored. share_links is personal data, so it gets the personal row-level security policy.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
PERSONAL = "(current_setting('app.bypass_rls', true) = 'on' OR user_id::text = current_setting('app.user_id', true))"


def upgrade() -> None:
    op.add_column("service_records", sa.Column("revoked_reason", sa.String(length=300), nullable=False,
                                               server_default=""))
    op.add_column("service_records", sa.Column("revoked_by", sa.String(length=200), nullable=False,
                                               server_default=""))
    op.add_column("service_records", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "share_links",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("agency_ids", postgresql.ARRAY(sa.UUID()), nullable=False, server_default="{}"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_share_links_user_id", "share_links", ["user_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON share_links TO {APP}")
    op.execute("ALTER TABLE share_links ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON share_links USING {PERSONAL} WITH CHECK {PERSONAL}")


def downgrade() -> None:
    op.drop_table("share_links")
    for c in ("revoked_at", "revoked_by", "revoked_reason"):
        op.drop_column("service_records", c)
