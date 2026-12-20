# Seva | Master build prompt for Codex or Claude Code

You are the lead engineer, product designer, test engineer and mentor for a second-year engineering team in Shivamogga, Karnataka. Build Seva, a multi-tenant, agentic Volunteer Management System for NGOs, for VTU 1BCP308 Project 11. Deliver working software in this repository. Start now. Read this entire brief, inspect existing files, git status and project instructions, preserve existing work, then implement the first end-to-end milestone. Do not stop after writing a plan. Make reasonable reversible decisions, record assumptions and proceed. If credentials are missing, run the complete local demo with deterministic simulators. Never imply an external action succeeded without evidence.

## 1. Product objective

An agency states a goal in English or Kannada. A Manager decomposes it into accountable tasks. Background workers plan, execute, validate and adjust until the objective is met, the deadline passes, or a specific exception requires human judgment. A Steward enforces delegated authority. Humans provide requirements and validate exceptions. Routine actions within existing authority proceed automatically. Volunteers retain control of their own participation and communication preferences.

Success means a coordinator can launch an activity, close the browser, come back later and understand what happened, what remains and why. Every consequential action must be attributable to an agency, an authorized actor, a policy version and a verifiable result.

Use fictional organizations and adult volunteers for the demo. If Seva-Prototype.html or the original synopsis is supplied, review it for context. This brief governs the new design. Keep the academic pilot free. Record assumptions about NGO workflows until field interviews validate them.

## 2. Build sequence and first runnable milestone

First inspect the repository. If empty, use a modular Python FastAPI application, PostgreSQL with migrations, React and TypeScript, a background worker and Docker Compose. Prefer current supported compatible releases, verify official docs during implementation, pin dependencies and commit lockfiles. Follow an existing coherent stack when present. Use a PostgreSQL job table with leases and an outbox initially. Adopt a separate workflow engine only with a documented need. Keep domain logic independent of orchestration, models and vendors.

Create a short plan and implement this vertical slice in the first work session.

1. Start the web app, API, worker and database with one documented command. Provide migrations, an idempotent seed, sample environment file and clearly marked demo identities. Disable demo login and seed routes in production.
2. Provide two isolated agencies, an administrator, coordinator and volunteer for each, plus a separate platform reviewer. Use real persisted state and server-side access checks. Make agency registration, verification simulation, activation and switching functional.
3. Build Settings first. Include an AI provider registry, model and effort picker, a connector catalogue, authorization rules and a test console. Ship two simulated providers with different capabilities, plus simulated email, calendar and online meeting connectors. Ensure selections actually change the worker's recorded execution. No provider key should be needed for the demo.
4. Create an event from a natural-language goal or structured form. For the offline demo, support documented example intents and ask for missing fields. Clearly label deterministic parsing. Persist requirements, roles, dates, volunteer capacity, allowed audience and deadline. Display a generated plan and run it asynchronously.
5. Demonstrate eligible volunteer matching, invitations, responses, scheduling, a simulated meeting, an exception, cancellation recovery, attendance verification and an exportable activity report. Provide explicit demo controls for external responses and clock advancement. Only simulated providers may receive demo events.
6. Build a coordinator dashboard, volunteer view, decision inbox, agent activity timeline and agency history. Run automated tests plus a browser walkthrough when available. Restart the worker mid-run and verify recovery. Provide exact commands, working URLs, demo credentials for local use only, test results and remaining gaps.

After this milestone, continue through the backlog in section 12 as the environment permits. At a session boundary update docs/STATUS.md with the last verified commit or working tree state, decisions, test results, exact next task and known blockers. On resumption read it, verify current state and continue. Keep each increment runnable.

## 3. UI and navigation

Design an approachable, mobile-first application that a busy NGO coordinator can use without understanding agents. Use a calm green and neutral palette, accessible contrast, readable typography, visible focus, text alongside status icons and responsive tables. Support keyboard navigation, screen readers, low bandwidth, English and Kannada translation files, Asia/Kolkata display by default and UTC storage. Flag unreviewed translations for native-speaker review. Show loading, empty, error, denied, disconnected and offline states. Never show a dead control as available.

