"""Integration: with two mail accounts and routing set, the invitation lane sends from its chosen account."""

from sqlalchemy import select

from app import worker
from app.db import session_scope
from app.engine.actions import account_for
from app.models import ConnectorAccount, Outbox

from ..helpers import ids
from .test_workflow import _no_quiet_hours, publish_reading_club  # noqa: F401  (autouse: runs at any hour)


# Covers: REQ-CON-002
def test_invitations_use_the_routed_mail_account():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        main = s.execute(select(ConnectorAccount).where(ConnectorAccount.connector_id == "sim-mail")).scalar_one()
        vol = ConnectorAccount(agency_id=a, connector_id="sim-mail", label="Volunteer desk (fictional)",
                               config={"label": "Volunteer desk (fictional)",
                                       "routes": ["communications.send_message"]},
                               scopes=main.scopes, secret_encrypted=main.secret_encrypted, is_default=False)
        s.add(vol)
        s.flush()
        vol_id, main_id = vol.id, main.id
        assert account_for(s, a, "email", "communications", "send_message").id == vol_id
        assert account_for(s, a, "email", "manager", "send_message").id == main_id  # unrouted → default
    shift = publish_reading_club(a, users["lakshmi"], title="Routing check circle")
    worker.drain()
    with session_scope(agency_id=a) as s:
        subject = Outbox.payload["subject"].astext
        rows = s.execute(select(Outbox).where(Outbox.action == "send_message",
                                              subject.contains("Routing check"))).scalars().all()
        assert rows and all(r.account_id == vol_id for r in rows)
        assert all(r.status == "sent" for r in rows)
    assert shift
