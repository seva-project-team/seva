# ADR-023: Sign in with phone OTP; demo identities only outside production

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-IDN-004, REQ-IDN-005

**In plain words.** People sign in with their phone number and a one-time code, with email optional. The quick demo login that lets evaluators switch roles can never be switched on in production.

## Context

Most users are on phones and some lack regular email. V2 asks for established authentication, secure sessions and administrator MFA, and forbids demo identities in production.

## Decision

Phone number plus OTP sign-in, optional email, signed HTTP-only session cookies with expiry, rate limiting, and MFA for admins. A local-only role switcher and demo seed are enabled only when SEVA_ENV is demo, development or test. SMS OTP is simulated in M1 and M2.

## Alternatives considered

- **Email and password.** Many volunteers check email rarely; passwords get reused.
- **Social login only.** Excludes people without those accounts and adds third-party dependencies.

## Consequences

- Good: Familiar for Indian phone users.
- Cost: Real SMS costs money and needs a provider in M3.
