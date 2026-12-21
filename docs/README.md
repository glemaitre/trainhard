# trainhard docs

Read [`lexicon.md`](lexicon.md) first: one word per concept. Read
[`architecture/`](architecture/README.md) (Living Subsystem Maps) for the single
current-truth reference of each subsystem, and keep the affected map in sync in
the same PR. [`adr/`](adr/README.md) is reserved for major, cross-cutting
decisions and durable engineering memory.

README files (root, `trainhard/`, `hub/`) and `trainhard/doc/` stay the
human-facing setup and API reference; they are not current-truth architecture docs.

## System picture

```
 ui/ (Vue 3) ──HTTP + OIDC cookies──▶ hub/src/trainhard_hub
                                        ├─ interfaces/http  FastAPI routers, SSE sync stream
                                        ├─ interfaces/cli   typer app (`trainhard`)
                                        ├─ domain           identity, athletes, planning,
                                        │                   workouts, ingest (use cases)
                                        └─ infrastructure   Postgres ORM + Alembic, BYTEA
                                                            FIT storage, TrainingPeaks,
                                                            Polar, Ory OIDC, Fernet
                                        │
        Postgres :5435 ◀────────────────┘──▶ tpapi.trainingpeaks.com · Polar AccessLink
                                        │
                                        └──▶ trainhard/ (library: FIT/GPX + analytics)
```

Detailed specs live in the six Living Subsystem Maps (do not duplicate them):

- [Library & Analytics](architecture/library-and-analytics.md) — FIT/GPX parsing,
  1 Hz series, power/HR curve histograms, FTP/MAP/CP, PMC, alignment.
- [Hub & Persistence](architecture/hub-and-persistence.md) — layering, config
  layering, schema, engine/session rules, FIT blob storage, Alembic, CLI, SDK.
- [Ingest & Integrations](architecture/ingest-and-integrations.md) — TrainingPeaks
  cookie→bearer flow, the sync pipeline, Polar OAuth, recovery days, test fakes.
- [Planning & Alignment](architecture/planning-and-alignment.md) — ride-type
  catalog, frozen snapshots, date-effective thresholds, plan matching, detected laps.
- [Auth & Access](architecture/auth-and-access.md) — Ory Hydra/Kratos, cookies,
  API keys, invitations, workspace authorization, secrets at rest.
- [UI & Shell](architecture/ui-and-shell.md) — routing and guards, the api
  client, dumb components, theme tokens, playground, Vitest.

## Data flow of one sync

1. `pixi run trainhard sync --email you@example.com --athlete "Jane Doe" --start … --end …`,
   or the UI's sync action, which streams the same progress events over SSE.
2. The coach's encrypted `Production_tpAuth` cookie is exchanged at
   `GET /users/v3/token` for a short-lived Bearer token.
3. Workouts in the window are listed, their details fetched in batches of eight,
   and each workout stub is upserted by `workout_id`.
4. Every FIT/GPX file is downloaded into `workout_files.content` (BYTEA) and
   parsed by the library into a `rides` row with laps, power/HR curve
   histograms, and aligned detected laps.
5. Same-day 1:1 plan links happen automatically; ambiguous days are reported
   instead of guessed.
6. Workspaces linked to Polar then ingest sleep, Nightly Recharge, and daily
   activity into `athlete_recovery_days`.
7. The UI reads summary rows for lists and re-parses the stored blob on demand
   for `/api/workouts/{id}/track`. Per-second samples are never stored as rows.

## Repo layout

- `trainhard/` — standalone library, import `trainhard`. Rules: [`../trainhard/AGENTS.md`](../trainhard/AGENTS.md).
- `hub/` — application package, import `trainhard_hub`, CLI `trainhard`. Rules: [`../hub/AGENTS.md`](../hub/AGENTS.md).
- `ui/` — Vue 3 + TypeScript + Vite app. Rules: [`../ui/AGENTS.md`](../ui/AGENTS.md).
- `docker/` — Compose files for app Postgres, Mailpit, and the Ory stack, plus
  the `up.sh` provisioning script and the API/UI container images.
- `data/` — legacy on-disk FIT root, kept only for `files migrate-to-db`.
- `orca.yaml` — Orca workspace setup, dev tabs, and the per-workspace VM recipe.
- `pixi.toml` — every task and dependency; `pixi.lock` is authoritative.

## How to add an endpoint

1. Add the route to the router that owns the resource under
   `hub/src/trainhard_hub/interfaces/http/routers/`, and register a new router in
   `create_app()` ([Hub & Persistence](architecture/hub-and-persistence.md)).
2. Put the logic in a `domain` use case, not in the handler. Raise domain
   exceptions; let the handler map them to HTTP.
3. Take `session`, `settings`, and the current user from the dependencies in
   `interfaces/http/deps.py`; call `require_athlete_access` (directly or through
   `_require_workout_access`) before reading anything workspace-scoped.
4. Add the response models to `interfaces/http/schemas.py`.
5. Write the test first, under the mirrored path in `hub/tests/`, then a thin UI
   client function in `ui/src/lib/api.ts`.
6. Add any new term to [`lexicon.md`](lexicon.md) and update the affected map.

## Tests

```bash
pixi run test-lib   # trainhard/tests — no Docker
pixi run up         # needed for hub tests (Postgres on :5435)
pixi run test       # hub/tests — integration against Postgres
pixi run ui-test    # vitest in ui/
pixi run lint       # pre-commit, same checks as CI
```

