# Backlog (design frozen 2026-12-20)

Priority agreed with Siri Sanicum: finish M1 fully, pilot with one NSS unit, then grow.

## Now: M1 (complete, see STATUS.md)
- One volunteer account across two NGOs; private conflict handling; signup → conflict → later slot.
- Durable background workflow (Manager, Steward, lanes), restart-safe outbox.
- Settings: two simulated model profiles with different reasoning effort; simulated mail, calendar, meet.
- Attendance verification and cross-NGO verified hours (volunteer-only total).
- English and Kannada switch, saved per account. Phone layout.

## Next (before the pilot)
1. **Phone polish**: bottom navigation on small screens, larger touch targets, offline banner tested.
2. **Kannada review**: a native speaker checks `frontend/src/locales/kn.json` and `frontend/src/locales/kn/*.json` (currently machine-drafted).
3. **Passport**: certificates per NGO (each NGO issues and revokes its own), volunteer-owned share links.
4. **Simple Insights charts** for coordinators: fill rate, no-shows, hours by month.
5. **Manager suggestions** (approved 2026-12-20), see design below.

## Next: growth features (un-parked 2026-12-20, ADR-031; one PR each, in this order)
1. Social sharing of impact: share cards from share links via the Web Share API (REQ-PAS-006).
2. NGO discovery and onboarding agent on a fictional registry; a person approves every first message;
   **no real outreach without Siri Sanicum's go-ahead** (REQ-NGO-006).
3. NGO-to-NGO network by mutual consent; no volunteers or rosters shared (REQ-NGO-009).
4. Marketplace map at taluk level, counts under 10 shown as "fewer than 10" (REQ-MKT-007, REQ-INS-003).

## After the pilot (parked)
- Personal assistant auto-apply (behind explicit consent; never auto-accept).
- Real providers and connectors (WhatsApp Business needs approval and per-message cost).
- Guardian flow for volunteers under 18.

## Design: Manager suggestions

The Manager watches every lane of a run. When it sees something worth changing (for example
"Recruitment is 3 short: invite the standby list") it **suggests**, it never changes a lane itself.

- New table `manager_suggestions`: `run_id`, `task_id` (the lane task it targets), `agency_id` or `user_id`
  (same isolation rules as `lane_tasks`), `proposal` (structured: action + inputs), `why`, `evidence`,
  `expected_change`, `status` (open → accepted | edited | dismissed | expired), `decided_by`, `decided_at`,
  `scope_hash` (the lane-task version it was made against).
- The lane's owner (the coordinator, or the volunteer for a personal lane) sees it in the lane and in their
  inbox and can accept, edit, or dismiss.
- An accepted or edited suggestion becomes a normal lane action, so the **Steward** checks it like any other.
  If it is outside the NGO's rules it becomes a Decision for an admin.
- If the lane task changed since the suggestion was made (scope hash differs) the suggestion expires.
- Accept/dismiss rates per suggestion type feed back into the Manager, which stops proposing types people
  keep rejecting.
