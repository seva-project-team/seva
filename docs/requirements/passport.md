# Hours, passport and certificates

Area code `PAS`. Status of every requirement: Accepted, 2026-12-20.

## REQ-PAS-001: Verified ledger across NGOs

- **Priority:** M1 (totals), first after M1 (full)
- **Source:** V2 §3; ADR-018

A volunteer shall see a verified service ledger grouped by NGO, date, cause and skill, with issuer, attendance reference, verified minutes, correction lineage and status; disputed or revoked credit is excluded and hours deduplicated.

**Acceptance criteria**

- Given 2 verified hours at A and 2 at B, when Priya opens Passport, then she sees 4; A sees 2 and B sees 2.

## REQ-PAS-002: NGO-owned certificates

- **Priority:** First after M1
- **Source:** V2 §3; ADR-018

Each NGO shall issue and revoke only its own certificates, downloadable and printable.

**Acceptance criteria**

- Given NGO A, when it tries to revoke a B certificate, then it is refused.
- Given a verified record, when the volunteer opens it, then a printable certificate shows their name, the issuing NGO, the activity, date, verified hours and a certificate number.
- Given an NGO administrator withdraws one of its certificates with a reason, then its hours leave every total and share link, and the volunteer is told the reason.
- Given a coordinator who is not an administrator, when they try to withdraw a certificate, then it is refused.

## REQ-PAS-003: Volunteer-owned share links

- **Priority:** First after M1
- **Source:** V2 §3; ADR-018

Volunteers shall create expiring, revocable share links with optional QR verification showing minimal fields and no contact details.

**Acceptance criteria**

- Given Priya shares only A's record, when the link is opened, then only A's hours show; after revocation it shows revoked.
- Given a share link, then Seva stores only a hash of its token, and the link shows name, NGO, activity, date, hours and status, never a phone number, email or address.
- Given a link past its expiry, when it is opened, then it shows only that it has expired.
- Given a volunteer asks to delete their account, then their share links stop working at once.

## REQ-PAS-004: Attendance and verification

- **Priority:** M1
- **Source:** V2 §2.5, §7 Attendance

Coordinators shall verify attendance using expiring event QR codes, optional one-time proximity checks and an accessible manual fallback; a scan or GPS reading alone does not certify hours; disputes go to review.

**Acceptance criteria**

- Given a QR scan only, when no coordinator verification exists, then hours are not counted.
- Given a confirmed volunteer scans the code shown for their shift, then they are checked in once; a second scan says they are already checked in.
- Given an expired or unknown code, or a code for a different activity, when it is scanned, then the check-in is refused with the reason.
- Given a volunteer shares their location for the proximity check, then Seva keeps only whether they were near the venue, never the location.

## REQ-PAS-005: Corrections, feedback and issuer offboarding

- **Priority:** M4
- **Source:** V2 §3

The system shall support correction requests, private contextual feedback and moderation without a public reputation score, and show true issuer status after offboarding.

**Acceptance criteria**

- Given a correction is approved, when the ledger is viewed, then the old and new values are both in the lineage.


## REQ-PAS-006: Share impact on social media

- **Priority:** Next (planned 2026-12-20)
- **Source:** Siri Sanicum, 2026-12-20; ADR-018, ADR-031

The system shall let a volunteer turn one of their own share links into a share card (name, organization, activity, date, hours) and post it through the device's share sheet (Web Share API) or by copying the link, showing nothing a share link does not show and loading no social network SDK or tracker.

**Acceptance criteria**

- Given a share link, when the volunteer taps Share, then the share sheet opens with the card text and the link, or the link is copied where the share sheet is missing.
- Given the volunteer switched the link off, when someone opens the shared post's link, then it shows the link as switched off.
- Given any share card, when it is inspected, then it contains no phone number, email or private constraint.
