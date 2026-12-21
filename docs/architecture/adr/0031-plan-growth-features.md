# ADR-031: Plan the growth features now: social sharing, NGO discovery, NGO network and the marketplace map

- Status: Accepted
- Date: 2026-12-21
- Supersedes: ADR-025 (timing only; its human-approved first contact rule stays)
- Requirements: REQ-PAS-006, REQ-NGO-006, REQ-NGO-009, REQ-MKT-007, REQ-INS-003

**In plain words.** Four features that were parked until after a pilot are now planned for the next pull requests: sharing your impact on social media, an agent that finds NGOs and drafts invitations, NGOs connecting with each other, and a map of opportunities. They are built one at a time, with simulated or fictional data, and each keeps the privacy rules it already had.

## Context

On 20 December 2026 the project lead parked the marketplace map, the NGO-to-NGO network, social sharing and the NGO discovery agent until after a pilot (ADR-025, REQ-INS-003). The same day, once M1 was complete and the passport, Insights, Manager suggestions and the learning loop were built, the project lead un-parked them. They are the features that help Seva grow beyond the first two NGOs, and the evidence they need (verified records, share links, outcomes) now exists.

## Decision

Build them in this order, one pull request each, each with tests, both languages and README updates:

1. **Social sharing** (REQ-PAS-006). A volunteer turns a share link into a share card (name, NGO, hours, activity, date) and posts it with the phone's own share sheet (the Web Share API), falling back to copy-link. The card shows only what the share link shows, and switching the link off makes the card's link stop working. No social network SDKs or trackers are loaded. The same share sheet also shares a public activity (a link anyone can open, with link-preview tags and public fields only) and an NGO's monthly impact card, where fewer than 10 volunteers shows as "fewer than 10" (REQ-INS-004).
2. **NGO discovery agent** (REQ-NGO-006, ADR-025's rules). Demo data is a fictional registry; the agent records public cause and contact, drafts a personal invitation, and a platform admin approves every first message. A do-not-contact list is checked before every draft. No real registry is scraped and no real NGO is contacted without the project lead's go-ahead.
3. **NGO network** (REQ-NGO-009). Two verified NGOs can connect by mutual consent to see each other's public profile and published opportunities and to co-host an activity. A connection never shares volunteers, rosters or private records; each NGO's data stays behind its own row-level security, and either side can disconnect.
4. **Marketplace map** (REQ-MKT-007, REQ-INS-003). Published opportunities show on a map at the venue's area (taluk), never a home address. Any count of volunteers is aggregated by taluk, and fewer than 10 shows as "fewer than 10". Map tiles come from a provider that does not track visitors, or the map degrades to a list.

## Alternatives considered

- **Keep them parked until a pilot.** Safer for scope, but the project lead wants a complete story for NGOs, volunteers and evaluators now, and the building blocks are already in place.
- **Build all four in one pull request.** Faster on paper, but large PRs conflict with parallel work and are hard to review.
- **Use social network SDKs for sharing.** Richer previews, but they load trackers on Seva's pages and send visitor data to third parties.

## Consequences

- Good: Seva shows the whole growth path: volunteers share, NGOs find Seva and each other, newcomers see opportunities near them.
- Good: Every feature reuses an existing privacy rule (share link fields, human-approved first contact, RLS, area aggregation).
- Cost: More scope before a pilot; NGO and NSS workflows are still assumed from desk research.
- Cost: Registry data reuse terms and map tile terms must be checked before any real data is used.
