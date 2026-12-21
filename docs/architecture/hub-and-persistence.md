# Hub & Persistence

The `trainhard_hub` application package: layering, configuration, the Postgres
schema, FIT blob storage, migrations, the CLI, and the HTTP SDK.

## Layout

```
hub/src/trainhard_hub/
  common/            # config.py only: Settings — no use cases
  domain/            # identity, invitations, athletes, workouts, planning, ingest
  infrastructure/    # database (ORM, Alembic, session), trainingpeaks, polar,
                     # storage, oidc, auth, crypto
  interfaces/
    http/            # FastAPI factory, routers, schemas, deps, exception handlers
    cli/             # Typer app
  sdk.py             # script/notebook HTTP client
  api.py             # compatibility shim for interfaces.http.app
```

The import path is `trainhard_hub`; the product CLI is still `trainhard`.

Layers are by role: **`interfaces` → `domain` → `infrastructure`**, with `common`
below all three.

- Nothing imports `interfaces` except the entry points that are supposed to
  (`main.ts`-style shims `api.py` and `cli.py`, and `__main__.py`). `api.py` and
  `cli.py` are compatibility shims; new code belongs in `interfaces/`.
- `domain` importing `infrastructure` is the house style, not a violation: use
  cases read ORM models, open `session_scope()`, and call the storage and
  integration clients. `infrastructure` reaches back into `domain` only for
  `exceptions` and shared value types — keep it that way.
- `common` holds `Settings` and logging only. It must not grow use cases.
- Do not move business rules into `interfaces` handlers or CLI commands; they
  parse input, call a domain function, and map the result.

## Configuration

`Settings.load()` (frozen pydantic-settings model) layers, lowest priority first:

1. `hub/config.local.toml` — tracked local defaults, loaded only when
   `TRAINHARD__ENV` is `local` **and** `TRAINHARD_CONFIG_FILE` is unset. Setting
   that variable disables this file too, which is how tests keep local defaults out.
2. `hub/config.toml` — git-ignored personal overrides and secrets. Point
   elsewhere with `TRAINHARD_CONFIG_FILE`.
3. `TRAINHARD__*` environment variables, nested with `__`
   (`TRAINHARD__DB__HOST`).

Settings are cached (`get_settings`, `reset_settings_cache`) and tests reset the
cache between cases. Secrets are `SecretStr`: `encryption.key` (Fernet) and the
Polar/IDP client credentials. `require_secret_key()` raises with the
`Fernet.generate_key()` hint when the key is missing, and `db_url` omits the
password when empty. Do not duplicate these values in docs — read
`hub/config.sample.toml`.

## Schema

`infrastructure/database/models.py` is the single source of truth. Grouped by role:

| Group        | Tables                                                                                |
| ------------ | ------------------------------------------------------------------------------------- |
| Identity     | `users`, `user_api_keys`, `auth_oauth_states`                                          |
| Workspace    | `athletes`, `coach_athletes`, `invitations`, `polar_oauth_states`                      |
| Activity     | `workouts`, `workout_files`, `rides`, `ride_laps`, `ride_detected_laps`                |
| Curves       | `ride_power_curve`, `ride_hr_curve`                                                    |
| Planning     | `workout_session_templates`, `planned_workouts`, `saved_routes`                        |
| Thresholds   | `athlete_threshold_events`                                                             |
| Recovery     | `athlete_recovery_days`                                                                 |

Reading rules:

- `athletes` is the workspace: everything activity-related hangs off
  `athlete_id`. `tp_athlete_id` and `polar_user_id` are the only integration links.
- JSON (`JSON`/`JSONB`) columns are the escape hatch for upstream payloads:
  `workouts.raw`, `rides.raw_session`, `ride_laps.raw_lap`,
  `athlete_recovery_days.raw/.hypnogram`, `saved_routes.geometry`. Keep
  queryable fields as real columns.
- `ride_power_curve` and `ride_hr_curve` denormalise `workout_id` next to
  `ride_id` so date-range queries filter through `workouts.workout_day` without
  a second join.
