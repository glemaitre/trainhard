# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does

CLI tool (`trainhard`) that downloads a coach's TrainingPeaks athlete data into a **locally-managed PostgreSQL** database, plus raw `.fit` files on disk. The project deliberately avoids needing a system Postgres install — the cluster lives under `.pgdata/` and is started/stopped via pixi tasks.

There is no public TrainingPeaks coach API; auth piggybacks on a `Production_tpAuth` browser cookie. The cookie is exchanged at `GET /users/v3/token` (base: `https://tpapi.trainingpeaks.com`) for a short-lived Bearer token, mirroring the approach used by the open-source `trainingpeaks-mcp` project.

**Local user auth** (OAuth2 password + JWT) secures the FastAPI API and Vue UI. Trainhard accounts are primary; TrainingPeaks is an optional data source linked via `athletes.tp_athlete_id`. Coaches and athletes are non-exclusive roles; internal invite links connect workspaces (`coach_invites_athlete` / `athlete_invites_coach`). No SMTP — invites are copy-pasted manually.

## Environment & common commands

This project uses **pixi** exclusively for env + dependencies; do not introduce `pip`/`venv`/`uv`/`poetry`/`conda` workflows.

```bash
pixi install                  # install env from pixi.lock
pixi run pg-init              # one-time: initdb in ./.pgdata
pixi run pg-start             # start cluster on localhost:5433
pixi run pg-stop
pixi run pg-status
pixi run db-create            # create the `trainhard` database (idempotent)
pixi run db-reset             # drop + recreate trainhard DB (destructive; dev only)
pixi run db-setup             # one-shot: init + start + create db + create schema
pixi run trainhard --help       # CLI entry point (== `python -m trainhard`)
pixi run trainhard db init      # create schema only (cookie/JWT not required)
pixi run trainhard users create --email you@example.com --role both
pixi run trainhard users set-password --email you@example.com   # if login fails after create
pixi run trainhard athletes list
pixi run trainhard sync --athlete "<name|tp_id>" --start 2026-04-01 --end 2026-05-01
pixi run api                  # FastAPI on :8000 (read-only, serves the Vue UI)
pixi run frontend-install     # one-time npm install in frontend/
pixi run frontend             # Vite dev server on :5173, proxies /api -> :8000
pixi run frontend-build       # vue-tsc + vite build into frontend/dist
```

The Postgres cluster listens on **port 5433** (not 5432) to avoid colliding with any system install. `psql` etc. are only on PATH inside `pixi run`/`pixi shell`. The frontend uses the `nodejs` binary pinned by pixi — there is no system Node requirement.

## Architecture

