# Hub & Persistence

The `trainhard_hub` application package: use cases, the Postgres schema, FIT blob
storage, configuration, migrations, and the HTTP/CLI/SDK entry points. The import
path is `trainhard_hub`; the product CLI is still `trainhard`.

## Owns

- **`common/config.py`:** `Settings` (frozen pydantic-settings), the TOML/env
  layering, `Settings.load()`, `get_settings` / `reset_settings_cache`,
  `DevelopmentDefaultsError`, `Settings.require_no_development_defaults`,
  `require_secret_key`, `db_url`, `polar_configured`, and the linked-worktree
  database-name default. Nothing else lives here.
- **`domain/`:** `exceptions.py` (the `DomainError` family, which carries its own
  `status_code`) and one package per use case — `identity`, `invitations`,
  `athletes`, `workouts`, `planning`, `ingest`. No HTTP, no CLI, no route models.
  `athletes/teams.py` owns coach-team CRUD, validation, and team assignment.
  `athletes/physiology.py` owns lab-test persistence and conversion, threshold
  and weight resolution, the shared capacity-profile builder, bounded ride
  resampling, domain work, and W′ balance summaries.
- **`domain/workouts/track.py`:** `build_track_data`,
  `DEFAULT_TRACK_MAX_POINTS`, and `parse_activity_in_process`, the shared
  downsampling and non-blocking fallback parser used by ingest and HTTP readers.
- **`infrastructure/database/`:** `models.py` (every table, the single source of
  truth), `session.py` (`get_engine`, `reset_engine`, `session_scope`,
  `init_schema`, `ensure_database`, `check_schema_revision`, `SchemaRevisionError`),
  `migrations/` (`env.py`, `unfinished.py`, `versions/`).
- **`infrastructure/storage.py`:** the `FitFileStorage` protocol,
  `DatabaseFitFileStorage`, `S3FitFileStorage`, the read-by-row / write-by-config
  `ConfiguredFitFileStorage`, and `get_fit_storage`.
- **`infrastructure/{crypto, oidc, auth, trainingpeaks, polar}/`:** secrets at
  rest, the OIDC client, credential resolution, and the two external API clients.
- **`interfaces/http/`:** `app.py` (`create_app`, `serve`, the expected-startup-error
  lifespan middleware), `deps.py` (request dependencies), `errors.py` (`DomainError`
  → HTTP), `schemas.py` (response models
  and shared authorization helpers), `routers/` (12 routers).
- **`interfaces/cli/app.py`:** the Typer app — sub-apps `db` (`init`, `seed`,
  `post-deploy`), `athletes`, `power-curve`, `hr-curve`, `track` (`backfill`),
  `users`, `files` (`migrate-to-db`, `migrate-to-s3`, `gc`), plus `serve` and `sync`.
  Its top-level `TyperGroup` subclass maps a database `DBAPIError` that escapes a command
  to the error contract;
  `files migrate-to-s3` and `files gc` keep their own top-level handlers, and the
  group's database-error mapping does not cover `serve`.
- **`devtools/`:** test-data and demo tooling only. Nothing imports this package
  at import time: `trainhard db seed` loads the seed module inside the command.
  `synthetic.py` turns a `RideProfile` into deterministic 1 Hz gzipped GPX
  activity files (`generate_gpx`), including an intervals profile driven by a
  block layout passed as data, smoothed elevation, and optional athlete-capped
  heart rate, and never opens a database.
  `seed.py` (`seed_demo_dataset`) is the database-writing half. Each active
  workspace with rides gets four dated FTP/MAP/HR-max events and three dated
  body-weight events; the empty demo athlete gets no threshold history. Active
  workspaces get about a year of rides through
  `store_activity_file`, linked and unmatched past planned workouts, nine future
  planned workouts over 28 days, three saved routes, and 90 Polar-shaped recovery
  days through the domain mappers. Ride NP/IF/TSS uses the non-null FTP effective
  on the ride day at creation; later threshold history does not rewrite existing
  rides. User threshold rows, including null values, are never overwritten.
  Catalog and threshold preflight checks run before a reset. The seed is
  deterministic for a given run date and idempotent through reserved demo ids.
  It also creates the reserved Road Squad and Gravel & Ultra coach teams and
  their initial assignments without restoring user-changed teams or assignments
  on ordinary re-runs. **Reset scope:** demo athletes, reserved demo teams, and
  their cascaded rows are deleted; custom teams survive. In the dev
  workspace, only reserved-id plans, routes, recovery days and threshold events,
  plus workouts in the reserved workout range, are deleted. Autoincrement user
  rows and every other workspace survive—the reset never guesses that an
  autoincrement row is demo-owned. A user's own plan linked to a demo ride also
  survives, but becomes unlinked when that ride is deleted. If the user has their
  own event for a metric, the seeded history for that metric is not written, so
  counts differ from a clean seed.
