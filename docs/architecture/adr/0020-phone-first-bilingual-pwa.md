# ADR-020: Build a phone-first PWA in English and Kannada

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-UIX-001, REQ-UIX-002, REQ-UIX-003

**In plain words.** Seva is designed for a phone at the venue first, installs from the browser without an app store, and every screen works in English and Kannada.

## Context

Coordinators and volunteers use phones, often with weak signal. The project lead approved English and Kannada everywhere, with Kannada flagged for native review.

## Decision

An installable PWA with offline check-in that syncs later, a bottom tab bar on phones, 44 px touch targets, the green and neutral palette and Inter. All strings come from English and Kannada translation files; unreviewed Kannada strings are flagged. Asia/Kolkata display, keyboard and screen reader support, and loading, empty, error, denied, disconnected and offline states on every screen.

## Alternatives considered

- **Native Android and iOS apps.** Two more codebases and app-store reviews.
- **English only, translate later.** Retrofitting translations is costly and excludes users now.

## Consequences

- Good: One codebase reaches every phone.
- Good: Inclusive from day one.
- Cost: PWA features differ between Android and iOS browsers.
- Cost: Every new string needs a translation.
