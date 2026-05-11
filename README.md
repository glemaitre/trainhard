# training-peaks

Pull your TrainingPeaks athletes' workouts and `.fit` files into a local
PostgreSQL database for offline analysis. Built as a coach-side tool: it walks
the athletes you coach, downloads workout metadata + raw recorded files, parses
the FIT files with `fitparse`, and stores everything locally.

The Postgres cluster runs **locally inside the project** (under `.pgdata/`,
managed by pixi), so there is no system install to worry about.

## Setup

```bash
# 1. Install env (one-time)
pixi install

# 2. Initialise the local Postgres cluster + database + schema (one-time)
pixi run db-setup

# 3. Configure auth
cp .env.example .env
# Paste your Production_tpAuth cookie value into .env (see comments in the file)
```

## Daily usage

```bash
# Start postgres (idempotent; cluster lives in ./.pgdata)
pixi run pg-start

# List the athletes you coach
pixi run trainhard athletes list

# Sync a date range for one athlete (downloads workouts + FIT files + parses)
pixi run trainhard sync --athlete "Jane Doe" --start 2026-04-01 --end 2026-05-01

# Stop postgres when you're done
pixi run pg-stop
```

## Web UI

A Vue 3 + Vite frontend lets you browse the synced data in the browser.
Theme is taken from [glemaitre/gravly](https://github.com/glemaitre/gravly)
(orange palette, Inter font, soft cards).

```bash
# One-time: install JS deps (uses the nodejs that pixi pinned)
pixi run frontend-install

# Run the backend API and the frontend dev server in two separate terminals
pixi run api          # FastAPI on http://127.0.0.1:8000
pixi run frontend     # Vite on  http://127.0.0.1:5173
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

The Vite dev server proxies `/api/*` to the FastAPI backend (no CORS dance).
For a production build run `pixi run frontend-build` and serve `frontend/dist/`
with any static host.

## Python SDK (`trainhard.sdk`)

For notebooks / scripts, a tiny sync client wraps the FastAPI service and
returns pandas DataFrames so you can analyse rides without writing HTTP
boilerplate. Start the API first (`pixi run api`), then:

```python
from trainhard.sdk import Client

with Client() as c:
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

```
data/{athlete_id}/{workout_id}_<filename>.fit[.gz]   # raw downloaded files

Postgres schema (db: trainhard):
  athletes        — coached athletes
  workouts        — TP API metadata + planned/actual summary (TSS, HR, power…)
  workout_files   — pointer to local .fit on disk + content-type / size
  rides           — parsed FIT `session` summary (1 row per FIT)
  ride_laps       — parsed FIT `lap` rows (N per ride)
```

Per-second `record` samples are intentionally not loaded into Postgres — they
would explode the row count. The original FIT files stay on disk, so you can
always re-parse them with `fitparse` from a notebook when you need samples.

## Auth notes

TrainingPeaks does not expose a public coach API. We reuse the same approach
as the open-source [trainingpeaks-mcp](https://github.com/JamsusMaximus/trainingpeaks-mcp)
server: a `Production_tpAuth` browser cookie is exchanged at
`GET /users/v3/token` for a short-lived OAuth Bearer token, which is then used
for all subsequent calls. The token is cached in-memory for the lifetime of one
`trainhard` invocation.

The cookie lives roughly 7 days in your browser session — when it expires,
just paste a fresh value into `.env`.

### Finding the `Production_tpAuth` cookie

The cookie is `HttpOnly`, so `document.cookie` in the JS console won't show
it — you must use the browser's DevTools UI.

**Easiest path (works in any browser):**

1. Open https://app.trainingpeaks.com/ and confirm you are logged in (you
   should see your coach dashboard, not the login screen). Use a regular
   browser window, not Incognito/Private.
2. Open DevTools (`Cmd+Opt+I` on macOS, `F12` on Windows/Linux) and switch to
   the **Network** tab.
3. Reload the page (`Cmd+R` / `F5`).
4. Click any request whose **Domain** column is `tpapi.trainingpeaks.com`
   (you can type `tpapi` in the filter box to narrow the list).
5. In the right-hand panel, expand **Request Headers** and locate the
   `Cookie:` line. It contains many `key=value;` pairs.
6. Find `Production_tpAuth=<value>;` — copy **only the value** (everything
   between `=` and the next `;`).

**Alternative (Application tab):**

1. DevTools → **Application** tab → left sidebar **Storage** → **Cookies**.
2. There are usually several entries (`.trainingpeaks.com`,
   `app.trainingpeaks.com`, `home.trainingpeaks.com`). Click each — the
   cookie is typically under `.trainingpeaks.com` (note the leading dot, which
   means it's shared across all subdomains). You can type `tpAuth` into the
   filter row above the cookie table to narrow it down.
3. Copy the **Value** column for the `Production_tpAuth` row.

**Paste into `.env`:**

```bash
# .env  (just the value, no quotes, no Production_tpAuth= prefix)
TP_AUTH_COOKIE=V001...long-base64-ish-string...
```

Test that it works:

```bash
pixi run trainhard athletes list
```

If you get `Cookie rejected. Paste a fresh Production_tpAuth into .env.`,
the cookie has expired — just repeat the steps above.
