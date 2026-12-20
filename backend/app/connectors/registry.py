"""Connector registry: manifests (JSON) + adapters (Python).

`manifests()` drives the Settings → Connectors UI. To add a connector, drop a
manifest JSON file in ./manifests and (if implemented) register an adapter.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .base import ConnectorAdapter
from .sim import SampleSms, SimCalendar, SimMail, SimMeet

MANIFEST_DIR = Path(__file__).parent / "manifests"
REQUIRED_KEYS = {"id", "version", "name", "category", "auth", "config_schema", "actions", "webhooks",
                 "rate_limit", "health_check", "implemented"}

_ADAPTERS: dict[str, ConnectorAdapter] = {a.id: a for a in (SimMail(), SimCalendar(), SimMeet(), SampleSms())}
_EXTRA: dict[str, dict] = {}


def validate_manifest(m: dict) -> None:
    missing = REQUIRED_KEYS - set(m)
    if missing:
        raise ValueError(f"Manifest {m.get('id')} missing {sorted(missing)}")
    for a in m["actions"]:
        for k in ("id", "scopes", "risk", "input_schema", "output_schema", "idempotent"):
            if k not in a:
                raise ValueError(f"Action {a.get('id')} in {m['id']} missing {k}")


@lru_cache
def _load() -> dict[str, dict]:
    out = {}
    for f in sorted(MANIFEST_DIR.glob("*.json")):
        m = json.loads(f.read_text())
        validate_manifest(m)
        out[m["id"]] = m
    return out


def manifests() -> dict[str, dict]:
    return {**_load(), **_EXTRA}


def manifest(connector_id: str) -> dict | None:
    return manifests().get(connector_id)


def adapter(connector_id: str) -> ConnectorAdapter | None:
    return _ADAPTERS.get(connector_id)


def register(m: dict, a: ConnectorAdapter | None = None) -> None:
    """Runtime registration (used by tests and by reviewed extensions)."""
    validate_manifest(m)
    _EXTRA[m["id"]] = m
    if a:
        _ADAPTERS[m["id"]] = a


def action_spec(connector_id: str, action: str) -> dict | None:
    m = manifest(connector_id)
    if not m:
        return None
    return next((a for a in m["actions"] if a["id"] == action), None)
