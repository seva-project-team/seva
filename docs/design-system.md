# Seva design system

Version 1.0 · 2026-12-20 · Reference: the canvas prototype https://claude.ai/artifact/DZyUpAiryE4aNajV3KdaJM (Main, Phone and User flows boards).

This spec is the source for the React build. Implement the tokens as CSS custom properties (and, if used, a Tailwind theme that reads them). Components must use tokens only: no raw hex values or pixel sizes outside this file.

## 1. Principles

1. **Calm and trustworthy.** Green and neutral surfaces. One strong colour per screen (the primary action). Status colour is never decoration.
2. **Always say where you are.** My space is green, Admin mode is navy, and public or platform screens are neutral. The header band names the workspace on every screen.
3. **Phone first, desktop rich.** Every flow works at 360 px. Desktop adds side navigation, charts and tables. Nothing is desktop-only.
4. **Plain words, two languages.** English and Kannada (Noto Sans Kannada). Layouts allow 30% longer Kannada strings. No text in images.
5. **Accessible by default.** WCAG 2.2 AA, keyboard reachable, 44 px touch targets, visible focus, reduced-motion respected.
6. **No dead controls.** An action that can't run is disabled and says why. Every simulated action gives feedback (toast or state change).

## 2. Colour tokens

### Brand (green)
| Token | Hex | Use |
|---|---|---|
| `--brand-50` | #EEF7F2 | Selected nav item, subtle highlights |
| `--brand-100` | #D9EEE2 | Hover on brand-tinted surfaces |
| `--brand-200` | #B5DCC6 | Borders on brand surfaces |
| `--brand-500` | #2E8B63 | Focus ring, input focus border |
| `--brand-600` | #1F6B4F | **Primary action**, links, active tab |
| `--brand-700` | #175A41 | Primary hover, primary border |
| `--brand-800` | #0F4030 | Text on brand-50 |
| `--brand-900` | #0A2B20 | Hero gradient end |

### Neutral
| Token | Hex | Use |
|---|---|---|
| `--n-0` | #FFFFFF | Cards, inputs |
| `--n-25` | #FAFBFA | Row hover, secondary hover |
| `--n-50` | #F4F6F4 | App canvas |
| `--n-100` | #ECF0ED | Dividers inside cards, disabled fill |
| `--n-200` | #DFE5E1 | Card border |
| `--n-300` | #C8D1CB | Input and secondary button border |
| `--n-600` | #56635C | Muted text (min 5.8:1 on canvas) |
| `--n-700` | #3D4943 | Secondary text, labels |
| `--n-900` | #141C18 | Body text |

### Admin mode (navy)
`--navy-50` #EDF1F8 (selected nav), `--navy-600` #1E2F4D (admin header, active nav bar), `--navy-700` #16233A (text on navy-50).

### Status (always with a text label and a dot, never colour alone)
| Status | Background | Ink | Contrast |
|---|---|---|---|
| ok / success | #E2F3E9 | #17583C | 7.3:1 |
| warn / waiting | #FDF0DC | #7A4A07 | 6.7:1 |
| bad / error | #FCE5E1 | #8A2A1C | 7.2:1 |
| info | #E8EDF6 | #1E2F4D | 11.4:1 |
| off / neutral | #EEF1EF | #3D4943 | 8.3:1 |

### Data visualisation
Series 1 `--data-1` #0E8A5F, series 2 `--data-2` #D9822B (validated for colour-vision deficiency). Charts always carry a legend or direct labels and a hover/focus readout with the number in words. Only verified records feed charts.

## 3. Typography

Font: **Inter** (400, 500, 600, 700) with `font-feature-settings: 'cv11','ss01','tnum'` so numbers line up. Kannada: **Noto Sans Kannada**, same weights, as the second family in the stack.

| Token | Size / line height | Weight | Tracking | Use |
|---|---|---|---|---|
| `display` | 44 / 48 | 700 | -0.03em | Landing hero only |
| `h1` | 28 / 36 | 700 | -0.015em | One per screen |
| `h2` | 20 / 28 | 650 | -0.01em | Card and section titles |
| `h3` | 16 / 24 | 600 | 0 | Sub-sections |
| `body` | 15 / 24 | 400 | 0 | Default text |
| `body-sm` | 14 / 20 | 400 to 500 | 0 | Tables, dense cards, buttons |
| `caption` | 12 / 16 | 500 to 600 | 0 | Meta, chips |
| `eyebrow` | 12 / 16 | 700 | 0.08em, uppercase | Section labels, table headers |
| `stat` | 30 / 34 | 700 | -0.02em | Key numbers |

## 4. Spacing, layout, radius, elevation, motion