Hub tests are **integration tests**: `hub/tests/conftest.py` points
`TRAINHARD_CONFIG_FILE` at a missing file so `hub/config.toml` is never read, sets
`TRAINHARD__ENV=test` so `hub/config.local.toml` is skipped, creates
`trainhard_test` if missing, and applies migrations. The test database persists
across tests and runs: use unique emails and ids, or clean up the fixed fake ids
with an autouse fixture. Reuse the fixtures (`client`, `session`, `test_config`,
`make_user`, `registered_user`, `fake_tp`, `fake_polar`) instead of new ones.
`fake_tp` / `fake_polar` monkeypatch both the router and the ingest module, so
**no test reaches the network**. Tests marked `ory` need the local Ory stack.
Prefer `pytest -k …` while iterating; run the full suite before a PR.

**A skip is not a pass.** The `engine` fixture skips the whole DB-backed suite
when Postgres is unreachable *or* when migrations cannot be applied — including a
pending stub revision. CI does not fail on skips, so check the skip count before
trusting a green run. CI itself runs the three suites in
`.github/workflows/tests.yaml` (pixi locked) plus `.github/workflows/pre-commit.yaml`,
which uses plain Python 3.12 and Node 22 rather than pixi.

## Traps

- Say **ride**, not session. "Session" this repo means four different things
  (see the lexicon); say "SQLAlchemy session" or "web session" explicitly.
- A `workouts` row can have several `rides` (brick days, multi-file uploads);
  never assume one.
- Per-second FIT samples are not rows. `/track` re-parses the stored blob on
  demand, capped at `max_points` (default 2000, max 10 000).
- `/track` and alignment only ever look at the **first** `workout_files` row
  (lowest `id`) of a workout, so extra rides of a brick day are neither shown nor
  aligned. `/track` also persists a missing ride and refreshes alignment: it is a
  GET that writes.
- The athlete's *current* FTP/MAP/HRmax is a cache of the newest threshold event,
  and a planned workout keeps the `ftp_used` it was estimated with. Never
  recompute an old plan against today's thresholds.
- Matching never crosses calendar days, and ambiguity is a question for the
  human, not a guess.
- Never edit `hub/config.local.toml` to hold a real secret — it is tracked and
  ships a development Fernet key. Real values go in `hub/config.toml` (git-ignored).
- Every command is `pixi run <task>`; do not add a `justfile` or a second task
  runner, and do not introduce pip/uv/conda workflows.
- `trainhard_hub.api` is a compatibility shim; new code belongs under `interfaces/`.

## Known limits

- **TrainingPeaks has no public API.** The cookie→bearer flow is
  reverse-engineered from `trainingpeaks-mcp` and can break without warning. The
  cookie also expires after roughly a week; when it does, the user must paste a
  fresh one. There is no refresh path.
- **Polar has no refresh flow either.** An expired access token stops the sync
  and the workspace must reconnect. Activity is only fetched for the last
  364 days, in 28-day windows.
- **Network integrations are only proven against fakes.** No test touches the
  real TP or Polar API, so an upstream payload change is first noticed by a user.
  `pytest.mark.ory` covers the local OIDC stack only.
- **Hub tests skip when Postgres is unavailable** (`pytest.skip` in the `engine`
  fixture). A green local run without `pixi run up` proves nothing about the
  integration paths.
- **The stub-migration guard fails open on the API.** One pending revision whose
  `upgrade()` is still a stub aborts the entire upgrade, so no other pending
  revision is applied either. The API logs a warning and starts on the old schema,
  and the missing column surfaces as a runtime error rather than a startup failure.
  CLI commands that call `init_schema()` fail outright with `EmptyUpgradeError`.
- **`storage_backend` is aspirational.** `s3` is documented in the protocol and
  in the schema, but `get_fit_storage()` only ever returns the database backend.
- **Bump the curve contract carefully.** `DURATIONS_S` and the power/HR bin edges
  are baked into stored `histogram` columns; changing them invalidates existing
  rows and needs a backfill.
- **The hub sends no email.** Invitation links are copied by hand, so an
  invitation expires unnoticed if nobody passes it on. Kratos's own recovery and
  verification codes *do* go through its SMTP courier, which is Mailpit in dev.
- **Alignment work is compute-heavy but cached** by `rides.layout_fingerprint`;
  a prescription or threshold change forces a recompute at sync or on `/track`.
- **The UI has no shared store.** Cross-view state needs a new composable under
  `views/`, and every new API shape must be typed in `lib/api.ts` by hand.
- **Dev ports collide with other workspaces.** The Orca workspace's dev tab runs
  the UI on 5177 because 5173–5176 belong to the `sk` dev stack
  ([`../orca.yaml`](../orca.yaml)). `ui_url` and the CORS origins still default to
  5173, and the post-login redirect only trusts `ui_url` and `api_url`, so set
  `TRAINHARD__UI_URL=http://localhost:5177` (or `hub/config.toml`) or login lands
  on the other workspace's UI.

## Maintenance

- Update the affected map in the same PR as the behavior change, in place
  ([rules](architecture/README.md)).
- Add an ADR only for a major, cross-cutting decision ([rules](adr/README.md));
  otherwise edit the map.
- Keep this file to navigation, data flow, traps, and limits. Details belong in a
  map, and values (versions, ports, dependencies) belong in the file that owns them.