- **`sdk.py`:** the HTTP-only notebook client (`Client`, `Ride`,
  `NoFitFileError`), including the power-curve `per_kg`, `after_kj`, and
  `after_kj_per_kg` options and the `durability` method. `api.py` and `cli.py`
  are compatibility shims.
- **Application release automation:** `.github/workflows/release.yaml` and
  `.github/scripts/release.py` own CalVer tag validation, same-digest GHCR image
  promotion, GitHub releases, and the `trainhard-infra` release-file PR.
  `.github/tests/test_release.py` uses fake commands and local Git fixtures.

## How it works today

1. **Layering by role:** `interfaces` → `domain` → `infrastructure`, with
   `common` below all three. Nothing imports `interfaces` except the entry points.
   `domain` importing `infrastructure` is the house style — use cases read ORM
   models, open sessions, and call storage and the API clients. `infrastructure`
   reaches back into `domain` only for `exceptions` and shared value types.
2. **Configuration layering,** lowest priority first: `hub/config.local.toml`
   (tracked, only when `TRAINHARD__ENV=local` *and* `TRAINHARD_CONFIG_FILE` is
   unset), `hub/config.toml` (git-ignored), then `TRAINHARD__*` environment
   variables nested with `__`. Secrets are `SecretStr`. The API image sets
   `TRAINHARD__ENV=production`, and `.dockerignore` keeps `hub/config.toml` and
   `hub/config.local.toml` out of every image. `pixi.toml` splits the workspace
   into two environments that share one solve group, so both resolve to the same
   versions: `default` (the `dev` feature: `postgresql`, `nodejs`, `honcho`,
   `matplotlib`, Sphinx, `pytest`, `ruff`, `pre-commit`) for every pixi task and
   CI job, and `prod` (runtime dependencies only) for the API image.
   `docker/api/Dockerfile` installs the environment with
   `pixi install --locked -e prod` in a build stage and copies `.pixi/envs/prod`,
   `trainhard/`, `hub/` and `alembic.ini` into a `debian:bookworm-slim` runtime
   stage at the same `/app` paths, because both local packages are editable
   installs; `pixi shell-hook` generates the entrypoint, so the runtime stage
   needs no pixi binary. The container runs as uid 10001 and reads everything from
   `TRAINHARD__*` (`DB`, `STORAGE`, `IDP`, `ENCRYPTION__KEY`, and
   `COOKIE__SECURE`). Outside `local` and `test`,
   `Settings.require_no_development_defaults()` collects every problem before API
   database access or any CLI command, including `trainhard db init`. Deployments
   must set `TRAINHARD__IDP__CLIENT_ID`, `TRAINHARD__IDP__CLIENT_SECRET`,
   `TRAINHARD__IDP__BASE_URL`, `TRAINHARD__API_URL`, `TRAINHARD__UI_URL`, and
   `TRAINHARD__COOKIE__SECURE=true`. The three URLs must have hostnames other than
   `localhost` and `127.0.0.1`. `DevelopmentDefaultsError` names each variable to
   set without printing configured values.
   `docker/api/Dockerfile.dev` is the same pattern on `default` with uvicorn
   `--reload`. The CI `API image` job builds the prod image, runs `pixi run migrate`
   against the `trainhard` database, starts the container in production mode with
   valid non-development placeholder settings, and polls `GET /openapi.json` until
   it returns 200.
