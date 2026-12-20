"""Test setup: a separate database (seva_test), reset and re-seeded for each test module.

Tests connect as the real application role (seva_app), so row-level security is
exercised exactly as in production.
"""

import os

os.environ.setdefault("SEVA_ENV", "test")
os.environ.setdefault("SEVA_DATABASE_URL", "postgresql+psycopg://seva_app:seva_app@localhost:5432/seva_test")
os.environ.setdefault("SEVA_MIGRATION_DATABASE_URL",
                      "postgresql+psycopg://seva_owner:seva_owner@localhost:5432/seva_test")

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app import seed  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import reset_engine  # noqa: E402


def reset_db() -> None:
    eng = create_engine(get_settings().migration_database_url)
    with eng.begin() as c:
        tables = [r[0] for r in c.execute(text(
            "select tablename from pg_tables where schemaname='public' and tablename not in ('alembic_version')"))]
        c.execute(text("TRUNCATE " + ", ".join(tables) + " CASCADE"))
        c.execute(text("INSERT INTO sim_clock (id, offset_seconds) VALUES (1, 0)"))
    eng.dispose()
    reset_engine()
    seed.run()


@pytest.fixture(autouse=True, scope="module")
def fresh_db():
    reset_db()
    yield
