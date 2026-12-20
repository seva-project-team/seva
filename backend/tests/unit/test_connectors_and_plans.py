"""Unit tests: connector manifests, MCP endpoint safety, schema pinning, Manager plan ordering."""

import pytest

from app.connectors import registry
from app.connectors.base import ConnectorError
from app.connectors.mcp import schema_hash, validate_endpoint
from app.engine.manager import CyclicPlan, check_acyclic


# Covers: REQ-CON-001
def test_every_manifest_is_valid_and_planned_ones_are_marked():
    ms = registry.manifests()
    assert len(ms) >= 20
    for m in ms.values():
        registry.validate_manifest(m)
    assert not ms["whatsapp-business"]["implemented"]


@pytest.mark.parametrize("url", ["http://example.org/mcp", "https://127.0.0.1/mcp", "https://10.0.0.5/mcp",
                                 "https://169.254.169.254/latest"])
# Covers: REQ-PRV-005
def test_mcp_endpoints_must_be_https_and_public(url):
    with pytest.raises(ConnectorError):
        validate_endpoint(url, resolve=False)


# Covers: REQ-PRV-005
def test_simulated_mcp_host_is_allowed():
    validate_endpoint("https://forms.sim.seva.local/mcp")


# Covers: REQ-PRV-005
def test_schema_hash_changes_when_tool_schema_changes():
    a = {"name": "create_form", "inputSchema": {"type": "object"}}
    b = {"name": "create_form", "inputSchema": {"type": "object", "properties": {"x": {}}}}
    assert schema_hash(a) == schema_hash(dict(a)) != schema_hash(b)


# Covers: REQ-AGT-001
def test_plan_order_respects_dependencies():
    order = check_acyclic([{"key": "invite", "depends_on": ["recruit"]}, {"key": "recruit", "depends_on": []}])
    assert order.index("recruit") < order.index("invite")


# Covers: REQ-AGT-001
def test_cyclic_or_unknown_plans_are_rejected():
    with pytest.raises(CyclicPlan):
        check_acyclic([{"key": "a", "depends_on": ["b"]}, {"key": "b", "depends_on": ["a"]}])
    with pytest.raises(CyclicPlan):
        check_acyclic([{"key": "a", "depends_on": ["ghost"]}])