3. **Schema:** 25 tables in `models.py`, grouped as identity (`users`,
   `user_api_keys`, `auth_oauth_states`), workspace (`athletes`, `coach_athletes`,
   `coach_teams`, `coach_team_members`, `invitations`, `polar_oauth_states`, `syncs`),
   activity (`workouts`, `workout_files`,
   `rides`, `ride_laps`, `ride_detected_laps`), curves (`ride_power_curve`,
   `ride_power_curve_after_work`, `ride_hr_curve`), planning (`workout_session_templates`, `planned_workouts`,
   `saved_routes`), physiology (`athlete_threshold_events`, `athlete_lab_tests`),
   recovery (`athlete_recovery_days`), and platform (`backfills`). JSON/JSONB
   columns hold upstream payloads (`workouts.raw`, `rides.raw_session`,
   `ride_laps.raw_lap`, `athlete_lab_tests.stages`, recovery `raw` and
   `hypnogram`, `saved_routes.geometry`); anything queried is a real column.
   `athlete_threshold_events` accepts 13 metrics through its
   `threshold_event_metric` check constraint: `ftp`, `map`, `hr_max`, `weight_kg`,
   `lthr`, `lt1_watts`, `lt1_hr`, `lt2_watts`, `lt2_hr`, `vt1_watts`, `vt1_hr`,
   `vt2_watts`, and `vt2_hr`. Each metric has a nullable latest-value column and
   source column on `athletes`, recomputed after upserts and deletes. The
   non-null `power_zone_reference` and `hr_zone_reference` columns default to
   `'esie'` on the server and have `athlete_power_zone_reference` and
   `athlete_hr_zone_reference` checks allowing `coggan`, `esie`, `lactate`, and
   `ventilatory`. `PATCH /api/athletes/{id}` changes either reference without
   `threshold_effective_on` and without creating a threshold event. Threshold
   writes require an effective date and enforce positive watts up to 3000, HRmax
   from 100 to 240 bpm, submaximal HR from 40 to 240 bpm, and `T1 < T2` when both
   sides of an LT or VT pair are supplied; explicit null clears a metric.
   `athlete_lab_tests` stores dated `lactate_step` and `cpet` records through an
   `athlete_lab_test_type` check, an `(athlete_id, test_type, tested_on)` lookup
   index, JSONB stages, and nullable sprint/VO₂max fields; athlete deletion
   cascades to its lab tests.
   `rides.track` is a deferred JSON stored track containing the default
   2,000-point chart representation, so workout-detail queries do not load it.
   Coach-team names have a unique `(coach_user_id, lower(name))` index. A
   membership's composite `(coach_user_id, athlete_id)` primary key permits at
   most one team per coach and athlete; team, athlete, and user deletes cascade.
   Team endpoints scope every read and mutation to the current user, and roster
   assignment also requires workspace access. `GET /api/athletes` returns the
   caller's `team_id` and a `can_sync` flag derived from the same integration
   permission rule as the sync endpoint plus the presence of TrainingPeaks or
   Polar. Browser Sync all reuses the process-owned per-athlete SSE endpoint;
   there is no backend batch-sync manager.
4. **One engine, short SQLAlchemy scopes.** `session_scope()` commits on success,
   rolls back on exception, and always closes. The engine is a lazily built
   singleton with `expire_on_commit=False`. Route handlers take the session from
   `Depends(get_session)` and commit before starting a long sync or stream. Sync
   work opens its own sessions in worker threads and commits each workout independently.
   `syncs` stores API sync status and progress so startup can mark abandoned rows
   `interrupted` without losing the last reported counters.
