# Architecture: Living Subsystem Maps

These maps are the primary current-truth reference for this repo. Read
[`../lexicon.md`](../lexicon.md) for exact terms before editing code or docs.

## How documentation is layered

- **Git history (undo log):** commit history for `revert`, `bisect`, and `blame`.
- **Living Subsystem Maps (`docs/architecture/`):** a fixed set of six
  up-to-date maps describing how the repo works today, plus its invariants,
  protected boundaries, and distilled "why we didn't do X" choices.
- **Rare ADRs (`docs/adr/`):** major, cross-cutting decisions and durable
  engineering memory. Do not add micro-ADRs for routine changes; update the
  affected map instead. **When an ADR and a map disagree, the map is current truth.**
- **`docs/README.md`, package READMEs, and `trainhard/doc/`:** navigation, data
  flow, commands, how-to recipes, traps, known limits, and the Sphinx API
  reference. Those are for getting something done; the maps are for understanding
  behavior.

## Subsystems

| Subsystem                                             | Paths                                                                                                                    | Covers                                                                         |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------ |
| [Library & Analytics](./library-and-analytics.md)     | `trainhard/src/trainhard/`                                                                                                | FIT/GPX parsing, 1 Hz series, curves, thresholds, PMC, alignment, public API    |
| [Hub & Persistence](./hub-and-persistence.md)         | `hub/src/trainhard_hub/` — `common/` · `domain/` · `infrastructure/`                                                       | Layering, config, schema, session rules, FIT blob storage, Alembic, CLI, SDK    |
| [Ingest & Integrations](./ingest-and-integrations.md) | `hub/src/trainhard_hub/` — `domain/ingest/` · `infrastructure/trainingpeaks/` · `infrastructure/polar/`                    | TrainingPeaks cookie→bearer flow, sync pipeline, Polar OAuth, test fakes        |
| [Planning & Alignment](./planning-and-alignment.md)   | `hub/src/trainhard_hub/` — `domain/planning/` · `domain/workouts/` · `domain/athletes/`                                     | Ride-type catalog, frozen snapshots, thresholds, plan matching, detected laps   |
| [Auth & Access](./auth-and-access.md)                 | `hub/src/trainhard_hub/` — `domain/identity/` · `domain/invitations/` · `infrastructure/auth/` · `infrastructure/oidc/`     | Keycloak OIDC login, cookies, API keys, invitations, workspace authorization |
| [UI & Shell](./ui-and-shell.md)                       | `ui/src/`                                                                                                                 | Vue 3 SPA, routing and guards, api client, dumb components, theme tokens        |

## Map template

Every map has the same four sections, in this order. Keep the whole map to about
one to two pages — commands, repo layout, how-to recipes, traps, and known limits
belong in [`../README.md`](../README.md), not here.

1. **`## Owns`** — a bullet per package or folder, naming the file and the symbols
   it owns. This is the file→symbol index, not a file tree.
2. **`## How it works today`** — a numbered list of flows, each one dense
   paragraph, with concrete numbers where a reader would otherwise guess.
3. **`## Invariants & protected boundaries`** — the rules a change must not break,
   each with its reason, citing the ADR it came from where one exists.
4. **`## Key decisions & rejected alternatives ("Why we didn't do X")`** — one
   bullet per decision, of the form **what we did instead of what we rejected
   (ADR n): reason**.

## Data flow of one sync

1. `pixi run trainhard sync …` or the UI's sync action, which streams the same
   progress events over SSE.
2. The encrypted `Production_tpAuth` cookie is exchanged for a short-lived Bearer token.
3. The window's workouts, details, and missing files are fetched serially under the
   request throttle and a per-workspace advisory lock.
4. Each workout commits its stub and `workout_files` rows (Postgres `content` or S3),
   plus any parseable rides with laps, curve histograms, a stored track, and aligned
   detected laps. Parsing, storage, and SQL run off the event loop; committed work is
   skipped on resume.
5. Same-day 1:1 plan links happen once at the end using pending workout ids selected
   from the database, including earlier interrupted commits. Flags clear in the same
   transaction, so user-unlinked plans stay unlinked and old ambiguities are not repeated.
6. Polar-linked workspaces ingest sleep, Nightly recharge, and daily activity.
7. The UI reads summary rows for lists and the stored track for default
   `/api/workouts/{id}/track` requests. Cache misses and non-default point counts
   parse the workout file. Per-second samples are never rows.

## Maintenance rules

1. **Update in the same PR.** Any change to a subsystem's entry points, state
   ownership, invariants, security boundaries, or enduring trade-offs must update
   its map in the same PR.
2. **Keep the set fixed.** Prefer updating one of the six maps over adding a
   seventh. Split a map only when a new top-level boundary cannot fit cleanly.
3. **Describe current truth, not history.** Edit maps in place; a reader must never
   have to reconstruct behavior from a chain of amendments.
4. **Point at the owning file.** For versions, ports, and tunable limits, name the
   file that owns the value (`pixi.toml`, `hub/config.local.toml`,
   `trainhard/analytics/`, `orca.yaml`) instead of restating a number that will
   drift. Behavioral constants readers must know inline may be restated, with the
   owning module named.
5. **Use the lexicon.** If you need a new term, add it to [`../lexicon.md`](../lexicon.md).
