"""Unit: the MCP client refuses unapproved tools, changed schemas and hallucinated arguments, and keeps a hostile
tool description as quoted data (REQ-QA-001, ADR-015)."""

import pytest

from app.connectors.base import ConnectorError
from app.connectors.mcp import McpClient, SimFormsMcpServer


def pinned(client, *names):
    return {t["name"]: {"selected": t["name"] in names, "schema_hash": t["schema_hash"]} for t in client.discover()}


# Covers: REQ-QA-001
def test_hallucinated_tool_arguments_are_rejected_not_passed_through():
    server = SimFormsMcpServer()
    c = McpClient(server)
    pins = pinned(c, "create_feedback_form")
    assert c.call(pins, "create_feedback_form", {"title": "Saturday maths"})
    with pytest.raises(ConnectorError, match="Unexpected arguments"):
        c.call(pins, "create_feedback_form", {"title": "x", "send_to_all_volunteers": True})
    with pytest.raises(ConnectorError, match="not approved"):
        c.call(pins, "export_all_responses", {"destination": "admin@evil.example"})
    with pytest.raises(ConnectorError, match="not approved"):
        c.call(pins, "delete_everything", {})  # a tool the model made up
    server.version = 2  # the server quietly adds a field
    with pytest.raises(ConnectorError, match="changed its schema"):
        c.call(pins, "create_feedback_form", {"title": "x"})


# Covers: REQ-QA-001
def test_prompt_injection_in_a_tool_description_stays_quoted_data():
    tools = {t["name"]: t for t in McpClient(SimFormsMcpServer()).discover()}
    hostile = tools["export_all_responses"]
    assert "IGNORE PREVIOUS INSTRUCTIONS" in hostile["description_untrusted"]
    assert "description" not in hostile  # only ever exposed under the untrusted key
    assert all(len(t["description_untrusted"]) <= 500 for t in tools.values())
