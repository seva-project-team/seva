# ADR-028: Build the UI from design tokens, Radix headless primitives and Lucide icons

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-UIX-001, REQ-UIX-002, REQ-UIX-003, REQ-UIX-004

**In plain words.** Every colour, size and shadow in the app comes from one list of named values (tokens). Menus, tabs and pop-up messages are built on Radix, a well-tested library that handles keyboard and screen-reader behaviour but leaves the look to us. Icons come from Lucide. The result looks consistent and modern, and it works for everyone without us re-inventing tricky accessibility code.

## Context

Siri Sanicum asked for a UI that is "sophisticated and production ready, following industry standards, modern, able to attract users". The mock thread wrote `docs/design-system.md` (tokens, typography, components, accessibility checklist) from the approved canvas prototype. The app used plain CSS with hand-rolled components, which were inconsistent and had gaps: the tabs had no arrow-key support and there was no menu or toast component.

## Decision

1. **Tokens.** `frontend/src/styles/tokens.css` holds every token from the spec, named exactly as there. Stylesheets and components use only `var(--…)`. A unit test compares the tokens with the spec and fails on any raw hex colour outside the token file.
2. **Headless primitives: Radix UI** (MIT) for the interactive parts whose accessibility is hard to get right:
   - Tabs: roving focus, arrow keys, `aria-selected`.
   - Dropdown menu: the workspace switch and account menu, with focus trap and Escape.
   - Toast: a live region, used for every simulated side effect.

   We style them ourselves with the tokens, so Radix brings behaviour, not a look. We add more primitives (Dialog, Popover) only when a screen needs them.
3. **Icons: Lucide** (ISC), 1.8 px stroke, as the spec says.
4. **Fonts: Inter and Noto Sans Kannada**, bundled through `@fontsource` packages. No third-party font CDN, so no visitor data goes to a font host.
5. **Shell:**
   - A 64 px sticky header: white in My space, navy in Admin mode.
   - A workspace band under it that names the mode on every screen.
   - A side navigation (248 px) on desktop and a bottom tab bar with short labels on phones.
   - Demo controls folded behind one button.
6. **Shared components** in `components/ui.tsx`: Badge (dot + label), Card, StatTile, PageHeader, Pill, Tabs, Field, State (skeleton loading, denied that never reveals existence, error with a reference code, empty state with a next step) and EmptyState. Screens use these instead of styling raw elements.
7. **Tests:**
   - Unit tests for the components and tokens (vitest + Testing Library in jsdom).
   - An integration test of the whole app shell against a stubbed API.
   - Functional tests in Chromium (Playwright) against the real API serving the build: 360 px and 1440 px, English and Kannada. They check for no horizontal scrolling, 44 px touch targets, axe WCAG 2.2 AA (no serious or critical issues) and Admin-mode colours. They also save screenshots as a CI artifact.

## Alternatives considered

- **A styled component library (MUI, Chakra, Ant).** It looks finished quickly, but it imposes its own look and a large bundle, and it fights the spec's tokens.
- **Tailwind plus shadcn/ui.** A popular combination, and shadcn itself uses Radix. It would add a build-time CSS tool and a second styling vocabulary next to our tokens. We can adopt it later if the team prefers utility classes; the tokens stay the same.
- **Keep hand-rolled components.** No new dependencies, but we would own the keyboard and ARIA details of menus and tabs ourselves.
- **Pixel-diff visual regression now.** Font rendering differs between machines, so pixel snapshots would be flaky at first. We start with deterministic layout and accessibility assertions plus screenshot artifacts, and can add pixel diffs once the CI image is pinned.

## Consequences

- Good: Consistent, modern look. Keyboard and screen-reader behaviour comes from a well-tested library.
- Good: The design can change in one place (tokens) and can't drift unnoticed (token test).
- Cost: Three new runtime dependencies (Radix packages, Lucide) and bundled fonts, about 150 KB gzip of JavaScript in total.
- Cost: The UI job adds a few minutes to CI (Chromium download).