5. **Workout-file bytes go through one storage seam.** `get_fit_storage()`
   returns `ConfiguredFitFileStorage`: `get`/`exists`/`delete` pick the backend
   from the row's `storage_backend` (`s3` → `S3FitFileStorage`, `db`/`file` →
   `DatabaseFitFileStorage`), while `put` uses `[storage] backend` from config
   (`s3` in local development via `config.local.toml`; the code default stays `db`).
   `DatabaseFitFileStorage` writes `workout_files.content`
   (BYTEA, TOAST-compressed) and still falls back to `file_path` for legacy rows;
   `files migrate-to-db` copies those into the database with that class directly
   ([ADR 0002](../adr/2026-12-21-fit-blobs-in-postgres.md)). `S3FitFileStorage`
   uploads to `activity-files/<sha256>`, then sets `storage_key`, `content=None`
   and `file_path=None`; a missing object raises `FileNotFoundError` when `/track`
   needs the fallback, which keeps returning 410. Default `/track` reads
   `rides.track` without calling storage when the alignment fingerprint is current.
   Cache misses, changed fingerprints, and non-default `max_points` fall back to
   the workout file; request-path parsing runs in a separate process so it does
   not hold the API process's GIL.
   `files migrate-to-s3` reads `db` and `file` rows through `get_fit_storage()`,
   but always writes through `S3FitFileStorage` directly. It processes keyset-
   paginated batches, verifies each object's size and SHA-256 before flipping its
   row, and commits once per batch so an interrupted run can resume. `--dry-run`
   only counts eligible rows; legacy `data/` files remain on disk. It takes no
   row locks, so `sync` should be stopped while it runs: a concurrent re-sync of
   the same row can be overwritten. It exits 1 when any row failed and 2 on a
   fatal error. `files gc` lists `activity-files/` one page at a time, keeps every
   key a row still references or that is younger than `--min-age` whole hours
   (default 24), and owns the whole prefix, including nested keys such as
   `activity-files/tmp/x`. It is a dry run unless `--delete` is passed, and it
   refuses `--delete` when no row references any object unless `--force` is
   passed. Local deletion also requires `--force` when other databases exist on
   the Postgres server, because their S3 references cannot be checked. A failed
   `delete_objects` call stops the run with one `error: …` line
   (exit 2) and prints no counters; re-run or dry-run to see what remains. Do not
   run `files gc --delete` while `sync` or `files migrate-to-s3` is running: gc
   decides from a listing, and a concurrent re-upload of the same key can be
   removed.
6. **Migrations** run from the repo-root `alembic.ini`, with the URL taken from
   `Settings`. In `local` and `test`, API startup applies them; if any pending
   revision's `upgrade()` is still a stub, the whole upgrade aborts before anything
   is applied, the API warns and starts on the old schema, and CLI commands fail
   ([ADR 0007](../adr/2026-12-21-refuse-unfinished-migrations.md)). In every other
   environment the API does not migrate: `check_schema_revision()` uses Alembic's
   `MigrationContext` and `ScriptDirectory` to compare the database and code
   revisions read-only, and raises `SchemaRevisionError` for a mismatch or an empty
   database. Run `trainhard db init` as a separate step before starting or upgrading
   the API. `db post-deploy` uses the same read-only head check in every environment
   and never applies migrations itself.
7. **Entry points:** `create_app()` builds FastAPI from settings (CORS from
   `settings.cors`, one `DomainError` handler, 12 routers); the Typer app maps
   domain exceptions to a one-line `error: …` and exposes `files migrate-to-db`,
   `files migrate-to-s3` (exit 1 on any failed row, 2 on a fatal error), and
   `files gc` (dry run by default, `--delete` opt-in, exit 2 on failure), and
   `track backfill` (skips current tracks unless `--force`);
   `db post-deploy` checks for schema head and runs pending registered backfills;
   `db seed` is a thin wrapper too — env guard, `init_schema()`, `seed_demo_dataset`, summary —
   and refuses to run unless `Settings.env` is `local`, before any database
   access. `pixi run seed` is an opt-in alias that passes arguments such as
   `--reset` through; neither `pixi run up` nor `pixi run dev` invokes it.
   `pixi run dev` completes `ui-install`, `up`, and `migrate` before honcho
   starts the API and UI from `Procfile.dev`; the standalone `api` and `ui` tasks
   remain available. The SDK talks HTTP only and must never import `domain` or
   `infrastructure`.
8. **Application releases:** A `vYYYY.MM.DD[.N]` tag must peel to a full
   lowercase SHA ancestral to `origin/main`. Before mutation, the promoter
   inspects both SHA images and existing CalVer targets. It copies missing
   targets with `docker buildx imagetools create`, verifies raw manifest digest
   equality, reuses matching GitHub releases, and creates missing releases with
   generated notes. The infra PR changes only `release` and derives its
   migration list with an added-files diff with rename detection disabled from
   the previous reachable CalVer tag, or from all migrations at the release
   commit for the first release. The fine-grained infra PAT is present only in
   the final PR step.
