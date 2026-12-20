"""Integration: deploying again keeps the data exactly as it was (REQ-OPS-001)."""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app import seed
from app.config import get_settings


def snapshot() -> dict[str, str]:
    """A fingerprint of every row in every table, read as the table owner (the app may not read private ones)."""
    with create_engine(get_settings().migration_database_url).connect() as s:
        tables = s.execute(text("select tablename from pg_tables where schemaname='public' order by 1")).scalars().all()
        return {t: s.execute(text(
            f"select count(*) || ':' || coalesce(md5(string_agg(r::text, '|' order by r::text)), '') from \"{t}\" r"
        )).scalar() for t in tables}


# Covers: REQ-OPS-001
def test_migrating_and_seeding_again_changes_no_row():
    before = snapshot()
    assert [t for t in ("users", "shifts", "memberships", "agencies") if before[t].startswith("0:")] == []
    command.upgrade(Config("alembic.ini"), "head")
    seed.run()
    assert snapshot() == before