```
src/trainhard/
  config.py    Settings: TP_AUTH_COOKIE, TRAINHARD_DB_URL, TRAINHARD_DATA_DIR, TRAINHARD_JWT_SECRET (.env-driven)
  auth.py      pwdlib password hashing, JWT create/decode, FastAPI Depends(get_current_active_user)
  accounts.py  Invitation create/accept business logic
  routers/     auth.py, users.py, invitations.py — mounted from api.py
  client.py    TPClient — async httpx wrapper, cookie→Bearer exchange, 401 retry, 150ms throttle
  models.py    User, Athlete (UUID PK + nullable tp_athlete_id), CoachAthlete, Invitation, Workout, …
  db.py        engine + sessionmaker singletons + init_schema()
  fit.py       parse_fit(path) -> ParsedRide(session, laps) via fitparse; handles .fit.gz transparently
  ingest.py    sync_athlete_window() — orchestrates the end-to-end pull
  api.py       FastAPI service consumed by both the Vue UI and the Python SDK. JWT-protected. CORS allows :5173.
  sdk.py       Sync httpx wrapper exposing `Client.login()` + `Client(token=…)` + `Ride` (pandas-based).
  power_curve.py  DURATIONS_S, BIN_EDGES (200 × 10-W bins), compute_power_curve(), aggregate_histograms(), percentiles_from_hist(). Constants are global — changing them is a backfill.
  cli.py       Typer app: trainhard {db,users,athletes,sync,serve,power-curve}

frontend/                    Vue 3 + TypeScript + Vite (no UI framework)
  src/lib/auth.ts            JWT in localStorage, fetchAuthed wrapper, role/view-mode helpers
  src/lib/api.ts             typed fetch wrappers + Track/Lap/Bounds types
  src/lib/format.ts          unit formatters (km, kmh, watts, bpm, duration, sport icon)
  src/lib/metrics.ts         METRIC_SPECS — colour/unit/accessor table for power/HR/speed/cadence/alt/temp
  src/styles/theme.css       CSS variables mirroring gravly's --brand-* palette (#ff6600 base)
  src/router.ts              vue-router routes: /, /athletes/:id, /workouts/:id
  src/views/AthletesView.vue Landing grid of athletes
  src/views/CalendarView.vue Month grid of workout chips
  src/views/WorkoutView.vue  Tabbed deep-dive: Summary / Analysis / Laps
  src/components/
    LapTable.vue             Rich per-lap table (used in Laps tab + Analysis fallback)
    AnalysisTab.vue          Composes the Analysis tab content
    RouteMap.vue             Leaflet polyline + start/end circle markers
    MetricChart.vue          Reusable single-series Chart.js line chart
    LapStrip.vue             Horizontal lap bar; segment width ∝ lap duration
    CombinedChart.vue        Multi-axis Chart.js with click-legend toggle
```

### Data flow (the part that matters across files)

`cli.sync` → `ingest.sync_athlete_window` →
1. `TPClient.list_athletes()` — pulls coached athletes from `/users/v3/user`
2. Per athlete, upsert `athletes` row, then `TPClient.get_workouts(aid, start, end)` (`/fitness/v6/athletes/{aid}/workouts/{start}/{end}`)
3. For each workout: upsert `workouts` row (raw JSON kept in `workouts.raw`), then `TPClient.get_workout_details` for file metadata
4. For each `workoutDeviceFileInfos` / `attachmentFileInfos` entry: download via `/fitness/v6/athletes/{aid}/workouts/{wid}/rawfiledata/{file_id}`, save to `data/{workspace_uuid}/{wid}_<name>`, upsert `workout_files` row
5. Parse the saved file with `fit.parse_fit` and store one `rides` row (FIT `session` message) + N `ride_laps` rows (FIT `lap` messages)

Per-second FIT `record` samples are **intentionally not loaded into Postgres** to keep table sizes manageable. The raw `.fit`/`.fit.gz` is kept on disk so samples can be re-parsed ad-hoc.

### Power curve

Power curves are computed during `_store_ride` (so every sync produces one) by re-using `parse_fit_full`'s `records` list, resampling power to 1 Hz via `build_1hz_power_series` (NaN→0; gaps forward-filled), then rolling-mean + histogram per duration. Each `(ride, duration)` becomes a `ride_power_curve` row. `RidePowerCurve.workout_id` is denormalised so the API can date-range filter without joining through `rides`.

The aggregation endpoint sums histograms per duration across rides; percentiles are read off the cumulative count at one-bin resolution (10 W). Bins and durations are constants in `trainhard.power_curve` — changing them is a backfill: `pixi run trainhard power-curve backfill --force`.

### Web UI data flow

The Vue dev server proxies `/api/*` to the FastAPI backend (see `frontend/vite.config.ts`), so the frontend code only ever fetches relative paths. Three endpoints feed the UI:

