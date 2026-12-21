# Architecture: Living Subsystem Maps

These maps are the primary current-truth reference for this repo. Read
[`../lexicon.md`](../lexicon.md) for exact terms before editing code or docs.

## How documentation is layered

- **Git history (undo log):** commit history for `revert`, `bisect`, and `blame`.
- **Living Subsystem Maps (`docs/architecture/`):** a fixed set of six
  up-to-date maps describing how the repo works today, its invariants, protected
  boundaries, and distilled "why we didn't do X" choices.
- **Rare ADRs (`docs/adr/`):** major, cross-cutting decisions and durable
  engineering memory. Do not add micro-ADRs for routine changes; update the
  affected map instead.
- **`README.md` (root and per package) and `trainhard/doc/`:** user-facing setup,
  usage, and the Sphinx API reference. Those are for humans choosing a command;
  the maps are for understanding behavior.

## Subsystems

| Subsystem                                                 | Paths                                                  | Covers                                                                            |
| --------------------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------- |
| [Library & Analytics](./library-and-analytics.md)         | `trainhard/src/trainhard/`                             | FIT/GPX parsing, 1 Hz series, curves, thresholds, PMC, alignment, public API       |
| [Hub & Persistence](./hub-and-persistence.md)             | `hub/src/trainhard_hub/{domain,infrastructure,common}` | Layering, Postgres schema, FIT blob storage, config layering, Alembic, CLI         |
| [Ingest & Integrations](./ingest-and-integrations.md)     | `hub/src/trainhard_hub/domain/ingest/`, `infrastructure/{trainingpeaks,polar}/` | TrainingPeaks cookie→bearer flow, sync pipeline, Polar OAuth, recovery days, test fakes |
| [Planning & Alignment](./planning-and-alignment.md)       | `hub/src/trainhard_hub/domain/{planning,workouts,athletes}/` | Ride-type catalog, snapshots, date-effective thresholds, plan matching, detected laps |
| [Auth & Access](./auth-and-access.md)                     | `hub/src/trainhard_hub/domain/identity/`, `infrastructure/{auth,oidc,crypto}.py`, `interfaces/http/routers/{auth,users,api_keys,invitations}.py` | Ory Hydra/Kratos login, cookies, API keys, invitations, workspace authorization |
| [UI & Shell](./ui-and-shell.md)                           | `ui/src/`                                              | Vue 3 SPA, routing and route guards, api client, dumb components, theme tokens     |

## System picture

```
                    ┌──────────────── ui/ (Vue 3) ────────────────┐
                    │ api.ts → /api/* (Vite proxy in dev)         │
                    └──────────────────────┬──────────────────────┘
                                           │ HTTP + HttpOnly OIDC cookies
┌──────────────┐                ┌──────────▼───────────────────────────────────┐
│ trainhard CLI│──python -m────▶│ hub: interfaces/http + interfaces/cli        │
│  (typer)     │                │   FastAPI routers · Typer app · SSE progress │
└──────────────┘                └──────────┬───────────────────────────────────┘
                                           │
                    ┌──────────────────────▼──────────────────────┐
                    │ domain: identity · athletes · planning ·     │
                    │         workouts · ingest (use cases)        │
                    └──────────────────────┬──────────────────────┘
                                           │
     ┌─────────────────────────────────────▼──────────────────────────────────┐
     │ infrastructure: database (ORM, Alembic, session) · storage (BYTEA) ·    │
     │                 trainingpeaks · polar · oidc · auth · crypto            │
     └───────┬─────────────────────────┬───────────────────────┬──────────────┘
             │                         │                       │
      Postgres :5435            tpapi.trainingpeaks.com   Polar AccessLink
             │
             └──▶ trainhard library (`trainhard.io`, `trainhard.analytics`)
```

The library has no FastAPI, SQLAlchemy, httpx, or `trainhard_hub` dependency.
The hub imports the library; the library never imports the hub.

## Data flow of one sync

1. `pixi run trainhard sync --email … --athlete … --start … --end …`, or the
   UI's sync action, which streams the same events over SSE.
2. The stored `Production_tpAuth` cookie is decrypted (Fernet) and exchanged at
   `GET /users/v3/token` for a short-lived access token.
3. TP's roster and workout list are fetched for the window; details are fetched
   eight at a time, then each batch is written serially on one SQLAlchemy session.
4. For every workout: a `workouts` stub is upserted, and each FIT/GPX file is
   downloaded and stored in `workout_files.content` (BYTEA, TOAST-compressed).
5. The library parses the blob into a `rides` row plus `ride_laps`,
   `ride_power_curve`, `ride_hr_curve`, and `ride_detected_laps`.
6. Same-day 1:1 plan links are made automatically; ambiguous days are reported
   to the user instead of guessed.
7. Linked Polar workspaces then ingest sleep, Nightly Recharge, and daily
   activity into `athlete_recovery_days`.
8. The UI reads `workouts` for summaries and re-parses the stored blob on demand
   for `/api/workouts/{id}/track`; per-second samples are never stored as rows.

## Maintenance rules

1. **Update in the same PR.** Any change that alters a subsystem's entry points,
   state ownership, invariants, security boundaries, or enduring trade-offs must
   update its map in the same PR.
2. **Keep the set fixed.** Prefer updating one of the six maps over adding a
   seventh. Split a map only when a new top-level boundary cannot fit cleanly.
3. **Describe current truth, not history.** Edit maps in place so a reader never
   reconstructs behavior from a chain of amendments. Keep each map concise
   (~1–2 pages).
4. **Use the lexicon.** If you need a new term, add it to `../lexicon.md`.
5. **Point at the owning file.** For versions, ports, and tunable limits, name the
   file that owns the value (`pixi.toml`, `hub/config.local.toml`,
   `trainhard/analytics/`, `orca.yaml`) instead of restating a number that will
   drift. Behavioral constants that readers must know inline (curve bins, alignment
   floors) may be restated, but say where they come from.