9. **Physiology uses one shared capacity builder.** Lab-test list/create/delete
   routes live under `/api/athletes/{id}/lab-tests`; the newest lactate or CPET
   test on or before the model date automatically selects Level 3.
   `GET /api/athletes/{id}/physiology-model` combines windowed power curves,
   optional threshold priors, active lab tests, decomposition, and durability.
   `GET /api/workouts/{id}/w-prime-balance` reuses that builder for the ride day,
   reads FIT bytes through injected `FitFileStorage`, and returns domain work,
   effective CP, W′ balance points, matches, minimum balance, and CHO use.
   Ride resampling is gap-aware and bounded to 48 hours; long pause interiors
   contain 0 W. Missing models or tracks return `available=false` with warnings.
   Invalid historical thresholds are discarded with HTTP 200 warnings rather
   than failing the new endpoints. Legacy `/api/athletes/{id}/ftp` and `/map`
   remain stored-curve fit endpoints: they do not consume lab tests or threshold
   priors, and their existing query validation and 422 response for missing
   ride-day weight with `per_kg=true` are unchanged.

## Invariants & protected boundaries

- **CalVer image tags are same-digest aliases; deployment stays pinned to the
  full SHA.** Never rebuild or force-overwrite a release artifact. Both source
  images must exist before promotion, every versioned raw manifest digest must
  equal its SHA source, and mismatches stop the rerun. The infra PR changes only
  `release`. Application tags do not version the Python library or change
  `trainhard/VERSION.txt` and `trainhard/src/trainhard/VERSION.txt`.
- **Workout-file bytes move through `get_fit_storage()`.** Rows with `db`, `file`
  and `s3` backends coexist: a read always follows the row, a write follows
  `[storage] backend`. Local development writes to S3 (`config.local.toml`); the
  code-level default stays `db`, so an environment whose config omits the key keeps
  writing to Postgres. `S3FitFileStorage` uploads before the caller's commit, so
  a failed commit leaves an orphan object, never a row pointing at nothing;
  `delete()` clears row fields only and never removes an object, because one
  content-addressed object can back several rows. `files gc` is the only deleter:
  it keeps any key a row references and any object inside the grace period. Do not
  run `files gc --delete` while `sync` or `files migrate-to-s3` is running: gc
  decides from a listing, so a concurrent re-upload of the same key can be
  removed. Local `--delete` also requires `--force` when other databases exist
  on the Postgres server, preventing one worktree from collecting another's
  objects; a dry run does not prove ownership. A missing object raises
  `FileNotFoundError`; `/track` returns 410 when its fallback needs that file.
  `exists()` trusts `storage_key` and makes no network call.
  `files migrate-to-db` is the exception: it always writes into Postgres with
  `DatabaseFitFileStorage`.
  Conversely, `files migrate-to-s3` always writes into S3, even when the
  configured backend is `db`; a row is changed only after the uploaded object
  passes its size and SHA-256 checks. Nulling `content` does not shrink the
  Postgres table: reclaiming that space requires a manual
  `VACUUM FULL workout_files`, which takes an exclusive table lock. Dropping
  `content` remains a later decision.
- **The stored track is a rebuildable cache, not a second source of truth.**
  Ingest and `track backfill` build it from the same parsed workout file as the
  ride. Default `/track` returns its points, laps, bounds, and metrics without a
  storage read only when the layout fingerprint is current; replaced files
  re-derive it, and non-default `max_points` keep the parse path. Postgres TOAST
  compresses the repetitive JSON, and the column is deferred so other ride reads
  do not load it.
- **`models.py` is the only schema definition.** Migrations describe how to reach
  it; nothing else declares columns.
- **Claiming never deletes a workspace that holds data.** `accept_invitation`
  locks the claimed workspace row and the claimer's own workspace row
  (`SELECT … FOR UPDATE`), then deletes the own workspace only when `workouts`,
  `planned_workouts`, `saved_routes`, `athlete_threshold_events`,
  `athlete_lab_tests`, `athlete_recovery_days`, and `coach_athletes` have no row for it and it has no
  TrainingPeaks or Polar connection. `invitations`, `syncs`, and
  `polar_oauth_states` rows on that empty workspace are deleted with it through
  `ON DELETE CASCADE`. The delete and the ownership change commit in one
  transaction; any listed row or connection returns 409 with `blockers` counts
  and leaves both workspaces untouched. A concurrent second claim by the same
  user maps the `athletes.owner_user_id` unique violation to 409.