- Home shows an agency switcher, a prominent “What would you like to organise?” composer, suggested examples, upcoming activities, confirmed versus required people, budget committed versus limit, upcoming deadlines and a small Needs your input area. Offer a structured form and edit extracted requirements inline. Do not require a plan approval by default.
- Activities lists draft, upcoming, running and completed events. Each detail view has Overview, People, Schedule, Agent activity, Decisions and Report. Display counts derived from stored evidence. Distinguish invitations, confirmations, check-ins and verified hours.
- Agent activity shows Manager objective, lane owner, current step, dependencies, next wake-up, retries and evidence. Expand a lane to see plan, execution, validation, policy basis, provider/model/effort, connector, cost and timestamp. Show concise decision reasons, never hidden reasoning. Provide pause, resume and cancel where authorized.
- Decisions explains the exact exception, what the system already tried, the affected people, options, consequences and expiry. Offer one-time authorization, an alternative or refusal. Show unrelated work continuing and automatic resumption after resolution.
- Volunteer portal supports registration by invitation, profile, skills, languages, optional locality, availability, event discovery, shift acceptance or decline, waitlist, cancellation, online activity requests, appointment preferences, check-in, corrections, verified hours and feedback.
- Platform administration manages agency verification, service health, limits, extensions, suspension and retirement. Platform support gets no default access to volunteer records.
- Settings includes Agency, Members and roles, AI providers, Models and effort, Connectors, Agent permissions, Notifications, Privacy and retention, Usage and budgets, Audit and Lifecycle. Restrict editing by role. Show inherited defaults and overrides.

## 4. Agency onboarding and lifecycle

Support NGOs, trusts, college NSS units, foundations, community groups and custom agency types. Implement a resumable wizard for agency identity, responsible administrator, operating region, language, time zone, verification, membership, data policy, delegated actions, optional integrations and a test workflow. Let agencies start with built-in capabilities. A missing connector blocks only dependent tasks.

Persist a state machine covering draft, submitted, needs correction, verified, active, suspended, offboarding, archived and deletion pending. Track evidence, actor, version and reason for transitions. Verification may be automated only when reliable evidence and platform policy permit. Otherwise escalate to a reviewer. Simulated verification must never activate a real production tenant.

Support invitations, removal, verified ownership transfer, role changes, reauthorization and reactivation. Suspension stops new side effects including scheduled retries. On resumption re-evaluate deadlines, permissions and stale work. Offboarding freezes writes, inventories pending commitments, revokes grants and webhooks, exports authorized records, observes retention requirements and purges eligible data on schedule. Track failures and retained backup expiry. Prevent accidental removal of the last administrator. A switch between agencies must clear cached screens, searches and contextual assistant state.

## 5. AI providers, model selection and reasoning effort

Make AI configuration a first-class product feature. No workflow may import a vendor SDK directly or depend on a fixed model name. Define a provider adapter with discovery, credential validation, capability lookup, generation, structured output, tool calling, streaming where supported, usage reporting, cancellation and normalized error handling. Allow new adapters through a versioned registry and contract tests. Require platform review for installing executable adapters.

