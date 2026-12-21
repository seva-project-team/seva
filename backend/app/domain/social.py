"""Social share cards (REQ-INS-004, REQ-PAS-006, ADR-031): what may appear on a shared card. Pure functions.

Three cards, each built only from fields that are already public or that the sharer owns:

* opportunity  a public, published activity: title, NGO, cause, coarse area, next date and places left. Never the
               private venue, meeting link, roster or who applied.
* impact       an NGO's month: verified hours, activities and how many volunteers, with fewer than
               MIN_PEOPLE volunteers shown only as "fewer than 10" so nobody can be singled out.
* share link   a volunteer's card for one of their own share links (REQ-PAS-006) is drawn in their browser and
               links to that share link, so it follows the share link's rule; the server adds nothing for it.

`og_tags` turns an opportunity card into link-preview tags for chat apps, escaped so a title can't inject HTML.
"""

from __future__ import annotations

import html
from datetime import datetime

MIN_PEOPLE = 10  # below this, a count of people is shown as "fewer than 10" (same rule as maps, REQ-INS-003)
PUBLIC_STATUSES = ("published", "full")


class SocialError(Exception):
    def __init__(self, message: str, status: int = 404):
        super().__init__(message)
        self.status = status


def opportunity_card(opp, agency, shifts: list[tuple], at: datetime) -> dict:
    """The public card for one activity, or SocialError(404) if it isn't public. `shifts` holds
    (shift, confirmed count) pairs."""
    if opp is None or agency is None or agency.state != "active" or opp.visibility != "public" \
            or opp.status not in PUBLIC_STATUSES:
        raise SocialError("This activity isn't public.")
    upcoming = sorted(((sh, n) for sh, n in shifts if sh.ends_at > at and sh.status in ("open", "full")),
                      key=lambda pair: pair[0].starts_at)
    return {"kind": "opportunity", "id": str(opp.id), "title": opp.title, "organization": agency.name,
            "verification": agency.verification, "cause": opp.cause,
            "description": (opp.description or "")[:280], "skills": list(opp.skills or []),
            "languages": list(opp.languages or []), "mode": opp.mode,
            "area": "" if opp.mode == "remote" else opp.area,
            "next": [{"starts_at": sh.starts_at.isoformat(), "ends_at": sh.ends_at.isoformat(),
                      "places_left": max(0, sh.capacity - n)} for sh, n in upcoming[:3]],
            "url": f"/o/{opp.id}"}


def people_band(n: int) -> dict:
    """A count of people that is safe to publish: exact from MIN_PEOPLE up, otherwise only 'fewer than 10'."""
    return {"count": n, "fewer_than": None} if n >= MIN_PEOPLE else {"count": None, "fewer_than": MIN_PEOPLE}


def impact_card(agency_name: str, month: str, minutes: int, volunteers: int, activities: int) -> dict:
    return {"kind": "impact", "organization": agency_name, "month": month, "hours": round(minutes / 60, 1),
            "activities": activities, "volunteers": people_band(volunteers)}


def og_tags(card: dict, base_url: str) -> str:
    """Link-preview meta tags for an opportunity card (Open Graph), HTML-escaped."""
    where = "Online" if card["mode"] == "remote" else card["area"]
    nxt = card["next"][0]["starts_at"][:10] if card["next"] else ""
    desc = " · ".join(x for x in (card["organization"], where, nxt, card["description"]) if x)
    url = base_url.rstrip("/") + card["url"]
    pairs = [("og:type", "website"), ("og:site_name", "Seva"), ("og:title", card["title"]),
             ("og:description", desc[:300]), ("og:url", url)]
    tags = [f'<meta property="{k}" content="{html.escape(v, quote=True)}">' for k, v in pairs]
    tags.append(f'<meta name="description" content="{html.escape(desc[:300], quote=True)}">')
    tags.append('<meta name="twitter:card" content="summary">')
    return "\n    ".join(tags)


def inject_head(index_html: str, card: dict, base_url: str) -> str:
    """index.html with the card's title and preview tags, so chat apps show a proper preview of /o/<id>."""
    title = html.escape(f"{card['title']} · {card['organization']} · Seva", quote=False)
    out = index_html.replace("</head>", f"    {og_tags(card, base_url)}\n  </head>", 1)
    if "<title>" in out:
        start, end = out.index("<title>"), out.index("</title>") + len("</title>")
        out = out[:start] + f"<title>{title}</title>" + out[end:]
    return out
