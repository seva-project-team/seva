"""account deletion grace period and purge marker (ADR-019, REQ-PRV-007)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20

A person may ask to delete their account. `deletion_requested_at` starts a 30-day grace period (they can cancel);
after it the purge job erases their personal data and sets `purged_at`. The users row stays as an anonymous
tombstone so the hours NGOs verified keep their totals.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_deletion_requested_at", "users", ["deletion_requested_at"])


def downgrade() -> None:
    op.drop_index("ix_users_deletion_requested_at", table_name="users")
    op.drop_column("users", "purged_at")
    op.drop_column("users", "deletion_requested_at")
