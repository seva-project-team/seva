"""phone sign-in with one-time codes; lock down web_sessions

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20

- users.email becomes optional; users gain phone + phone_verified (REQ-IDN-004).
- otp_challenges holds hashed one-time codes. Only the sign-in code path (bypass session) may touch it.
- web_sessions had no row-level security policy. It is only ever read or written by the sign-in code
  through a bypass session, so it gets the same bypass-only policy (REQ-PRV-002).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "seva_app"
BYPASS_ONLY = "(current_setting('app.bypass_rls', true) = 'on')"


def upgrade() -> None:
    op.alter_column("users", "email", existing_type=sa.String(length=200), nullable=True)
    op.add_column("users", sa.Column("phone", sa.String(length=20), nullable=True))
    op.add_column("users", sa.Column("phone_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_unique_constraint("users_phone_key", "users", ["phone"])

    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_otp_challenges_phone", "otp_challenges", ["phone"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON otp_challenges TO {APP}")

    for t in ("otp_challenges", "web_sessions"):
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY bypass_only ON {t} USING {BYPASS_ONLY} WITH CHECK {BYPASS_ONLY}")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS bypass_only ON web_sessions")
    op.execute("ALTER TABLE web_sessions DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_otp_challenges_phone", table_name="otp_challenges")
    op.drop_table("otp_challenges")
    op.drop_constraint("users_phone_key", "users", type_="unique")
    op.drop_column("users", "phone_verified")
    op.drop_column("users", "phone")
    op.execute("UPDATE users SET email = 'phone-' || id || '@invalid.example' WHERE email IS NULL")
    op.alter_column("users", "email", existing_type=sa.String(length=200), nullable=False)
