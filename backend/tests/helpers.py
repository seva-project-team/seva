from sqlalchemy import select

from app.db import session_scope
from app.models import Agency, Opportunity, Shift, User


def ids():
    """(users by email prefix, agencies by slug, shift ids by opportunity title ordered by start)."""
    with session_scope(bypass_rls=True) as s:
        users = {u.email.split("@")[0]: u.id for u in s.execute(select(User)).scalars()}
        agencies = {a.slug: a.id for a in s.execute(select(Agency)).scalars()}
        rows = s.execute(select(Shift, Opportunity).join(Opportunity, Opportunity.id == Shift.opportunity_id)
                         .order_by(Shift.starts_at)).all()
        by_title: dict[str, list] = {}
        for sh, o in rows:
            by_title.setdefault(o.title, []).append(sh.id)
    return users, agencies, by_title