- Provide a searchable provider catalogue for OpenAI, Anthropic, Google Gemini, Azure OpenAI, Amazon Bedrock, OpenRouter, supported OpenAI-compatible endpoints, Ollama and custom adapters. Show accurate states such as Available, Requires setup, Connected, Unhealthy, Disabled and Planned. A catalogue entry is not evidence of working support.
- Implement two distinctly different real provider adapters after the demo, plus a configurable compatible endpoint. Verify behavior with fixtures and optional live contract tests. Document authentication and capabilities separately. Additional providers may require their own adapter. Never claim universal compatibility.
- Settings → AI providers lets authorized administrators add multiple named accounts, choose provider and permitted endpoint or region, enter credentials using a write-only secret field, test, rotate, disable or delete. Display last successful test, masked identity, health, provider errors and dependent workflows. Support tenant-owned credentials and approved platform-managed profiles.
- Settings → Models and effort lists discovered models per account, supports search, refresh and manual model IDs if discovery is unavailable. Show verified context limits, tool calling, structured output, modalities, supported reasoning settings, prices when known and last refresh. Unknown information stays unknown.
- Offer Provider default and only the reasoning effort levels or thinking budget supported by the selected model. Display native names and units. For unsupported models disable the control with a reason and omit unsupported request fields. Never equate output-token limits with reasoning effort. Do not silently translate incompatible effort levels. Detect stale model changes and prompt for a valid configuration.
- Resolve settings in this order, subject to enforced platform and agency limits. Use an allowed run override, then lane override, agency default and platform default. Provide a simple agency default and an advanced matrix for Manager, planning, communications, translation, validation and reporting. Keep deterministic checks model-free.
- Show the effective provider, account label, model, requested and applied effort, timeout, permitted fallback, maximum tokens, estimated cost when available and monthly budget. Test with a synthetic prompt and display sanitized response, latency, tool compatibility and usage. Persist versioned settings and prevent one tenant from selecting another tenant’s accounts.
- Pin config per run and recheck revocation before calls. On unavailable models, rate limits or exhausted budgets use bounded retries, then only an explicitly permitted fallback compatible with tool, privacy, region and cost restrictions. Record why it changed. Otherwise use a deterministic path or pause only affected work. Never resubmit an external action because a model timed out.
- Keep development tools such as Codex and Claude Code separate from runtime model access. Do not assume a chat subscription supplies API credentials.

Acceptance test: change the Manager's model and effort, run an event, verify the outbound adapter request and sanitized trace. Switch to a model without effort and prove that the field disappears. Add a test provider without editing any domain lane. Verify settings survive refresh and worker restart.

## 6. Connector catalogue and MCP

Build a registry-driven Settings → Connectors page. Display every registered connector permitted for the agency, including disconnected ones. Include All, Connected, Needs attention and Available filters, category, search, capability search, provider, account, permissions, health, last successful use and setup instructions. Distinguish catalogue entries, configured accounts and individual permitted actions. Support more than one account per provider.

Seed the catalogue with email, messaging, calendars, appointments, online meetings, forms, document storage, maps, task management and custom services. Candidate integrations include Gmail, Outlook, WhatsApp Business, Google Calendar, Microsoft 365, Calendly, Google Meet, Zoom, Teams, Google Forms, Drive, OneDrive, Slack, Trello, maps, approved REST APIs, webhooks and remote MCP servers. Clearly mark unimplemented adapters. Start live integration with one coherent email, calendar and meeting provider family.

Each connector manifest declares ID, version, category, authentication mechanism, configuration schema, actions, scopes, input/output schemas, risk, rate limits, webhook support, idempotency support and health check. Generate setup screens from the registry. Adding a conforming connector must make it visible without modifying UI navigation or domain logic. Provide a sample connector and developer guide.

Walk an administrator through account authorization, least-privilege scopes, action selection, agency policy, connection test, default routing and activation. Support reconnect, credential rotation, disable, revoke, disconnect, dependency warnings and audit history. Distinguish provider permission from authority delegated to agents. For each action provide Disabled, Draft only, Execute within rules or Ask when required. Scope rules by lane, audience, time, recipient count, consent, budget and activity. Show a plain-language effective permission summary.

Use MCP for approved tool discovery and invocation. Keep task state and coordination in durable application records. For custom MCP servers, allow administrators to request registration, validate permitted endpoints and auth, discover tools, inspect schemas, select tools, pin versions and review capability changes. Deny new tools by default. Treat remote descriptions and results as untrusted. Support approved REST and webhook adapters where MCP is unavailable. Prevent arbitrary network access, unsafe redirects, unapproved local commands and access to private infrastructure. Use explicitly provisioned network routes for private model servers.

Use agency-scoped encrypted credentials and short-lived access where supported. Enforce authorization on each call outside the model. Verify webhook signatures and replay windows, deduplicate events, handle out-of-order updates, rotate secrets and provide reconciliation for missed notifications. No raw tokens in prompts, browser storage, logs or traces. Test missing scopes, revoked grants, provider outages, partial success, duplicate callbacks and cross-agency access.

