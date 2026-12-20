"""Test setup shared by all three suites.

- tests/unit:        pure functions, no database, no network. Fast.
- tests/integration: domain services and the worker against a real PostgreSQL (seva_test).
- tests/functional:  whole features through the HTTP API, as a user would drive them.

Integration and functional modules get a freshly reset and re-seeded database (fresh_db).

Tests connect as the real application role (seva_app), so row-level security is
exercised exactly as in production.
"""

import os

os.environ.setdefault("SEVA_ENV", "test")
os.environ.setdefault("SEVA_DATABASE_URL", "postgresql+psycopg://seva_app:seva_app@localhost:5432/seva_test")
os.environ.setdefault("SEVA_MIGRATION_DATABASE_URL",
                      "postgresql+psycopg://seva_owner:seva_owner@localhost:5432/seva_test")

import pytest  # noqa: E402

from app import seed  # noqa: E402


def reset_db() -> None:
    seed.reset()


@pytest.fixture(scope="module")
def fresh_db():
    reset_db()
    yield
