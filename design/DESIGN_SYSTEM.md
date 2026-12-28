---
name: "VeriCorp Vendor Portal"
description: "Minimal, high-trust enterprise B2B design system for vendor onboarding, document verification, and compliance tracking."
---

## Overview

VeriCorp Vendor Portal is a vendor-facing enterprise procurement and compliance application inspired by the clarity of Stripe, Linear, and modern institutional banking platforms. The interface communicates precision, institutional trust, and operational calm. It operates exclusively in a crisp **Light Theme** with pure white elevated cards resting on subtle cool-grey surfaces, anchored by deep navy blue for primary actions and restrained semantic hues strictly for verification status. Excessive gradients, decorative illustrations, and visual clutter are explicitly avoided.

## Colors

The palette pairs a deep institutional navy primary (`#001631` / `#0F2B4C`) with cool slate neutrals and pure white card surfaces (`#FFFFFF`). Status colors (green for Approved, amber for Pending/Action Required, red for Rejected/Error, and slate-blue for Processing) are used with restraint exclusively for status badges, inline alerts, and validation feedback—never decoratively.

```yaml
colors:
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#ECFDF3"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  info: "#1D4ED8"
  on-info: "#FFFFFF"
  info-container: "#EFF6FF"
  on-info-container: "#1E3A8A"
  light:
    primary: "#001631"
    on-primary: "#FFFFFF"
    primary-container: "#0F2B4C"
    on-primary-container: "#FFFFFF"
    secondary: "#565F6E"
    on-secondary: "#FFFFFF"
    secondary-container: "#D7E0F2"
    on-secondary-container: "#131C29"
    tertiary: "#251100"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#422300"
    on-tertiary-container: "#F2BC8A"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FAF9FC"
    on-background: "#1A1C1E"
    surface: "#FAF9FC"
    surface-dim: "#DBD9DD"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F4F3F6"
    surface-container: "#EFEDF1"
    surface-container-high: "#E9E7EB"
    surface-container-highest: "#E3E2E5"
    on-surface: "#1A1C1E"
    surface-variant: "#E0E2EB"
    on-surface-variant: "#43474E"
    outline: "#74777F"
    outline-variant: "#C4C6CF"
    inverse-surface: "#2F3033"
    inverse-on-surface: "#F2F0F3"
    inverse-primary: "#AFC8F1"
    shadow: "#000000"
    scrim: "#000000"
  dark:
    primary: "#AFC8F1"
    on-primary: "#163152"
    primary-container: "#0F2B4C"
    on-primary-container: "#D4E3FF"
    secondary: "#BEC7D9"
    on-secondary: "#28313F"
    secondary-container: "#3E4756"
    on-secondary-container: "#DAE3F5"
    tertiary: "#F2BC8A"
    on-tertiary: "#492903"
    tertiary-container: "#422300"
    on-tertiary-container: "#FFDCBF"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#121316"
    on-background: "#E3E2E5"
    surface: "#121316"
    surface-dim: "#121316"
    surface-bright: "#38393C"
    surface-container-lowest: "#0D0E11"
    surface-container-low: "#1A1C1E"
    surface-container: "#1F2022"
    surface-container-high: "#292A2D"
    surface-container-highest: "#343537"
    on-surface: "#E3E2E5"
    surface-variant: "#43474E"
    on-surface-variant: "#C4C6CF"
    outline: "#8E9199"
    outline-variant: "#43474E"
    inverse-surface: "#E3E2E5"
    inverse-on-surface: "#2F3033"
    inverse-primary: "#475F83"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

A three-role technical pairing provides clear hierarchy across dense forms, status timelines, and financial tables. **Red Hat Text** anchors page titles and section headings with geometric authority. **Instrument Sans** handles all body copy, form labels, and table cells with crisp neo-grotesque legibility. **Source Code Pro** is reserved for submission IDs, PAN/GST identifiers, masked bank account numbers (`•••• •••• 4821`), and ISO timestamps, always paired with `tabular-nums`.

```yaml
typography:
  display-md:
    fontFamily: "Red Hat Text"
    fontSize: 36px
    fontWeight: 600
    lineHeight: 44px
    letterSpacing: -0.5px
  display-md-mobile:
    fontFamily: "Red Hat Text"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.3px
  headline-lg:
    fontFamily: "Red Hat Text"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Red Hat Text"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.15px
  title-md:
    fontFamily: "Red Hat Text"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Authenticated screens use a persistent **240px left sidebar navigation** (`hidden lg:flex`, collapsible via mobile drawer on smaller viewports) paired with a **64px top header bar** and a fluid main content area constrained to `max-w-6xl` with generous `24px`–`32px` page padding. A strict `4px` / `8px` spacing scale governs all internal card padding (`24px`), grid gaps (`16px`–`24px`), and vertical section rhythm (`32px`).

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy relies on **tonal surface contrast** and **crisp 1px hairline borders** (`border-light-outline-variant`) rather than heavy drop shadows. Primary cards sit on `surface-container-lowest` (`#FFFFFF`) over the `surface-container-low` (`#F4F3F6`) or `surface` (`#FAF9FC`) canvas, using `shadow-sm` only for interactive cards, dropdowns, and the login container. Glassmorphism and backdrop blurs are not used.

## Shapes

Corners are crisp and restrained to match financial and procurement software: `6px` (`DEFAULT`) for buttons and form inputs, `10px` (`md`) for cards, upload dropzones, and tables, and `9999px` (`full`) strictly for compact status pills and user avatars.

```yaml
rounded:
  sm: 4px
  DEFAULT: 6px
  md: 10px
  lg: 14px
  full: 9999px
```

## Motion & Micro-interaction

Interactions are immediate and mechanical. Button hovers, drag-and-drop border highlights, and tab switches settle within `120ms` using `ease-out`. Panel transitions and mobile drawer reveals use `200ms`. No decorative or looping animations are permitted.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Direct, factual, and reassuring—like a treasury or compliance officer. Avoid marketing buzzwords, exclamation marks, or vague apologies.
- **Capitalisation:** Sentence case for all headings, navigation items, button labels, and table headers (`Document submission`, `Submit for verification`).
- **Terminology:** Consistently use `Submission`, `Verification`, `Document`, `Extraction`, and `Resubmission`.
- **Action Labels:** Specific verb-noun phrases (`Submit documents for verification`, `Resubmit corrected details`, `Replace file`, `View submission`).
- **Sensitive Data & Formatting:** Bank account numbers are always masked to show only the last four digits (`•••• •••• 4821`). Dates use `DD MMM YYYY, HH:mm` or `DD MMM YYYY` in `tabular-nums`.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`

## Reference screens

- `screens/login.png`
- `screens/document-submission.png`
- `screens/submission-status.png`
- `screens/correction-resubmission.png`
- `screens/submission-history.png`
