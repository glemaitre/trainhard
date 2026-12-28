# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: a coach with several linked athletes (coach links in `coach_athletes`),
working from a desk at high information density — reviewing a roster, an
athlete's calendar and PMC, power curves, lap analysis, and planned workouts.

Secondary: a self-coached athlete, who sees the same workspace restricted to the
workspace they own (`resolveViewMode` redirects roster and athlete routes to
`/athletes/:owned_athlete_id`).

Both must be served on desktop and mobile: the coach's review workflow on a
large screen, the athlete's own analysis and planning on a phone after a session.

## Product Purpose

A local coach hub for TrainingPeaks data. It pulls an athlete's workouts and
recorded FIT/GPX files into Postgres, computes ride statistics and training
analytics locally (`trainhard`), and presents them in a Vue 3 app for planning
and review. Success means a coach can open one athlete and read training load,
FTP/zones, and the planned week without leaving the workspace.

## Positioning

Offline-first, self-hosted analysis: the analytics library and the data both
live on your own machine, driven by the same Python package the CLI uses. Not a
cloud dashboard that owns your athlete's history.

## Operating Context

Setup runs through `pixi run dev` (API on :8000, UI on :5173, dev UI on :5177).
Data arrives from a TrainingPeaks connector; the athlete row is the workspace and
owns workouts, planned workouts, saved routes, threshold events, and recovery
days. Terminology is fixed by `docs/lexicon.md` (ride, planned workout,
workspace, coach link) and must be used in UI copy.

## Capabilities and Constraints

Routes: landing, register, invite acceptance, coach profile (role picker),
athlete roster, athlete workspace, workout detail, planned workout detail,
recovery day. Auth is OIDC cookie-based against the hub.

Constraints from `ui/AGENTS.md`: smart views in `src/views/`, dumb components in
`src/components/`; reuse existing components; scoped CSS; `_theme.css` design
tokens with `--numbers-N` spacing primitives; no Pinia unless a second view
shares the state.

Charts and maps go through the existing chart.js and leaflet wrappers.

## Brand Commitments

Product name in the repo is `trainhard`; the CLI is `trainhard`. Data-dense
operational UI, not a marketing site. Light theme default, dark theme via
`[data-theme='dark']`.

## Evidence on Hand

Real fixtures and sample data under `data/` and `trainhard/tests`; component
specs colocated as `*.spec.ts` in `ui/src/components/`. No marketing copy,
testimonials, or screenshots are committed.

## Product Principles

1. Data density beats decoration: charts, tables, and calendars must stay
   readable before anything is made prettier.
2. Density must survive a phone: layouts are designed for desktop and mobile
   together, not shrunk from the desktop.
3. Keep the domain vocabulary exact — `docs/lexicon.md` wins over generic labels.
4. Existing tokens and dumb components are the default material for any change.
