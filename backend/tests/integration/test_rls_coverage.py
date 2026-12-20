"""Every table holding people's or NGOs' data has row-level security switched on (ADR-007)."""

from sqlalchemy import create_engine, text

from app.config import get_settings
from app.db import session_scope
from app.models import OtpChallenge, WebSession

# Tables deliberately without RLS, and why:
# - alembic_version: migration bookkeeping, no data
# - sim_clock: one row, the demo clock offset
# - agencies: public NGO directory entries (name, region, causes); private NGO data lives in other tables
ALLOWED_WITHOUT_RLS = {"alembic_version", "sim_clock", "agencies"}


# Covers: REQ-PRV-002
def test_every_table_has_row_level_security():
    eng = create_engine(get_settings().migration_database_url)
    with eng.connect() as c:
        rows = c.execute(text(
            "select c.relname, c.relrowsecurity, exists(select 1 from pg_policy p where p.polrelid = c.oid) "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'public' and c.relkind = 'r'")).all()
    eng.dispose()
    missing = sorted(name for name, rls, has_policy in rows
                     if name not in ALLOWED_WITHOUT_RLS and not (rls and has_policy))
    assert missing == [], f"tables without a row-level security policy: {missing}"


# Covers: REQ-PRV-002 REQ-IDN-004
def test_codes_and_sessions_are_invisible_to_a_normal_app_session():
    with session_scope(bypass_rls=True) as s:
        sessions = s.query(WebSession).count()
        assert sessions >= 0
    with session_scope() as s:  # app role, no bypass: as if a request handler queried directly
        assert s.query(WebSession).count() == 0
        assert s.query(OtpChallenge).count() == 0
