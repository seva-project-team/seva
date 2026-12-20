"""two-step sign-in for admins (REQ-IDN-004, ADR-023)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20

Adds the authenticator secret (encrypted), a pending secret during setup, the last used time step (no replay)
and hashed recovery codes to users; and per-browser-session second-factor state to web_sessions. No new tables,
so no new row-level security policy: users and web_sessions stay platform tables, as since 0001.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("mfa_secret", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_pending_secret", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("mfa_last_step", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("mfa_recovery", postgresql.JSONB(), nullable=False,
                                     server_default=sa.text("'[]'::jsonb")))
    op.add_column("web_sessions", sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("web_sessions", sa.Column("mfa_failures", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("web_sessions", "mfa_failures")
    op.drop_column("web_sessions", "mfa_verified_at")
    op.drop_column("users", "mfa_recovery")
    op.drop_column("users", "mfa_last_step")
    op.drop_column("users", "mfa_enabled_at")
    op.drop_column("users", "mfa_pending_secret")
    op.drop_column("users", "mfa_secret")
