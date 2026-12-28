---
name: trainhard
description: Density-first training analysis workspace for coaches and athletes.
colors:
  brand-orange: "#b34800"
  brand-orange-deep: "#933a00"
  brand-orange-dark: "#ff9242"
  brand-orange-data: "#ff6600"
  brand-orange-wash: "#ffe6d5"
  canvas: "#ffffff"
  canvas-subtle: "#f8fafc"
  surface-sunken: "#f1f5f9"
  ink: "#111827"
  ink-secondary: "#374151"
  ink-muted: "#6b7280"
  hairline: "#e5e7eb"
  hairline-strong: "#d1d5db"
  positive: "#059669"
  negative: "#dc2626"
  warning: "#c2410c"
typography:
  body:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  workspace:
    fontFamily: "Plus Jakarta Sans, Inter, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.45
  page-title:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  card-title:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.25
  label:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.15
    letterSpacing: "0.04em"
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "0.75rem"
    lineHeight: 1.35
rounded:
  sm: "6px"
  md: "10px"
  lg: "14px"
spacing:
  page-mobile: "12px"
  page-tablet: "20px"
  page-desktop: "24px"
  page-wide: "32px"
  control-y: "8px"
  control-x: "9px"
components:
  button-primary:
    backgroundColor: "{colors.brand-orange}"
    textColor: "{colors.canvas}"
    rounded: "{rounded.md}"
  button-primary-hover:
    backgroundColor: "{colors.brand-orange-deep}"
    textColor: "{colors.canvas}"
  card:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "16px"
  input:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "8px 9px"
---

# Design System: trainhard

## Overview

**Creative North Star: "The Coaching Notebook"**

A working instrument on a desk: white paper, a single orange highlighter, thin
grey rules, and dense tabulated numbers. Every surface is in service of reading
training data quickly — nothing decorative sits between the coach and the
chart, the lap table, or the calendar.

The system is token-driven. `ui/src/styles/_theme.css` owns a two-layer
palette: raw primitives (`--palette-*`, `--numbers-N`) and semantic aliases
(`--background-*`, `--content-*`, `--data-*`) that every component consumes.
Light is the default; `[data-theme='dark']` remaps the semantic layer to the
slate ramp, so components never hard-code a colour.

Layouts must serve both a wide desktop review session and a phone used right
after a ride. Density is the goal, but never at the cost of a phone layout.