- **Linked worktrees use separate logical development databases.** The main
  checkout keeps `trainhard`; a linked worktree derives a stable PostgreSQL-safe
  `trainhard_<hash>` name from its resolved path. `docker/scripts/up.sh` creates
  the selected database only when missing, while migrations, API, and CLI resolve
  the same `Settings.db.name`. `TRAINHARD__DB__NAME` or `db.name` in
  `hub/config.toml` overrides the default. The Postgres volume, Keycloak, S3,
  Mailpit, and host ports remain shared. `pixi run clean` preserves every volume;
  deleting one worktree's database requires an explicit, targeted `DROP DATABASE`.
- **Coach teams are an organizational boundary, not an access grant.** Every
  team lookup is scoped to `current_user.id`; assignment independently calls
  `require_athlete_access`. Domain validation trims names and enforces non-empty
  80-character names and `#rrggbb` colors, while the functional unique index
  resolves case-insensitive conflicts as 409. Removing a coach link explicitly
  removes that coach's membership so an unlinked athlete leaves no stale row.
- **Use `Depends(get_session)` in handlers.** Opening `session_scope()` inside a
  route is a bug. Never create a second engine; use `get_engine` / `reset_engine`.
- **Migrations are append-only and idempotent-safe.** One logical revision per
  change, created with `pixi run alembic revision` (optionally `--autogenerate`)
  so the id is a random Alembic hash — never invent or continue sequential ids —
  and every revision needs a working `downgrade()`. Two migrations import domain
  functions (`3703f44b9d76` → `workouts.templates`, `e2f8a1c04b39` →
  `planning.saved_route.upsert_from_planned`), so editing those changes what an
  old migration does on a fresh database.
- **Outside `local` and `test`, API startup never migrates.** Development-default
  validation runs before the revision check and any database access; the CLI
  callback runs it before every command. The revision check must stay read-only,
  including on an empty database. The HTTP lifespan middleware sends
  `DevelopmentDefaultsError` and `SchemaRevisionError` reasons through
  `lifespan.startup.failed`; unexpected exceptions keep their original traceback.
- **Log through `logging.getLogger(__name__)`**, never the root logger.
- **Entry points own logging; `init_schema()` must not touch the root logger.**
  It passes `configure_logger=False`, so `env.py` calls `fileConfig` with
  `disable_existing_loggers=False` only for standalone Alembic, which keeps the
  `alembic.ini` configuration. `pixi run api` has no root handler yet, so API
  startup installs a WARNING handler with level and logger names, applies
  `Settings.log_level` to `trainhard_hub`, and sets
  `alembic.runtime.migration` to INFO for startup context and applied-migration
  messages. The CLI pins `httpcore` and `httpx` to WARNING, so `-v` never enables
  transport-level header logging or httpx request lines whose URLs can contain
  query-string secrets. The API's WARNING root likewise keeps transport loggers
  quiet when `trainhard_hub` uses DEBUG. `trainhard serve` without `--reload`
  keeps the CLI's root handler and format: INFO applies normally, `-v` selects
  DEBUG regardless of `Settings.log_level`, and without `-v` the local DEBUG
  setting is not applied.
  With `--reload`, uvicorn spawns a fresh worker without that handler, so the
  API installs its WARNING handler and applies `Settings.log_level`; `-v` has
  no effect in the worker. Uvicorn keeps its own handlers in every API path.
- **CLI errors use one `error: …` line per problem.** Exit 2; never let a
  `RuntimeError` or `httpx` transport error reach the user as a traceback.
  TrainingPeaks and Polar client failures use the same path. A database
  `DBAPIError` that escapes a command is mapped at the group level to
  `error: Postgres: <first line of the driver error>`, plus a best-effort
  ``is `pixi run up` running?`` hint when the connection could not be reached at
  all: a refused or unresolvable connection gets it, a rejected credential or a
  missing database does not, but a localized message or a commit-time disconnect
  can still receive it. It never prints the URL, SQL, parameters or password.
  `files migrate-to-s3` and `files gc` keep
  their own handlers, and `serve` is not covered. Messages collapse whitespace
  and exclude upstream response bodies. `-v` logs the traceback at DEBUG before
  printing the one-line error.
