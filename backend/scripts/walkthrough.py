"""Live M1 walkthrough against a running API (default http://localhost:8000).

Runs the V2 M1 story end to end over HTTP and proves the worker restart is safe:
  1. Asha (one account) joins NGO B and accepts NGO A's Saturday 9-11 shift.
  2. NGO B offers its overlapping 10-12 slot: Asha gets a private conflict; B's roster never mentions A.
  3. B offers its later 14-16 slot: confirmed. Asha's calendar shows both; each NGO sees only its own.
  4. NGO A publishes an auto-staffed opportunity; the worker queues an invitation email.
     The simulated mail provider "times out after commit"; we kill the worker (SIGKILL) and start a new one.
     Exactly one email exists afterwards.

Usage: uv run python scripts/walkthrough.py   (expects a freshly seeded database and NO worker running)
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

BASE = os.environ.get("SEVA_URL", "http://localhost:8000")
H = {"X-Seva": "1"}
IST = timezone(timedelta(hours=5, minutes=30))


def login(email: str, workspace: str | None = None) -> httpx.Client:
    c = httpx.Client(base_url=BASE, headers=H, timeout=30)
    c.post("/api/demo/login", json={"email": email}).raise_for_status()
    if workspace:
        c.post("/api/me/workspace", json={"workspace": workspace}).raise_for_status()
    return c


def step(msg: str) -> None:
    print(f"\n== {msg}")


def ok(msg: str) -> None:
    print(f"   PASS  {msg}")


def main() -> int:
    asha = login("asha@seva.demo")
    orgs = {o["name"]: o["id"] for o in asha.get("/api/organizations").json()}
    A = next(v for k, v in orgs.items() if k.startswith("Malnad"))
    B = next(v for k, v in orgs.items() if k.startswith("Tunga"))
    lakshmi, farah = login("lakshmi@seva.demo", A), login("farah@seva.demo", B)

    step("1. One volunteer account joins a second NGO and accepts NGO A's shift")
    asha.post(f"/api/organizations/{B}/join", json={}).raise_for_status()
    shifts = {(s["agency_name"][:5], s["starts_at"][11:16]): s["shift_id"] for s in asha.get("/api/me/discover").json()}

    def apply_and_offer(shift: str, ngo: httpx.Client) -> str:
        r = asha.post(f"/api/shifts/{shift}/apply", json={})
        r.raise_for_status()
        ngo.post(f"/api/agency/applications/{r.json()['application_id']}/offer").raise_for_status()
        return next(a for a in asha.get("/api/me/applications").json() if a["shift_id"] == shift)["offer"]["id"]

    a_shift = shifts[("Malna", "03:30")]  # 09:00 IST stored as UTC
    o1 = apply_and_offer(a_shift, lakshmi)
    asha.post(f"/api/me/offers/{o1}/accept", json={}).raise_for_status()
    ok("Asha confirmed for Saturday maths tutoring (NGO A, 9-11 IST)")

    step("2. NGO B offers an overlapping slot")
    b_early, b_late = shifts[("Tunga", "04:30")], shifts[("Tunga", "08:30")]
    o2 = apply_and_offer(b_early, farah)
    r = asha.post(f"/api/me/offers/{o2}/accept", json={})
    assert r.status_code == 409 and r.json()["code"] == "time_conflict", r.text
    ok(f"Accept refused privately; only Asha sees: {r.json()['private']['overlaps'][0]}")
    asha.post(f"/api/me/offers/{o2}/decline").raise_for_status()
    roster = farah.get(f"/api/agency/shifts/{b_early}").json()
    assert "Malnad" not in str(roster) and "tutoring" not in str(roster).lower()
    ok("NGO B's roster says only 'declined', with no mention of NGO A or why")

    step("3. NGO B offers its later slot")
    o3 = apply_and_offer(b_late, farah)
    asha.post(f"/api/me/offers/{o3}/accept", json={}).raise_for_status()
    cal = [c for c in asha.get("/api/me/calendar").json() if c["status"] == "confirmed"]
    assert len(cal) == 2
    ok("Asha's calendar: " + "; ".join(f"{c['opportunity_title']} ({c['agency_name'][:6]})" for c in cal))
    a_roster = str(lakshmi.get(f"/api/agency/shifts/{a_shift}").json())
    assert "Tunga" not in a_roster and "Computer" not in a_roster
    ok("NGO A's roster shows only its own shift")

    step("4. Agent invitation survives a worker crash without a duplicate email")
    # capacity 4 = every eligible member gets an offer; only Asha consented to email from NGO A
    sat = datetime.fromisoformat(cal[0]["starts_at"]).astimezone(IST).date() + timedelta(days=7)
    start = datetime(sat.year, sat.month, sat.day, 16, 0, tzinfo=IST)
    # first send attempt hits a simulated outage, so the invitation sits queued for retry
    lakshmi.post("/api/demo/fault", json={"agency_id": A, "target": "sim-mail", "fault": "outage"})
    lakshmi.post("/api/agency/opportunities", json={
        "title": "Evening reading circle", "skills": ["teaching"], "languages": ["kn"], "area": "Vinoba Nagar",
        "offer_policy": "auto", "visibility": "members", "publish": True,
        "shifts": [{"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=2)).isoformat(),
                    "capacity": 4}],
    }).raise_for_status()
    before = len(lakshmi.get("/api/demo/mailbox").json())
    w = subprocess.Popen([sys.executable, "-m", "app.worker"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ob = []
    for _ in range(60):
        ob = [o for o in lakshmi.get("/api/agency/outbox").json() if o["connector"] == "sim-mail"]
        if ob and ob[0]["attempts"] >= 1:
            break
        time.sleep(0.5)
    assert ob and ob[0]["status"] != "sent", ob
    print(f"   ...  invitation queued: status {ob[0]['status']}, attempts {ob[0]['attempts']} ({ob[0]['last_error']})")
    w.send_signal(signal.SIGKILL)
    w.wait()
    print("   ...  worker killed with SIGKILL while the invitation was queued; starting a fresh worker")
    # the retry will reach the provider, which commits and then 'times out', the worst case for duplicates
    lakshmi.post("/api/demo/fault", json={"agency_id": A, "target": "sim-mail", "fault": "timeout_after_commit"})
    lakshmi.post("/api/demo/clock", json={"seconds": 600})  # let the retry backoff elapse on the demo clock
    w2 = subprocess.Popen([sys.executable, "-m", "app.worker"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            ob = [o for o in lakshmi.get("/api/agency/outbox").json() if o["connector"] == "sim-mail"]
            if ob and ob[0]["status"] == "sent":
                break
            time.sleep(0.5)
    finally:
        w2.terminate()
    mail = lakshmi.get("/api/demo/mailbox").json()
    keys = [m["key"] for m in mail]
    assert ob and ob[0]["status"] == "sent", ob
    assert len(mail) - before == 1 and len(keys) == len(set(keys)), mail
    ok(f"outbox 'sent' after reconciliation; simulated mailbox gained exactly 1 message (key {ob[0]['key'][:24]}…)")
    print("\nAll M1 walkthrough checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
