import pytest


@pytest.fixture(autouse=True, scope="module")
def _database(fresh_db):
    """Every module in this suite starts from the same seeded database."""
    yield
