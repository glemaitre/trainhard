# training-peaks

Pull your TrainingPeaks athletes' workouts and `.fit` files into a local
PostgreSQL database for offline analysis. Built as a coach-side tool: it walks
the athletes you coach, downloads workout metadata + raw recorded files, parses
the FIT files with `fitparse`, and stores everything locally.

Local development runs **supporting services in Docker Compose** (app Postgres,
Mailpit, Ory Kratos, Ory Hydra, and the Kratos self-service UI). The API and
Vue app run on the host with pixi.

## Setup

```bash
# 1. Install env (one-time)
pixi install

# 2. Optional Kratos dev user (copied automatically by `pixi run up` if missing)
pixi run ory-prepare
# Edit docker/ory/dev-user.json if you want a different email/password.

# 3. Optional secrets: copy hub/config.sample.toml to hub/config.toml
#    (git-ignored). Local defaults live in hub/config.local.toml.

# 4. Optional: install git hooks (ruff, prettier, eslint, stylelint, vue-tsc)
pixi run pre-commit install
```

Lint the whole tree with `pixi run lint` (same checks as CI). First-time UI
lint needs `pixi run ui-install`.

## Daily usage

```bash
# Start supporting containers (Postgres :5435, Hydra :4444, Kratos UI :4455, Mailpit :8025)
pixi run up

# Start the API and UI on the host
pixi run api            # FastAPI on http://127.0.0.1:8000
pixi run ui             # Vite on  http://127.0.0.1:5173

# List the athletes you coach (uses the TrainingPeaks cookie stored for --email)
pixi run trainhard athletes list --email you@example.com

# Sync a date range for one athlete (downloads workouts + FIT files + parses)
pixi run trainhard sync --email you@example.com --athlete "Jane Doe" --start 2026-04-01 --end 2026-05-01

# Add -v before the subcommand for DEBUG logging (TP requests, responses, retries)
pixi run trainhard -v sync --email you@example.com --athlete "Jane Doe" --start 2026-04-01 --end 2026-05-01

# Stop the stack
pixi run down
```

Host-side CLI and pytest talk to app Postgres on `localhost:5435`
(password `postgres`). Compose-only port overrides use `TH_*` variables.

## Web UI