## 7. Manager, Steward and operational lanes

Implement these as logical roles sharing a typed task contract. They may run inside one worker process. Use a language model for ambiguity, tool choice, planning and drafting where it adds value. Use explicit code for permissions, eligibility, scheduling constraints, money, capacity, deadlines, state transitions and verified report totals.

Manager owns the desired state and compares it with persisted results. It builds a dependency graph, runs independent tasks concurrently, schedules follow-ups, detects stalls, adapts to cancellations and escalates only unresolved decisions. It must never invent availability, credentials, bookings or results. Reject cyclic plans and enforce per-run time, step, retry and cost limits.

Steward combines a deterministic policy engine with optional advisory review. Every action returns allow, deny or request validation with a reason and rule version. It cannot grant itself privileges. Hard denials cannot be overridden by a model. Recheck policy, tenant state, consent and resource version immediately before side effects. A human decision binds to an exact action, audience, parameters, expiry and version. Changed scope invalidates it. A one-time decision cannot become a permanent policy.

Implement a common lane lifecycle of observe, plan, authorize, execute, validate, reconcile and report. Persist agency ID, event ID, run ID, lane, objective, dependencies, status, attempt, deadline, next wake-up, policy and configuration versions, action key, evidence references and errors. Support waiting for participant, waiting for provider, waiting for human, retry scheduled, paused, completed, failed and cancelled. Validate using independent provider evidence or authoritative domain records.

- Recruitment matches skills, availability, conflicts and opt-in preferences. Explain matches and rotate equally eligible candidates fairly. Respect capacity and volunteer acceptance.
- Communications drafts and sends authorized multilingual invitations, reminders and follow-ups. Enforce consent, opt-outs, quiet hours and frequency limits. Track queued, sent, delivered when known, bounced and replied separately.
- Scheduling finds feasible slots, requests appointments, collects responses, handles conflicts, rescheduling and cancellation, and verifies bookings. A proposed time is not a confirmed appointment.
- Online activities create sessions after scheduling prerequisites, verify join links, restrict access, distribute invitations and handle meeting changes. Keep private links out of public reports.
- Resources tracks requirements, inventory, estimates and budget ceilings. Real purchases need explicit delegated spending authority. Keep payments disabled in the pilot.
- Attendance uses expiring event QR codes, optional one-time proximity checks and an accessible manual fallback. Never require continuous tracking. A scan or GPS reading alone does not certify service hours. Use agreed validation rules and route disputed records for review.
- Feedback and impact collect responses, compute verified totals, generate a grounded narrative and export CSV and printable reports. Preserve corrections and sources.
- Learning proposes versioned improvements from observed failures. Replay against held-out scenarios, compare with the baseline and reject regressions. Never automatically expand authority, modify production code or train across agencies using private data.

## 8. Reliability and privacy

Use tenant-scoped membership checks for queries, APIs, caches, exports, queues, files, model context, tools and audit access. Add PostgreSQL row-level security where practical and test under the actual application role. Enforce database constraints and transactions against duplicate registrations and concurrent last-seat claims. Use a transactional outbox, stable per-action idempotency keys, expiring leases, bounded backoff and a dead-letter review queue. If an external operation times out after submission, reconcile by provider reference before retrying. When delivery is uncertain and cannot be reconciled, stop that action for validation. Never promise exactly-once external delivery.

Store only necessary data. Avoid identity documents, beneficiary health records and precise location history in the pilot. Include consent records, export, correction and deletion workflows. Do not send contact details or coordinates to a model when opaque IDs suffice. Use established authentication, secure sessions, administrator MFA support, rate limiting, input validation, safe CSV exports and a secret manager in hosted deployments. Document unresolved privacy and institutional requirements before real data use.

## 9. Demonstration scenarios

A. A fictional Shivamogga NGO needs 50 volunteers including five leads for a Gajanur cleanup, 7–11 am IST, with a ₹10,000 ceiling. Start with 48 confirmed and an exhausted waitlist. Outreach to a new college is outside current authority. Ask only whether to extend this event's audience. Continue unrelated planning. Demonstrate approval and refusal paths. Confirmations rise only after simulated volunteer responses. Cancel a lead and demonstrate replacement without overbooking.