**Key Characteristics:**
- Semantic tokens only; no raw hex in components.
- A `--numbers-N` spacing primitives scale (pixel-equivalent at 16px root).
- One brand accent (orange #ff6600) for action and selection; data series use
  their own muted palette.
- Flat by default; shadows reserved for overlays, popovers, and modals.
- Smart views in `views/`, dumb components in `components/` — the design system
  is expressed in the dumb layer.

## Colors

A neutral grey canvas with one saturated orange accent and emerald/red for
training-load polarity.

### Primary
- **Brand Orange — Light** (`#b34800`, hover `#933a00`): unified accent for fills, borders, focus rings, and text in light mode (5.5:1 on white, 4.6:1 on brand-50, 5.5:1 with white `--content-on-brand` text).
- **Brand Orange — Dark** (`#ff9242`, hover `#ffa35c`): unified accent for fills, borders, focus rings, and text in dark mode (≥4.6:1 on slate-700..900, 8.0:1 with `#111827` `--content-on-brand` ink).
- **Data Orange** (`#ff6600`): vivid chart stroke/bar accent (`--data-brand`), kept independent of UI chrome contrast.
- **Orange Wash** (`#ffe6d5` light / 15% brand alpha dark): subtle brand background for selected rows, active tabs, and info blocks.

### Neutral
- **Canvas** (#ffffff): cards, inputs, drawer surfaces.
- **Subtle Canvas** (#f8fafc): app background and page gutters.
- **Sunken Surface** (#f1f5f9): table headers, inactive tabs, grouped blocks.
- **Ink** (#111827) / **Ink Secondary** (#374151) / **Ink Muted** (#6b7280): body, supporting text, and de-emphasised metadata.
- **Hairline** (#e5e7eb) / **Hairline Strong** (#d1d5db): card borders and control outlines.

### Status
- **Positive** (#059669), **Negative** (#dc2626), **Warning** (#c2410c): delta values and status text only; their subtle fills come from the `--data-*-fill-soft` tokens.

### Named Rules
**The Token Only Rule.** Component styles reference semantic tokens (`--content-*`, `--background-*`, `--data-*`); a raw `#hex`, `px`, or `rem` value in a component is a bug.

**The One Accent Rule.** Orange marks action and selection. Anything else that wants to be loud is a data series or a status colour, never a second accent.

**The One Accent Per Theme Rule.** Within each theme, `--color-brand`, `--background-brand`, `--content-brand`, and `--border-brand` share one AA-safe orange (`#b34800` in light with white text; `#ff9242` in dark with `#111827` ink) so wordmark, links, and active controls match. `--content-on-brand` flips automatically with the theme.

**The 11px Floor Rule.** Functional text (data cells, captions, chart ticks) never renders below 11px.

## Typography

**Display / Body / Label-Mono Fonts:** Inter for the app shell, Plus Jakarta Sans inside the workspace, JetBrains Mono for numeric annotations. Sizes are semantic (`--text-size-*`) and mostly resolve to 12px–16px — this UI is read at arm's length in tables, not in hero copy.

### Hierarchy
- **Page title** (600, 28px, 1.2, -0.02em): route-level headings only.
- **Card title** (600, 16px, 1.25): panel and card headers.
- **Body / control** (400, 14px, 1.5): table cells, form fields, prose.
- **Label / overline** (500, 11–12px, 1.15, 0.04em tracking): table headers, section eyebrows, chart legends.
- **Mono** (400, 12px, 1.35): timestamps, power values, code, and inline figures.

### Named Rules
**The No Hero Type Rule.** No display type above `--text-size-page-title` (28px); a training workspace has no marketing headlines.

**The Measure Rule.** Long-form copy caps at `60ch` so a wide card never produces 90-character lines.

## Layout

A fluid single content column with `--page-padding` stepping at 800px/1024px/1280px (12px → 20px → 24px → 32px), capped around 1200px inside `.container`. The shell is `TopNav` (60px) plus, on `meta.workspace` routes, a non-scrolling full-height workspace with a resizable side panel (272px default, 300–360px range, 48px rail when collapsed).

Workspace content combines a fixed side panel with a scrolling detail column; charts and tables fill the remaining width. At 800px and below the workspace collapses to a single column and the side panel becomes a drawer. Spacing follows `--numbers-N`; keep to the even-number subset (4/8/12/16/20/24/32) and let the odd primitives stay inside component internals.

### Named Rules
**The Numbers Rule.** Every gap, padding, and absolute size uses a `--numbers-N` token; arithmetic like `calc(var(--numbers-16) * 0.5)` is not allowed where a token exists.

## Elevation & Depth

Flat surfaces separated by hairline borders. Shadows mean "this floats above the page" and nothing else.

**Shadow Vocabulary**
- `--shadow-card` (0 1px 3px rgba(0,0,0,0.08)): cards lifted off the canvas.
- `--shadow-small` / `--shadow-medium`: sticky bars, dropdowns when they need separation.
- `--shadow-popover` (0 4px 14px): menus, tooltips, dropdown panels.
- `--shadow-modal` (0 24px 60px): dialogs and drawers over the `--background-overlay` scrim.

### Named Rules
**The Flat Until Floating Rule.** A resting in-flow element gets a border, not a shadow. A shadow requires an overlay, popover, modal, or drag state.

## Shapes

Gently rounded rectangles: 6px (`--radius-sm`) for inputs and small chips, 10px (`--radius-md`) for buttons and badges, 14px (`--radius-lg`) for cards and panels. 1px borders everywhere; the 2px `--stroke-width-lg` is reserved for selection and focus outlines. No pills, no large circular avatars, no clipped corners.

## Components

**Buttons** — Solid brand orange with white text for the primary action; bordered transparent for secondary; text-only for tertiary. Padding uses `--input-padding-y` / `--input-padding-x` so a button lines up with the field beside it. Hover shifts to deep orange, focus shows the `--focus-ring` (2px brand at 18% alpha), disabled drops to 50% opacity.

**Inputs** — White surface, 1px hairline border, 6px radius, left-aligned 14px text. All text, numeric, date, and duration fields share the `--input-padding-*` tokens so a row of them stays level. Focus swaps the border to brand and adds the focus ring; error uses the negative border.

**Cards** — White (dark: slate-800) with a 1px hairline, 14px radius, `--shadow-card`. `ExpandableCard` is the signature container: a header row that collapses to a summary strip, used for every workspace panel.

**Tables and lap lists** — Sunken header row, 12px overline labels, hairline row separators, no vertical rules, numeric columns right-aligned and mono.

**Charts** — Wrapped chart.js components; all series colours come from `--data-*` tokens, grid lines from `--data-grid`, and legends use the 12px label type.

**Navigation** — `TopNav` with a 24px brand wordmark, 14px items, and the brand colour marking the active route; the workspace side panel uses a 48px rail collapsed and a 272px panel expanded.

**Dialogs and drawers** — White surface, 14px radius, `--shadow-modal`, over the slate-55% scrim; `ConfirmDialog` for destructive actions and `DrawerToolbar` for editing flows.

## Do's and Don'ts

### Do:
- **Do** reference semantic tokens from `src/styles/_theme.css` in every component style.
- **Do** size spacing with `--numbers-N` primitives and reuse `--page-padding`, `--input-padding-*`.
- **Do** keep density readable at both 375px and 1440px; verify both when changing a layout.
- **Do** use the `docs/lexicon.md` vocabulary in every label and empty state.
- **Do** reuse or extend a component from `src/components/` before creating a new control.

### Don't:
- **Don't** hard-code a hex colour, pixel radius, or pixel gap in a component.
- **Don't** add a second accent colour; orange stays the only action colour.
- **Don't** put shadows on in-flow resting elements.
- **Don't** pair a bordered pane with a bordered card; the inner surface is flat.
- **Don't** introduce a new chart or map library; use the existing wrappers.
- **Don't** add type above the 28px page-title size, or gradients except the existing `--background-brand-gradient` brand surface.