A Vue 3 + Vite app in `ui/` lets you browse the synced data in the browser.
Theme is taken from [glemaitre/gravly](https://github.com/glemaitre/gravly)
(orange palette, Inter font, soft cards). Every command is a pixi task — see
`[tasks]` in `pixi.toml`.

```bash
# One-time: install JS deps (uses the nodejs that pixi pinned)
pixi run ui-install

# Supporting containers, then API / UI on the host
pixi run up
pixi run api            # FastAPI on http://127.0.0.1:8000
pixi run ui             # Vite on  http://127.0.0.1:5173
```

Routes:

- `/` — landing page listing every athlete in the database (one card per
  athlete with workout count).
- `/athletes/<id>` — month calendar of that athlete's workouts. Chips show
  sport + title; a dot indicates a FIT file was uploaded. Use `‹` / `›` to
  navigate months.
- `/workouts/<id>` — workout deep-dive: planned vs. actual metric cards,
  FIT-derived ride summary, lap table, and a bar chart comparing per-lap
  power and heart rate.

The Vite dev server proxies `/api/*` to the FastAPI backend. Browser login uses
OAuth cookies on the API origin (`VITE_API_BASE_URL`, default
`http://localhost:8000`). For a production build run
`pixi run ui-build` and serve `ui/dist/` with any static host (nginx in
`docker/ui` proxies `/api` to the API).

## Python SDK (`trainhard.sdk`)

For notebooks / scripts, a tiny sync client wraps the FastAPI service and
returns pandas DataFrames so you can analyse rides without writing HTTP
boilerplate. Start the API first (`pixi run api`), then:

```python
from trainhard.sdk import Client

with Client(api_key="...") as c:
    athletes = c.athletes()                                 # DataFrame
    workouts = c.workouts(athlete_id=12345,
                          start="2026-04-01",
                          end="2026-05-01")                 # DataFrame
    ride = c.ride(workout_id=98765)                         # Ride object

ride.track.head()             # per-record DataFrame: t, d, lat, lng, alt,
                              # speed, power, hr, cadence, temp, timestamp
ride.laps                     # one row per lap with avg/max metrics + start_t/end_t
ride.summary                  # FIT session-level dict (NP, IF, calories…)
ride.metadata                 # workout_day, title, sport, description, comments
ride.has_gps, ride.gps_bounds

# Then it's just pandas:
ride.track["power"].rolling(60).mean().max()                # peak 1-minute power
ride.track.groupby(ride.track["t"] // 60)["hr"].mean()      # 1-minute HR average
```

Pass `max_points=N` to `c.ride()` (default 2000) to control track resolution —
higher = closer to raw FIT, lower = lighter payload.

### Power-duration curve

For every ride that has power data, sync (and the `power-curve backfill`
command) computes the t-second rolling-mean power series and stores both the
peak value **and** a 10-W-bin histogram of the rolling means for 15 fixed
durations (1 s → 2 h). Histograms aggregate cleanly across rides by summing
bin counts, so the API exposes percentile bands (P50/P90/P95/P99) alongside
the classic peak (= P100) curve over arbitrary date ranges.

```bash
# Backfill curves for already-synced rides (idempotent unless --force)
pixi run trainhard power-curve backfill
```

```python
with Client() as c:
    df = c.power_curve(athlete_id=12345, period="3m")
    # also: period="6m" / "1y" / "all", or explicit start=/end= dates
print(df[["duration_s", "max_power", "p50", "p90", "p95", "p99"]])
# Per-DataFrame metadata: df.attrs = {athlete_id, start, end, period, ride_count}
```

## Data layout

New syncs store raw `.fit` / `.fit.gz` bytes in Postgres
(`workout_files.content`, TOAST-compressed BYTEA). Per-second FIT `record`
samples are still **not** expanded into their own table — the API re-parses
the blob on demand for `/api/workouts/{id}/track`.

```
Postgres schema (db: trainhard):
  athletes        — coached athletes / workspaces
  workouts        — TP API metadata + planned/actual summary (TSS, HR, power…)
  workout_files   — FIT blob (content BYTEA) + metadata; storage_backend = db|file|s3
  rides           — parsed FIT `session` summary (1 row per FIT)
  ride_laps       — parsed FIT `lap` rows (N per ride)
```

**Legacy on-disk files:** older syncs may still have paths under
`data/{workspace_uuid}/`. Copy them into the DB without re-syncing:

```bash
pixi run trainhard files migrate-to-db
pixi run trainhard files migrate-to-db --delete-source   # remove disk copies after
```

## Auth notes

App login is OAuth2/OIDC via Ory Hydra (Kratos owns passwords). The API sets
`HttpOnly` cookies after `/api/auth/callback`. Create API keys at
`/coach/profile` for the Python SDK (`Client(api_key=...)` or
`TRAINHARD_API_KEY`).

Configuration is layered TOML under `hub/`:
`config.local.toml` (tracked defaults) then `config.toml` (git-ignored
overrides). Nested keys can also be set with `TRAINHARD__*` environment
variables.

TrainingPeaks does not expose a public coach API. We reuse the same approach
as the open-source [trainingpeaks-mcp](https://github.com/JamsusMaximus/trainingpeaks-mcp)
server: a `Production_tpAuth` browser cookie is exchanged at
`GET /users/v3/token` for a short-lived OAuth Bearer token, which is then used
for all subsequent calls. The token is cached in-memory for the lifetime of one
`trainhard` invocation.

**Web UI:** coaches connect their cookie at `/coach/profile`. It is encrypted
at rest with `[encryption].key` / `TRAINHARD__ENCRYPTION__KEY` and used for
sync from the app.

**CLI:** `athletes list` and `sync` decrypt that stored cookie for
`--email <user>`. `--cookie <value>` overrides it for a single run. The cookie
typically lasts about a week — when it expires, paste a fresh value from your
browser session (see the help on `/coach/profile` for step-by-step
instructions).

## Tests

Backend tests hit app Postgres (database `trainhard_test` on `:5435`), so
start the stack first:

```bash
pixi run up
pixi run test          # pytest hub/tests
pixi run ui-test       # vitest in ui/
```
