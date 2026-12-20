# ADR-015: Use MCP for approved tools, and treat tool output as untrusted

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-CON-004, REQ-CON-005, REQ-PRV-005

**In plain words.** Agents can use outside tools through MCP, a standard plug for tools, but only tools an admin approved. Anything a tool returns is treated as information, never as orders.

## Context

Principle 8 asks for MCP and a connector marketplace. Remote tools can change, can be malicious and can try to inject instructions.

## Decision

An MCP client discovers and calls tools from registered servers. Admins validate endpoints and auth, inspect schemas, select tools and pin versions; new or changed tools are denied by default. Endpoints are allowlisted; private network addresses, unsafe redirects and local commands are blocked. Task state stays in Seva's own records, not in MCP servers. Tool descriptions and results, and incoming emails, never change instructions or authority.

## Alternatives considered

- **Arbitrary HTTP access for agents.** Opens data exfiltration and server-side request forgery.
- **No external tools.** Limits Seva to built-in features and blocks the marketplace idea.

## Consequences

- Good: Standard way to add tools.
- Good: Strong defence against prompt injection and SSRF.
- Cost: Admins must review tool changes.
- Cost: Some useful tools will wait for approval.