- `GET /api/athletes` → list + workout count (one row per athlete, joined with `workouts`)
- `GET /api/athletes/{id}/workouts?start=&end=` → workout summaries for the calendar; `has_file` tells the UI whether a FIT was uploaded
- `GET /api/workouts/{id}` → single workout including the optional `ride` (FIT session) and `laps` array (DB-backed; cheap)
- `GET /api/workouts/{id}/track?max_points=N` → **parses the FIT file from disk on demand** (not from the DB) and returns subsampled per-record samples + lap timing + GPS bounds. Subsample stride is `len(records) // max_points`, plus the final record is always retained.
- `GET /api/athletes/{id}/power-curve?start=&end=&period=` → aggregated power-duration curve over a date window. `period ∈ {3m, 6m, 1y, all}` is a shortcut that overrides explicit dates. Sums per-ride histograms by bin and returns max + P50/P90/P95/P99 per duration.

The Workout view stacks two cards:
1. **Tabs card** — `Summary` (compact `<dl>` of metrics; each value prefers the FIT-derived ride number and falls back to the TP-side aggregate) and `Laps` (rich lap table).
2. **Analysis card** (only rendered when `workout.ride` exists, i.e. the FIT was parsed) — Leaflet map + elevation chart + lap strip + per-metric line charts, plus a toggle that folds them into a single multi-axis Chart.js plot (legend click toggles series; `display: 'auto'` hides empty axes).

The split exists so the Analysis card only mounts (and only fetches `/api/workouts/{id}/track`) when there's actually a FIT file — TP-only workouts skip the network call entirely.

### Python SDK

`trainhard.sdk` is a thin sync `httpx` wrapper around the FastAPI service that returns pandas DataFrames. It is the supported way to do analysis in notebooks. Key design choices:

- **HTTP, not direct DB access.** Same trust boundary as the Vue UI; FastAPI does the work.
- **`Ride` is a dataclass** (not a `pydantic.BaseModel`) — it owns mutable DataFrames; no validation overhead.
- **Track timestamps**: when the FIT session has `start_time`, the SDK adds a `timestamp` column (`pd.Timestamp`) computed as `start + pd.to_timedelta(t, unit='s')`.
- **Laps merge**: `Ride.laps` is the workout-endpoint lap data (richer: avg/max HR, power, NP, cadence) joined with `start_t`/`end_t`/`duration_s` from the track endpoint.
- **404 on `/track` → `NoFitFileError`** with a hint to run `pixi run trainhard sync`. Other HTTP failures → `LocalApiError`.
- **No top-level export.** `from trainhard.sdk import Client` only — keeps `import trainhard` and CLI startup pandas-free.

## Conventions

- **Workout summary numbers**: TP returns `totalTimePlanned`/`totalTime` in hours, distances in metres, power in W, HR in bpm. Column names use `_h`, `_m`, `_mps` suffixes to make units explicit.
- **Sport names**: `ingest._FAMILY_TO_SPORT` mirrors the reverse of `trainingpeaks-mcp`'s `SPORT_TYPE_MAP`. Keep them in sync if extended.
- **Upserts**: handled in plain SQLAlchemy with `session.get` + dirty-field assignment (not `INSERT ... ON CONFLICT`). Simple and works across backends; switch to `dialects.postgresql.insert` only if performance becomes an issue.
- **Auth scoping**: `Settings.load(require_cookie=True)` only on TP network commands. `Settings.load(require_jwt_secret=True)` on auth-bearing API routes. DB-only commands (`db init`) must remain runnable without either secret.
- **CLI errors**: surface as a one-line `error: …` via `_load_settings` / `typer.Exit` — do not let `RuntimeError` bubble into Typer's pretty-printed traceback.

## What's intentionally not here

- No Alembic / migrations. Schema changes on dev DB are destructive: `pixi run db-reset && pixi run trainhard db init`, then re-sync TP data.
- No SMTP for invites; share `/invite/{token}` links manually.
- No refresh tokens (30 min access tokens; re-login when expired).
- No tests yet — the public TP endpoints can't be hit without a live cookie. If we add tests later, use a captured-response fixture.
- No retry/backoff beyond the 401-once retry in `TPClient`. The 150 ms throttle is the only rate-limit defence.
