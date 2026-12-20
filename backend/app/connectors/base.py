"""Connector contract.

A connector is described by a JSON manifest (what it can do, which scopes and
risk each action has, how to configure it) and implemented by an adapter
(how to actually do it). The UI is generated from manifests, so a new
conforming connector appears in Settings → Connectors with no UI change.

Every action is called with an idempotency key. If the network fails after a
provider accepted our request, we can ask "did you already do key X?"
(`lookup`) instead of blindly retrying and creating a duplicate meeting.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ConnectorError(Exception):
    """kind: timeout | unavailable | auth | scope | bad_request | not_implemented"""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass
class ConnectorContext:
    agency_id: uuid.UUID
    account_id: uuid.UUID | None
    account_label: str = ""
    scopes: list[str] = field(default_factory=list)
    secret: str = ""
    config: dict = field(default_factory=dict)


@dataclass
class ActionResult:
    provider_ref: str
    data: dict[str, Any]


class ConnectorAdapter(ABC):
    id: str

    @abstractmethod
    def execute(self, ctx: ConnectorContext, action: str, payload: dict, idempotency_key: str) -> ActionResult: ...

    @abstractmethod
    def lookup(self, ctx: ConnectorContext, idempotency_key: str) -> ActionResult | None:
        """Reconciliation: find the result of an earlier call by its idempotency key."""

    @abstractmethod
    def read(self, ctx: ConnectorContext, provider_ref: str) -> dict | None:
        """Independent evidence for validation (e.g. does this booking really exist?)."""

    def health(self, ctx: ConnectorContext) -> tuple[bool, str]:
        return True, "ok"