- **Spacing scale (4 px base):** 4, 8, 12, 16, 20, 24, 32, 40, 56. Card padding 20 to 22. Gap between cards 14 to 20. Page padding 28 / 32 desktop, 16 phone.
- **Layout:** sticky header 64 px. Side nav 248 px max (sticky). Content max width 1180 px. Grids use `repeat(auto-fit, minmax(…))` so they wrap on narrow screens. Phone: bottom tab bar, 58 px targets.
- **Radius:** `--r-sm` 8 (small controls), `--r-md` 12 (buttons, inputs), `--r-lg` 16 (cards), `--r-xl` 20 to 24 (hero, sheets), `--r-pill` 999 (chips, pills).
- **Elevation:**
  - `--e1` `0 1px 2px rgba(16,28,22,.05), 0 1px 1px rgba(16,28,22,.03)`: cards, secondary buttons
  - `--e2` `0 2px 4px rgba(16,28,22,.04), 0 6px 16px rgba(16,28,22,.07)`: card hover
  - `--e3` `0 12px 32px rgba(16,28,22,.16), 0 2px 6px rgba(16,28,22,.06)`: tour card, popovers, dialogs
- **Motion:** `--t-fast` 120 ms for hover and press, `--t-med` 200 ms for panels and card lift, easing `cubic-bezier(.2,.8,.2,1)`. A pressed button moves 1 px down. Under `prefers-reduced-motion: reduce` all transitions are off.

## 5. Components

| Component | Spec |
|---|---|
| **Button, primary** | brand-600 fill, brand-700 border, white text 600, r-md, 44 px min (36 px `sm`). Hover brand-700. One primary per view area. |
| **Button, secondary** | white, n-300 border, e1, text n-900 500. Hover n-25. |
| **Button, disabled** | n-100 fill, n-600 text, no shadow. Put the reason next to it. |
| **Pill / toggle chip** | r-pill, n-300 border. Selected: brand-600 fill, white text, `aria-pressed`. |
| **Status chip** | r-pill, 12 px 600, dot before the label, status pair from §2. |
| **Card** | white, n-200 border, r-lg, e1, padding 20 to 22. Clickable cards lift to e2 on hover. |
| **Stat tile** | Card with caption label, `stat` number, and a caption delta (ok ink for positive). |
| **Side nav item** | 18 px stroke icon (1.8 px) plus label. Hover n-100. Active: brand-50 fill, brand-800 text, 3 px inset bar in brand-600 (navy in Admin), `aria-current="page"`. |
| **Tabs** | 14 px 600, 2 px underline in brand-600 when active. |
| **Table** | Eyebrow header row, 12 px cell padding, n-100 row dividers, row hover n-25, `th scope` on headers and first column. |
| **Input / select / textarea** | r-md, n-300 border, 44 px. Focus: brand-500 border plus a 3 px ring at 18% opacity. Label 13 px 600 above. |
| **Header** | 64 px, sticky, white (navy in Admin), bottom border n-200 plus a faint shadow. Holds logo, workspace switch, Inbox, language and user. Nothing else. |
| **Workspace band** | 6 px vertical padding under the header, 12.5 px 600 with a dot. Green (My space), navy (Admin), neutral (public/platform). |
| **Toast** | n-900 fill, white text, r-md, role="status", with an OK button. Used for every simulated side effect. |
| **Guided tour card** | Fixed bottom right, 360 px, white, r-lg, e3. Progress bar, "Step n of m", title, text, Back / Next / Exit. |
| **Empty state** | Card with one sentence on why it's empty and the next action (button or link). |
| **Error / denied** | Card with role="alert", plain-language cause, a reference code for errors, and a way back. Denied never reveals whether a record exists. |
| **Loading** | Skeleton blocks in n-100 matching the final layout, with `aria-busy`. |

## 6. Accessibility checklist

- Text contrast at least 4.5:1, large text and UI parts 3:1. All token pairs above are checked.
- Focus ring: 2 px white gap plus a 2 px brand-500 ring on every interactive element.
- Touch targets at least 44 × 44 px (36 px `sm` buttons only in dense desktop rows).
- Status, overlap warnings and chart series never rely on colour alone.
- Kannada: set `lang="kn"`. Machine-drafted strings show the review banner until a native speaker approves them.

## 7. Implementation notes for the build

- Put the tokens in `frontend/src/styles/tokens.css` as `:root` variables, named exactly as here.
- Build the components in §5 once (for example `Button`, `Chip`, `Card`, `StatTile`, `NavItem`, `Tabs`, `DataTable`, `Field`, `Toast`, `EmptyState`) and use them on every screen. Screens don't style raw elements.
- Icons: a single 24 px stroke icon set (1.8 px stroke, round caps), for example Lucide (ISC licence).
- Visual regression: snapshot the main screens in English and Kannada at 360 px and 1440 px in CI (deterministic, no model calls).
