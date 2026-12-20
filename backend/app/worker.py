"""Background worker: routes broker events, runs due lane tasks, delivers the outbox.

Run:  uv run python -m app.worker

Durability in one paragraph: every unit of work is a database row. To work on
a row the worker takes a *lease* (lease_owner + lease_expires_at) inside a
`SELECT … FOR UPDATE SKIP LOCKED`, so two workers never grab the same row. If
a worker dies, its lease simply expires and another worker (or the same one
after restart) picks the row up again. Lanes are written so that running
them twice is harmless (idempotency keys, unique constraints).
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
import uuid
from datetime import timedelta

from sqlalchemy import and_, any_, exists, or_, select
from sqlalchemy.orm import aliased

from .clock import now
from .config import get_settings
from .db import session_scope
from .engine import broker, datarights, outbox
from .engine.lanes import HANDLERS, Ctx
from .engine.timeline import log
from .models import Agency, LaneTask, WorkflowRun

logging.basicConfig(level=logging.INFO, format="%(asctime)s worker %(message)s")
LOG = logging.getLogger("seva")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
RUNNABLE = ["pending", "waiting_participant", "waiting_provider", "retry_scheduled"]


def claim_task(lease_seconds: int) -> uuid.UUID | None:
    with session_scope(bypass_rls=True) as s:
        t = now(s)
        dep = aliased(LaneTask)
        unmet = exists().where(and_(dep.run_id == LaneTask.run_id, dep.key == any_(LaneTask.depends_on),
                                    dep.status != "completed"))
        q = (select(LaneTask)
             .outerjoin(WorkflowRun, WorkflowRun.id == LaneTask.run_id)
             .outerjoin(Agency, Agency.id == LaneTask.agency_id)
             .where(or_(and_(LaneTask.status.in_(RUNNABLE), LaneTask.next_wake_at <= t),
                        and_(LaneTask.status == "running", LaneTask.lease_expires_at < t)),
                    or_(LaneTask.scope == "personal", WorkflowRun.status == "running"),
                    or_(LaneTask.scope == "personal", Agency.state == "active"),  # suspended: no new work
                    ~unmet)
             .order_by(LaneTask.next_wake_at).limit(1).with_for_update(skip_locked=True, of=LaneTask))
        task = s.execute(q).scalar_one_or_none()
        if not task:
            return None
        # remember what it was waiting on: a resumed retry, provider wait or crashed pass reconciles first (ADR-009)
        task.state = {**(task.state or {}), "_resumed_from": task.status}
        task.status, task.lease_owner = "running", WORKER_ID
        task.lease_expires_at = t + timedelta(seconds=lease_seconds)
        return task.id


def run_task(task_id: uuid.UUID) -> None:
    with session_scope(bypass_rls=True) as probe:
        t = probe.get(LaneTask, task_id)
        scope = (t.agency_id, None) if t.scope == "agency" else (None, t.user_id)
    # the lane runs with the task's own scope: an NGO agent cannot see personal data and vice versa
    with session_scope(agency_id=scope[0], user_id=scope[1]) as s:
        task = s.get(LaneTask, task_id)
        if task.lease_owner != WORKER_ID:
            return
        run = s.get(WorkflowRun, task.run_id) if task.run_id else None
        handler = HANDLERS.get(task.key)
        try:
            with s.begin_nested():
                if handler is None:
                    raise KeyError(f"no lane handler for '{task.key}'")
                ctx = Ctx(s, task, run, now(s))  # starts a lifecycle pass (ADR-009)
                handler(ctx)
                ctx.finish()  # end-of-pass rules: e.g. nothing executed without validation
        except Exception as e:  # noqa: BLE001 - one lane failing must not stop the worker
            LOG.exception("lane %s failed", task.key)
            task.attempt += 1
            task.last_error = f"{type(e).__name__}: {e}"[:500]
            if task.attempt >= task.max_attempts:
                task.status, task.next_wake_at = "failed", None
                log(s, "failed", f"Lane failed after {task.attempt} attempts: {task.last_error}", task=task)
            else:
                task.status = "retry_scheduled"
                task.next_wake_at = now(s) + timedelta(seconds=min(300, 5 * 2 ** task.attempt))
                log(s, "retry", f"Retry {task.attempt}/{task.max_attempts} scheduled: {task.last_error}", task=task)
        if task.status == "running":  # handler forgot to set a state: park it safely
            task.status = "waiting_participant"
        task.lease_owner, task.lease_expires_at, task.updated_at = "", None, now(s)
        if run:
            run.steps_used += 1


def tick(lease_seconds: int | None = None) -> int:
    """One pass. Returns how many units of work were done (useful for tests and the demo)."""
    lease = lease_seconds or get_settings().lease_seconds
    done = broker.route_pending()
    for _ in range(20):
        tid = claim_task(lease)
        if not tid:
            break
        run_task(tid)
        done += 1
    for _ in range(50):
        if not outbox.dispatch_one(lease):
            break
        done += 1
    done += broker.route_pending()
    with session_scope(bypass_rls=True) as s:  # accounts past their 30-day deletion grace period (ADR-019)
        done += datarights.purge_due(s)
    return done


def drain(max_rounds: int = 50) -> int:
    total = 0
    for _ in range(max_rounds):
        n = tick()
        total += n
        if n == 0:
            break
    return total


def main() -> None:
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    LOG.info("started as %s", WORKER_ID)
    while not stop["flag"]:
        try:
            n = tick()
        except Exception:  # noqa: BLE001
            LOG.exception("tick failed")
            n = 0
        if n:
            LOG.info("did %d unit(s) of work", n)
        else:
            time.sleep(get_settings().worker_poll_seconds)
    LOG.info("stopped")


if __name__ == "__main__":
    main()