- `workout_session_templates.id` is a slug primary key; `planned_workouts.template_id`
  is a plain string, not a foreign key, so archiving a ride type never orphans rows.

### Sessions and the engine

Use `session_scope()` from the request dependency or a CLI command. It commits on
success, rolls back on exception, and always closes. The engine is a module-level
singleton (`get_engine`, `reset_engine`) built lazily from settings with
`expire_on_commit=False`; never open a second engine. Route handlers receive the
session through `Depends(get_session)`.

### FIT blob storage

`infrastructure/storage.py` defines the `FitFileStorage` protocol
(`put/get/delete/exists`) with `DatabaseFitFileStorage` as today's only
implementation: bytes go to `workout_files.content` (BYTEA, TOAST-compressed) and
`storage_backend` is set to `db`. `get()` still falls back to `file_path` on disk
for legacy rows, and `files migrate-to-db` copies those into the database — see
[FIT blobs in Postgres](../adr/2026-12-21-fit-blobs-in-postgres.md). The S3
backend is a documented placeholder: `get_fit_storage()` is the seam.

## Migrations

`alembic.ini` lives at the repo root; `migrations/env.py` takes the URL from
`Settings` and never hardcodes it. Startup (`create_app` lifespan, `db init`, and
each command that needs the schema) runs `alembic upgrade head`, guarded by a
stub check: if **any** pending revision's `upgrade()` is still `pass` or
`raise NotImplementedError`, `abort_if_pending_upgrade_empty` raises before
`context.run_migrations()`, so the whole upgrade is abandoned and *no* pending
revision — least of all a finished one before the stub — is applied or stamped.
The API lifespan catches `EmptyUpgradeError`, logs a warning naming the revisions,
and starts anyway on the old schema. CLI commands that call `init_schema()`
(`db init`, `sync`, the backfills, `files migrate-to-db`) do **not** catch it and
fail with a traceback. See
[why](../adr/2026-12-21-refuse-unfinished-migrations.md).

## Interfaces

- **HTTP:** `create_app()` builds the FastAPI app from settings: CORS from
  `settings.cors`, one exception handler mapping `DomainError` to
  `{"detail": …}` at its `status_code`, and 11 routers. `interfaces/http/deps.py`
  owns the request-scoped dependencies (`get_session`, `get_settings`,
  `get_fit_storage`, `get_current_user`, `get_current_active_user`).
  `interfaces/http/schemas.py` holds the response models plus the shared
  authorization helpers (`_require_workout_access`, `_athlete_display_name`).
- **CLI:** `interfaces/cli/app.py` is a Typer app with `db`, `athletes`,
  `power-curve`, `hr-curve`, `users`, `files` sub-apps, plus `serve` and `sync`.
  `-v` turns on DEBUG logging. Raise domain exceptions in the domain layer; at
  the CLI edge, catch and print a one-line `error: …` with `typer.Exit(2)` so no
  traceback reaches the user.
- **SDK:** `trainhard_hub.sdk` talks HTTP only and must never import `domain` or
  `infrastructure`. It sends `X-API-Key`, returns pandas DataFrames, and wraps a
  workout + track pair in a `Ride`. `NoFitFileError` signals "workout exists but
  no parsed FIT".

## Traps

- Two migrations import domain functions (`3703f44b9d76` imports
  `domain.workouts.templates`, `e2f8a1c04b39` imports
  `domain.planning.saved_route.upsert_from_planned`). Editing those functions
  changes what an old migration does on a fresh database — check the migrations
  before changing them.
- `data/` is the legacy on-disk FIT root. New syncs never write there.
- `files migrate-to-db` runs idempotent `ALTER TABLE … ADD COLUMN IF NOT EXISTS`
  DDL for databases created before BYTEA storage. It is the one place that
  bypasses Alembic; keep it that way and keep it idempotent.
- `session_scope()` inside a route handler is a bug: use `Depends(get_session)`.
- Every migration needs a working `downgrade()`. Create revisions with
  `pixi run alembic revision` (optionally `--autogenerate`) so the id is a random
  Alembic hash; never invent or continue sequential ids.
- Logging goes through `logging.getLogger(__name__)`, never the root logger.