- **Body weight is date-effective threshold data.** The metric is `weight_kg`;
  `weights_on` resolves any number of ride days with one query. Per-kg power
  curve, FTP, and MAP requests filter outliers in watts, divide each retained
  ride by its own day's weight, then aggregate and fit. Percentiles are null,
  missing ride-day weight returns 422. `per_kg` is always echoed; false keeps
  every legacy field and value, with only the additive echo changed. Workout
  detail exposes the same day's `weight_kg`.
- **After-work power curves are stored separately from fresh curves.**
  `ride_power_curve_after_work` holds one row per (ride, duration) with a JSON
  `max_power_by_step` list, unique per (ride, duration), denormalized
  `workout_id`, and `WORK_STEP_KJ` (100 kJ) as a storage contract. The fresh
  `ride_power_curve` rows and queries are unchanged. A missing after-work row
  contributes its fresh peak as a one-item series at effort zero only; positive
  effort levels remain absent until the `power-curve-after-work` backfill finishes.
  Fresh durability therefore stays available during partial backfills without
  inventing later levels. Outliers are judged once from the
  fresh full-history watt fences and dropped from every effort level and both
  work units; percentiles are null on after-work responses. `after_kj` must be a
  non-negative multiple of `WORK_STEP_KJ`, `after_kj_per_kg` uses the ride day's
  body weight, and setting both is a 422. Omitting both, or passing 0, keeps the
  legacy code path and answers exactly as before, plus the additive work fields
  (`max_work`, `history_max_work`, `total_work`) that size the UI effort scale.
  `/api/athletes/{id}/durability` reuses the same aggregation, stepping levels
  by 500 kJ or 5 kJ/kg up to the window's `max_work` and fitting FTP and MAP on
  each level's points. `max_work`, `history_max_work`, and `total_work` are the
  highest effort level with data, floored to `WORK_STEP_KJ`; they are not the
  ride's energy, and any displayed total kJ should come from the ride itself.
- **Lab tests are claim protection and calibration inputs, not thresholds.**
  They never overwrite date-effective threshold events. Workspace claims count
  `athlete_lab_tests` as data blockers, and only the newest applicable lactate
  and CPET records feed the shared capacity builder.
- **The SDK stays HTTP-only.** It must not import `domain` or `infrastructure`.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **Promote existing image manifests instead of rebuilding them:** the CalVer
  tag must identify the exact API image tested on `main` and its UI counterpart,
  so release automation copies and verifies manifests rather than producing new
  ones.
- **A deferred JSON stored track instead of a compressed object next to the
  workout file:** local fixture measurement showed Postgres TOAST compressing the
  repetitive points heavily, while one column avoids another object key, storage
  backend, garbage-collection rule, and backup boundary.
- **Activity files in S3-compatible object storage instead of Postgres BYTEA
  ([ADR 0009](../adr/2026-12-22-activity-files-in-s3.md), superseding
  [ADR 0002](../adr/2026-12-21-fit-blobs-in-postgres.md)):** the bytes dominate the
  database and every backup, and fetching them is not the latency cost — parsing is
  (0.6–3 s versus 11–22 ms). ADR 0002's per-sample contract stands: FIT records are
  never rows.
- **Abort the whole upgrade on a stub revision instead of stamping it
  ([ADR 0007](../adr/2026-12-21-refuse-unfinished-migrations.md)):** Alembic's
  default would record a schema that does not exist.
- **Layered TOML plus `TRAINHARD__*` env instead of one config file:** tracked
  local defaults, git-ignored personal secrets, and per-deployment overrides
  without touching the repo.
- **A `FitFileStorage` protocol instead of calling the ORM directly:** an S3 or
  filesystem backend stays a one-file change through `get_fit_storage()`.
- **Compatibility shims (`api.py`, `cli.py`) instead of breaking import paths:**
  existing scripts keep working while new code moves under `interfaces/`.
