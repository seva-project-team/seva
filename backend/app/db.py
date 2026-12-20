"""Database engine and tenant-scoped sessions.

How tenant isolation works (defence in depth):
1. Every API handler checks membership in code before touching agency data.
2. Each transaction also tells PostgreSQL which agency it acts for
   (`app.agency_id`). Row-level security policies hide every row of other
   agencies, so a forgotten WHERE clause still cannot leak data.

`SET LOCAL`-style settings vanish at commit, so we re-apply them at the start
of every transaction with an `after_begin` listener.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

_engine = None
_factory: sessionmaker | None = None


def engine():
    global _engine, _factory
    if _engine is None:
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10)
        _factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def reset_engine() -> None:
    global _engine, _factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _factory = None


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, transaction, connection) -> None:
    agency = session.info.get("agency_id")
    user = session.info.get("user_id")
    bypass = session.info.get("bypass_rls", False)
    connection.execute(
        text("select set_config('app.agency_id', :a, true), set_config('app.user_id', :u, true), "
             "set_config('app.bypass_rls', :b, true)"),
        {"a": str(agency) if agency else "", "u": str(user) if user else "", "b": "on" if bypass else "off"},
    )


def new_session(agency_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None,
                bypass_rls: bool = False) -> Session:
    engine()
    assert _factory is not None
    s = _factory()
    s.info["agency_id"] = agency_id
    s.info["user_id"] = user_id
    s.info["bypass_rls"] = bypass_rls
    return s


def set_scope(session: Session, agency_id: uuid.UUID | None, user_id: uuid.UUID | None = None) -> None:
    """Switch who the session acts for, effective immediately and for later transactions."""
    session.info["agency_id"] = agency_id
    session.info["user_id"] = user_id
    if session.in_transaction():
        session.execute(text("select set_config('app.agency_id', :a, true), set_config('app.user_id', :u, true)"),
                        {"a": str(agency_id) if agency_id else "", "u": str(user_id) if user_id else ""})


@contextmanager
def session_scope(agency_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None,
                  bypass_rls: bool = False) -> Iterator[Session]:
    s = new_session(agency_id, user_id, bypass_rls)
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
