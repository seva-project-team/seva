---
name: add-connector
description: Add a mail, calendar, meeting, messaging or MCP connector (ADR-014, ADR-015). Use when Seva needs to talk to a new outside service.
---
# Add a connector

1. Start with a **simulated** connector in `backend/app/connectors/`, implementing the base interface with deterministic results and "Simulated:" in user-visible text.
2. Add the live version to the catalogue as Planned. A live connector needs Siri Sanicum's approval before any real account, message or cost.
3. Declare the actions and their permission modes so the Steward can check them. The outbox carries idempotency keys for anything that sends.
4. Store any new table under a row-level security policy (see `migrations/security.py`). `tests/integration/test_rls_coverage.py` fails otherwise.
5. Tests:
   - unit: argument validation and simulated results;
   - integration: outbox exactly-once with a fault injected;
   - functional: the settings UI flow over HTTP, plus "planned connectors can't be activated".
6. Put all UI strings through `t()` with Kannada entries. Update README if users see it.