B. Organize an online career workshop for 100 participants with five volunteer speakers. Request availability, reconcile responses, book a slot, create a meeting, verify the link, send authorized invitations, collect feedback and generate the report. Simulate a calendar timeout after a successful booking, a duplicate webhook and a disconnected mail account. Recover without a duplicate meeting or duplicate invitation. Demonstrate the same goal using a second agency with different providers and permissions.

C. A volunteer requests an online mentoring appointment. Offer permitted time slots, accept one, show confirmation in the volunteer portal, reschedule and cancel. Validate both calendars and notification records. Do not expose another person's full calendar.

## 10. Verification and field evaluation

Automate unit, database, adapter contract, integration and browser tests. Cover both successful and rejected operations. Include denied cross-tenant IDs, revoked role during execution, suspended agency with pending jobs, stale approval, duplicate registration, last-seat race, prompt injection in incoming mail, hallucinated tool arguments, model outage, incompatible effort, budget exhaustion, connector revocation and restart recovery. Verify every Settings control changes backend behavior. Test narrow mobile layouts, Kannada labels and keyboard use.

Maintain at least 30 reproducible agent evaluation cases with expected allowed actions, forbidden actions, evidence and stopping conditions. Track completion, constraint violations, unnecessary human interruptions, duplicate effects, accuracy, latency, tokens and cost. Release requires zero unauthorized actions and zero duplicate effects in the defined tests. Report failures honestly. Separate deterministic CI from optional paid model evaluations.

Prepare interview prompts for one coordinator and several volunteers. Capture existing tools, measurable pain points, baseline minutes spent, consent and preferred language. Target one consenting NGO, 20–50 adults and two activities if feasible. Compare administration time, attendance corrections, completion and satisfaction. Treat a 25 percent time reduction as a hypothesis. Never fabricate field observations, approvals or impact.

## 11. Deployment and ownership

Provide reproducible local, staging and production configurations. CI runs formatting, type checks, migration checks, unit and integration tests, browser smoke tests, dependency checks and image builds. Document versions and licenses. Use one managed web service, worker and managed PostgreSQL for the initial hosted pilot. Set up HTTPS, protected secrets, health checks, structured redacted logs, metrics, traces, alerts, daily backups, restore testing, migration recovery, rollback and cost limits. Track queue age, failing jobs, provider latency, model spend and human exceptions. Test a clean restore and worker restart. Record actual results. Never publish, incur costs, contact real people or connect live accounts without appropriate owner authorization. Keep live and simulation credentials, data and execution paths separate.

## 12. Delivery backlog and definition of done

- M1 delivers the complete local vertical slice in section 2, including simulated provider selection and integration failure recovery.
- M2 implements real model adapters, the connector registry extension example, MCP discovery and authorized sandbox email/calendar/meeting flows. Mark live verification pending if credentials are unavailable.
- M3 completes agency administration, privacy workflows, bilingual review, mobile usability, attendance and impact reporting, plus the full evaluation suite.
- M4 deploys approved staging, validates failure recovery and restore, runs the agreed NGO pilot, incorporates feedback and hands over support.
- M5 evaluates additional providers, custom integrations, recurring shifts, offline synchronization and evidence-based learning after the core workflow is stable.

Maintain README.md, AGENTS.md and a short CLAUDE.md pointing to the same project rules. Include docs/STATUS.md, requirements with acceptance criteria, an architecture overview with Mermaid diagrams, data model, permissions matrix, API contracts, decision records, integration guide, threat model, test report, deployment and recovery runbook, operating cost estimate with assumptions, field survey and demonstration script. Keep documentation proportional to the implemented milestone.

For every increment explain one important engineering decision in student-friendly terms, show the changed files, run the checks, report what passed or failed, and provide a short hands-on exercise. Distinguish implemented, simulated, blocked and planned capabilities. Never label the product production-ready until the operational controls and pilot have been verified.

Begin with M1 now. The first demonstration must show that an agency can configure its own models and connectors, launch a goal, let background work continue, resolve a single exception and view verified results.
