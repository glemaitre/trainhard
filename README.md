# training-peaks

Monorepo for two Python packages and a Vue app:

| Path | Import | Role |
|------|--------|------|
| [`trainhard/`](trainhard/) | `trainhard` | Standalone library: parse FIT/GPX, compute power/HR curves, MAP/FTP, PMC |
| [`hub/`](hub/) | `trainhard_hub` | Coach hub: TrainingPeaks ingest, Postgres, FastAPI, CLI, HTTP SDK |
| [`ui/`](ui/) | — | Vue 3 + Vite UI for the hub |

The **library** has no FastAPI, database, or TrainingPeaks dependency. Install it on its own (`pip install ./trainhard`) or via this workspace.

The **hub** pulls TrainingPeaks athletes' workouts and recorded files into local PostgreSQL for offline analysis. It uses `trainhard` to parse FIT/GPX and to compute ride statistics. The product CLI is still named `trainhard` (`pixi run trainhard …`); that entry point lives in `trainhard_hub`.

Local development runs **supporting services in Docker Compose**: app Postgres (:5435), Mailpit (:8025), Keycloak (:9090, which owns identities and issues tokens), and Silo (:9000) for S3-compatible object storage, with its console at http://localhost:9001 (`trainhard` / `trainhard-dev`). The API and Vue app run on the host with pixi.

## Library (`trainhard`)

Parse a file and compute statistics without starting the hub:

```python
from pathlib import Path

from trainhard import parse_activity, compute_power_curve, compute_pmc
from trainhard.analytics import build_1hz_power_series

parsed = parse_activity(Path("ride.fit").read_bytes())  # FIT or GPX, optionally gzipped
power = build_1hz_power_series(parsed.records, parsed.start_time)
curve = compute_power_curve(power)
```

```bash
pixi run test-lib   # pytest in trainhard/tests — no Postgres
pixi run docs       # Sphinx HTML → trainhard/doc/_build/html
```

API reference and gallery examples live in the library docs (`pixi run docs`). The library README is [`trainhard/README.rst`](trainhard/README.rst).

GitHub Actions builds the documentation on every pull request and publishes it to https://glemaitre.github.io/trainhard/ on every push to `main`.

## Quickstart

```bash
pixi run dev
```

`pixi run dev` installs the pixi environment and UI dependencies, starts the
supporting services, applies migrations, and runs the API on
http://127.0.0.1:8000 and the UI on http://localhost:5173. Honcho labels each
line with the process name (`api.1`, `ui.1`) or `system`. Press Ctrl+C to stop
both processes; the supporting containers keep running. In another terminal, run
`pixi run seed` for optional demo data. Linked Git worktrees automatically use
separate logical app databases; see [Worktree databases](#worktree-databases).

Log in as `dev@trainhard.local` / `dev-password`. Seeding is optional and
local-only (`TRAINHARD__ENV=local`): run it yourself when you want demo data;
neither `pixi run up` nor `pixi run dev` runs it. Allow about 3 minutes. The
demo dataset contains five athletes (four active and one empty), 300 rides
spread over the past year, dated FTP/MAP/HR-max thresholds, past and future
planned workouts, saved routes, and 90 recovery days per active athlete.

A second `pixi run seed` on the same date changes nothing. To delete and rebuild
the demo data with fresh dates, run:

```bash
pixi run seed --reset
```

Reset deletes the four demo athletes and their workspaces, then removes only
reserved-id demo rows from the dev workspace. It keeps the dev login and
workspace, other workspaces, and user-created rows in the dev workspace. A user
plan linked to a demo ride survives but becomes unlinked. Unreferenced S3
objects left after the rebuild stay in the bucket for `pixi run trainhard files
gc`; a same-day reset can reuse the same objects, while a later run date can
orphan the old ones.

## Setup

`pixi run dev` performs the initial installation automatically. To prepare a
checkout without starting the dev processes:

```bash
pixi install
pixi run ui-install
```

Optional secrets: copy `hub/config.sample.toml` to `hub/config.toml`
(git-ignored). Local defaults live in `hub/config.local.toml`. To install the
git hooks (ruff, prettier, eslint, stylelint, vue-tsc), run:

```bash
pixi run pre-commit install
```

Lint the whole tree with `pixi run lint` (same checks as CI). UI lint needs the
UI dependencies, installed by `pixi run dev` or `pixi run ui-install`.

### Upgrading an older checkout

**A database from the Ory era.** Kratos generated a random id per developer, so
the fixed dev-user id from the realm cannot match the old row and
`dev@trainhard.local` fails with `Email already registered`. Delete that row and
log in again:

```bash
docker exec trainhard-dev-db-1 psql -U postgres -d trainhard \
  -c "DELETE FROM users WHERE email = 'dev@trainhard.local';"
```

Deleting that row also deletes the stored TrainingPeaks cookie (a column on
`users`), its API keys, the coach links and the invitations it sent, so you must
reconnect TrainingPeaks at `/coach/profile` after logging in again. A workspace
it owned is **not** handed to the new dev user — that is a different row — so the
workspace is left orphaned and unreachable, not restored. To reset instead, drop
only the selected database as described in
[Worktree databases](#worktree-databases).

**The Keycloak PoC stack from PR #17.** If you ran the standalone
`trainhard-keycloak` project, remove it before `pixi run up`; it binds the same
ports (9090, 9091, 5436):

```bash
docker compose -p trainhard-keycloak -f docker/docker-compose.keycloak.yml down -v
```

**The pre-Keycloak identity stack.** Its compose file is gone, so `pixi run clean`
no longer removes the old identity database. The
`trainhard-dev_ory-postgres-data` volume is still on the host and nothing reads
it. If containers from the old identity stack still exist, remove them first (for
example with `docker rm -f` on those containers, or
`docker compose -p trainhard-dev down` from a checkout that still has those
compose files); otherwise the volume removal fails with `in use`. Reclaim the space
by hand:

```bash
docker volume rm trainhard-dev_ory-postgres-data
```

## Daily usage (hub)

```bash
# Install, start supporting containers, migrate, and run the API + UI together
pixi run dev

# Or run the pieces separately; pixi run api and pixi run ui each stay in
# the foreground and need their own terminal
pixi run up             # Postgres :5435, Keycloak :9090, Mailpit :8025, Silo :9000/:9001
pixi run api            # FastAPI on http://127.0.0.1:8000
pixi run ui             # Vite on  http://localhost:5173

# List the athletes you coach (uses the TrainingPeaks cookie stored for --email)
pixi run trainhard athletes list --email you@example.com

# Sync a date range for one athlete (downloads workouts + FIT files + parses)
pixi run trainhard sync --email you@example.com --athlete "Jane Doe" --start 2026-04-01 --end 2026-05-01

# Add -v before the subcommand for DEBUG logging (TP requests, responses, retries)
pixi run trainhard -v sync --email you@example.com --athlete "Jane Doe" --start 2026-04-01 --end 2026-05-01

# Stop the supporting containers (Ctrl+C stops the API and UI)
pixi run down
```

Host-side CLI and pytest talk to app Postgres on `localhost:5435`
(password `postgres`). Compose-only port overrides use `TH_*` variables.

### Worktree databases

The main checkout keeps the existing `trainhard` database. A linked Git worktree
uses `trainhard_<hash>`, derived from its resolved path. `pixi run up` and
`pixi run dev` create the selected database only when it is missing; repeating
either preserves its data. Startup prints the name, and migrations, the API, and
CLI commands resolve the same one.

To choose a database explicitly, export its name in the terminal before running
any pixi commands:

```bash
export TRAINHARD__DB__NAME=my_development
pixi run dev
```

Use a lowercase PostgreSQL-safe name. The configured role needs `CREATEDB`
permission when the database does not exist yet. If your ignored
`hub/config.toml` came from an older sample, remove its `name = "trainhard"`
line so it cannot override worktree derivation.

Moving or renaming a worktree changes its hash and selects a new empty database;
the old database remains and needs explicit cleanup.

Only the logical app database is isolated. The Compose project, host ports,
Postgres volume, Keycloak, S3, and Mailpit data remain shared, so run only one
full dev stack at a time. Tests continue to use `trainhard_test`. While other
databases exist on the local Postgres server, `files gc --delete` requires
`--force`; override it only after verifying that no other database references
the shared bucket.

`pixi run down` and `pixi run clean` preserve all volumes and databases. To
delete only this worktree's app database, stop its API and CLI processes, then
substitute the name printed at startup:

```bash
docker exec trainhard-dev-db-1 psql -U postgres -d postgres \
  -c 'DROP DATABASE "trainhard_<hash>" WITH (FORCE);'
```

Other volume cleanup is manual and can affect every worktree.

## Web UI

A Vue 3 + Vite app in `ui/` lets you browse the synced data in the browser.
Theme is taken from [glemaitre/gravly](https://github.com/glemaitre/gravly)
(orange palette, Inter font, soft cards). Every command is a pixi task — see
`[tasks]` in `pixi.toml`.

```bash
# Install everything, start containers, migrate, and run the API + UI
pixi run dev

# Or install JS deps and start each process separately
pixi run ui-install     # uses the nodejs that pixi pinned
pixi run up
pixi run api            # FastAPI on http://127.0.0.1:8000
pixi run ui             # Vite on  http://localhost:5173
```

Routes:

- `/` — sign-in redirect: anonymous visitors go to the Keycloak sign-in, and
  signed-in users go to their default page (coach `/athletes`, athlete own
  workspace, no role `/coach/profile`).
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

## API image

`docker/api/Dockerfile` builds the hub API as a container. A pixi stage installs
the locked `prod` environment (`pixi install --locked -e prod`, pixi 0.87.0, the
same version as CI), which holds runtime dependencies only; dev and docs tools
(`postgresql`, `nodejs`, `honcho`, `matplotlib`, Sphinx, `pytest`, `ruff`,
`pre-commit`) live in the `dev` feature and stay in the `default` environment. A
`debian:bookworm-slim` runtime stage then carries that environment plus the
`trainhard/` and `hub/` sources and `alembic.ini`. Both packages are editable
installs, so they must stay at `/app/trainhard` and `/app/hub`. The container
runs `trainhard_hub.interfaces.http.app:app` with uvicorn on port 8000 as uid
10001 and sets `TRAINHARD__ENV=production`. At startup it validates the settings,
then checks the database revision without migrating and refuses to start if it
differs from the code's head. Deployments must run `trainhard db init` with valid
non-development settings before starting or upgrading the container. In a checkout,
that command is `pixi run migrate`.

It carries no `hub/config.toml` or `hub/config.local.toml`, so every setting
comes from `TRAINHARD__*` variables:

| Variable | Example |
|----------|---------|
| `TRAINHARD__DB__{HOST,PORT,USER,PASSWORD,NAME}` | `db.example.com`, `5432`, `trainhard`, `db-password`, `trainhard` |
| `TRAINHARD__STORAGE__{BACKEND,ENDPOINT_URL,REGION,BUCKET,ACCESS_KEY,SECRET_KEY}` | `s3`, `https://s3.example.com`, `us-east-1`, `trainhard-activity-files`, `access-key`, `secret-key` |
| `TRAINHARD__IDP__{BASE_URL,CLIENT_ID,CLIENT_SECRET}` | `https://idp.example.com/realms/trainhard`, `trainhard-production`, `production-secret` |
| `TRAINHARD__API_URL` | `https://api.example.com` |
| `TRAINHARD__UI_URL` | `https://ui.example.com` |
| `TRAINHARD__COOKIE__SECURE` | `true` |
| `TRAINHARD__ENCRYPTION__KEY` | output of `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

Set the database, IdP, API/UI URL, secure-cookie, and encryption variables for
every deployment; set all storage variables when `BACKEND=s3`. Outside `local`
and `test`, startup and every CLI command refuse development defaults.
`trainhard db init` needs these settings too. The IdP client ID and secret must
differ from their defaults, the three URLs must have hostnames other than `localhost` and
`127.0.0.1`, and `TRAINHARD__COOKIE__SECURE=true` is required.

`TRAINHARD__IDP__BASE_URL` is the issuer the browser sees; set
`TRAINHARD__IDP__INTERNAL_BASE_URL` when the container reaches Keycloak on
another address.

```bash
# Build from a clean checkout, then run it against the dev stack in local mode
pixi run up
pixi run migrate
DB_NAME="$(pixi run python -c 'from trainhard_hub.common.config import Settings; print(Settings.load().db.name)')"
docker build -f docker/api/Dockerfile -t trainhard-api .
docker run --rm --network host \
  -e TRAINHARD__ENV=local \
  -e TRAINHARD__DB__HOST=localhost -e TRAINHARD__DB__USER=postgres \
  -e TRAINHARD__DB__PASSWORD=postgres -e TRAINHARD__DB__NAME="$DB_NAME" \
  -e TRAINHARD__ENCRYPTION__KEY="$(pixi run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
  trainhard-api
```

The image sets `TRAINHARD__ENV=production`; the override above is only for this
dev-stack example. Local mode permits the development defaults and applies
migrations at API startup instead of performing production's read-only revision
check. `--network host` lets the container reach the dev stack on `localhost`,
and the dev Postgres needs the password above over TCP. The CI `API image` job
builds this image, migrates the `trainhard` database, starts the container in
production mode with valid non-development placeholder settings, and fails when
`GET /openapi.json` never returns 200.

On every push to `main`, after all tests pass, CI publishes both images to GHCR
tagged with the full commit SHA: `ghcr.io/glemaitre/trainhard-api:<sha>` and
`ghcr.io/glemaitre/trainhard-ui:<sha>` (linux/amd64). Pull requests do not
publish. Pull a known version with:

```bash
docker pull ghcr.io/glemaitre/trainhard-api:<commit-sha>
docker pull ghcr.io/glemaitre/trainhard-ui:<commit-sha>
```

`docker/api/Dockerfile.dev` is the development variant: the same pixi pattern on
the `default` environment, with uvicorn `--reload` watching `hub/src` and
`trainhard/src`. Bind-mount the sources and pass `--user` so container writes stay
yours; unlike the prod image it sets no `USER`, and it loads
`hub/config.local.toml` from the mount because it does not set
`TRAINHARD__ENV=production`:

```bash
docker build -f docker/api/Dockerfile.dev -t trainhard-api:dev .
docker run --rm --network host --user "$(id -u):$(id -g)" \
  -e TRAINHARD__DB__NAME="$(pixi run python -c 'from trainhard_hub.common.config import Settings; print(Settings.load().db.name)')" \
  -v "$PWD/hub:/app/hub" -v "$PWD/trainhard:/app/trainhard" trainhard-api:dev
```

Both container examples pass the host-derived name explicitly because the
container has no host Git metadata. Without it, local startup falls back to
`trainhard` and can migrate the main checkout's database.

Keep `--user "$(id -u):$(id -g)"`: without it the container runs as root and
leaves root-owned `__pycache__` files in your bind-mounted checkout.

## Application releases

Application releases use CalVer tags `vYYYY.MM.DD`, with `.1`, `.2`, and so on
for later releases on the same day. Create the unsuffixed tag first. These tags
do **not** version the Python library: do not change `trainhard/VERSION.txt` or
`trainhard/src/trainhard/VERSION.txt` for an application release.

### Prerequisites

- The `origin/main` commit's `tests` workflow, including `Publish images`, must
have finished so both `ghcr.io/glemaitre/trainhard-api:<sha>` and
`ghcr.io/glemaitre/trainhard-ui:<sha>` exist. An older `main` commit is valid.
- The GitHub environment `release` must restrict deployments to selected tags
  matching `v*`. The workflow independently validates the exact CalVer format,
  calendar date, and `origin/main` ancestry. Use a repository ruleset that allows
  only the maintainer to create `v*` tags, and protect `trainhard-infra`'s `main`
  branch from direct pushes so the PAT cannot bypass pull-request review.
- Store `TRAINHARD_INFRA_PAT` as a secret in that environment, not as a
  repository secret. Use a fine-grained PAT restricted to the single repository
  `glemaitre/trainhard-infra`, with only **Contents: Read and write** and
  **Pull requests: Read and write** repository permissions. The workflow exposes
  it only to the infra-PR step.
- Merge the `trainhard-infra` deployment automation from
  [trainhard-infra#25](https://github.com/glemaitre/trainhard-infra/issues/25)
  so its `release` file triggers deployment.

### Cut a release

Push an annotated tag for the full 40-character lowercase commit SHA:

```bash
git tag -a v2026.12.25 -m "Release v2026.12.25" <commit-sha>
git push origin v2026.12.25
```

For a later release on the same day, use `v2026.12.25.1`, then `.2`, and so on.
Do not move or reuse a tag. Push one tag at a time. If a release run is canceled
while pending, rerun that same run after the active release finishes; reruns
safely reuse matching artifacts. The workflow peels the tag to its commit and
refuses a commit that is not an ancestor of `origin/main`.

Before changing release artifacts, automation inspects both SHA images and any
existing CalVer tags. If a SHA image is absent, open the `origin/main` commit's
`tests` workflow run, rerun its failed jobs through `Publish images`, wait for
both SHA tags, and then rerun the release workflow. Promotion uses
`docker buildx imagetools create`, never a rebuild, and verifies that each
CalVer image has exactly its SHA source's raw manifest digest.

Automation then publishes a GitHub release with generated notes and opens a
`trainhard-infra` PR changing only `release`:

```text
tag=v2026.12.25
sha=<full-40-character-lowercase-commit-sha>
```

The PR body links the GitHub release and lists migrations added since the
previous CalVer tag reachable from the release commit. The first release lists
all existing migrations; an empty list is reported as `None`. Review and merge
that PR to deploy. Deployment remains pinned to the full SHA; CalVer image tags
are same-digest aliases, not a new deployment contract.

Reruns reuse matching image tags, releases, and PRs. Any mismatch fails instead
of overwriting an artifact. Run the local release-logic tests with
`pixi run test-release`; they use fake commands and temporary Git repositories,
not real release services.

## Python SDK (`trainhard_hub.sdk`)

For notebooks / scripts that talk to a **running hub API**, a tiny sync client
returns pandas DataFrames so you can analyse stored rides without writing HTTP
boilerplate. This is not the `trainhard` library — it requires a running API
(`pixi run dev` or `pixi run api`).

```python
from trainhard_hub.sdk import Client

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
higher = closer to raw FIT, lower = lighter payload. The default reads the stored
track; other values parse the workout file.

### Power-duration curve

For every ride that has power data, sync (and the `power-curve backfill`
command) uses `trainhard.analytics` to compute the t-second rolling-mean power
series and stores both the peak value **and** a 10-W-bin histogram of the
rolling means for fixed durations (1 s → 4 h). Histograms aggregate cleanly
across rides by summing bin counts, so the API exposes percentile bands
(P50/P90/P95/P99) alongside the classic peak (= P100) curve over arbitrary
date ranges.

```bash
# Backfill tracks and curves for already-synced rides (idempotent unless --force)
pixi run trainhard track backfill
pixi run trainhard power-curve backfill
pixi run trainhard hr-curve backfill
```

After migrations and the deployment health check, run
`pixi run trainhard db post-deploy`. It executes each registered curve backfill not
yet recorded on this database, in registration order, and refuses a schema behind
head. A failure stops the command so the next invocation retries the pending
backfills.

```python
with Client() as c:
    df = c.power_curve(athlete_id=12345, period="3m")
    # also: period="6m" / "1y" / "all", or explicit start=/end= dates
print(df[["duration_s", "max_power", "p50", "p90", "p95", "p99"]])
# Per-DataFrame metadata: df.attrs = {athlete_id, start, end, period, ride_count}
```

## Data layout

`hub/config.local.toml` sets `[storage] backend = "s3"`, so local development
writes new files to **Silo**. A sync uploads the raw `.fit` / `.fit.gz` (or GPX)
bytes to the `trainhard-activity-files` bucket under the content-addressed key
`activity-files/<sha256>` and records the backend and key on the row. Per-second
samples are **not** expanded into their own table — the API serves the default
`/api/workouts/{id}/track` from the stored track on the ride. Cache misses and
non-default point counts re-parse the stored bytes via `trainhard.io`.

Postgres keeps the metadata and the parsed summaries:

```
Postgres schema (db: trainhard):
  athletes        — coached athletes / workspaces
  workouts        — TP API metadata + planned/actual summary (TSS, HR, power…)
  workout_files   — file metadata + storage_backend = db|file|s3 + storage_key;
                    content BYTEA holds the bytes only for `db` rows
  rides           — parsed ride summary + deferred stored track (1 row per file)
  ride_laps       — parsed lap rows (N per ride)
```

**`workout_files.storage_backend` and `storage_key`.** Each row's
`storage_backend` decides where a read goes: `db` reads `content`, `file` reads
the legacy `file_path`, and `s3` reads the object at `storage_key`. `storage_key`
is meaningful only for `s3` rows; it holds the content-addressed object key
`activity-files/<sha256>`, so a retry or a re-sync reuses one object. New writes
go to the backend in `[storage] backend`; the code-level default is `db`, and
`config.local.toml` overrides it to `s3` for local development.

**Migrating an existing local database.** With the stack up:

```bash
pixi run up                                # Postgres + Silo, and the buckets
pixi run trainhard files migrate-to-s3     # copy db and legacy file rows
```

`files migrate-to-s3` verifies each object's size and SHA-256 before flipping its
row, exits 1 if any row failed and 2 on a fatal error, and re-running it retries
failed and missing rows. It leaves the on-disk files in place but nulls
`file_path`, so they become unreferenced and deleting them stays a manual step.
Nulling `content` does not return the table's disk space. Reclaim it once the
migration is done, at the cost of an exclusive lock that blocks every reader of
the table while the rewrite runs:

```bash
pixi run compose exec db psql -U postgres \
  -d "$(pixi run python -c 'from trainhard_hub.common.config import Settings; print(Settings.load().db.name)')" \
  -c "VACUUM FULL workout_files;"
```

The `VACUUM FULL` step is optional: new and migrated syncs work without it.

Once files live in S3, objects that no `workout_files` row references are removed
only by `files gc`. It is a dry run by default:

```bash
pixi run trainhard files gc            # report what would be deleted
pixi run trainhard files gc --delete   # delete it
```

The command keeps objects newer than `--min-age` whole hours (default 24) and
keeps any object a row still references. It owns the whole `activity-files/`
prefix: any unreferenced object under it older than the grace period is deleted,
including nested keys such as `activity-files/tmp/x`. If no row references any
object, `--delete` is refused unless `--force` is passed. In local mode, deletion
is also refused when any other database exists on the Postgres server (apart
from system databases, the current database, and `trainhard_test`), because
their S3 references cannot be checked. Use a separate bucket per database, and
pass `--force` only after verifying that no other database uses this bucket. A
dry run does not prove ownership. Do not run `files gc --delete` while `sync` or
`files migrate-to-s3` is running: gc decides
from a listing, and a concurrent re-upload of the same key can be removed. A
failed `delete_objects` call stops the run with one `error: …` line (exit 2) and
prints no counters; re-run or dry-run to see what remains.

**Legacy on-disk files:** a database that has not migrated yet may still hold
`file` rows whose `file_path` points into `data/{workspace_uuid}/`.
`files migrate-to-s3` (the step above) reads those rows and uploads their bytes,
so it is the route for them now. An environment that deliberately stays on `db`
can instead copy them into Postgres:

```bash
pixi run trainhard files migrate-to-db
pixi run trainhard files migrate-to-db --delete-source   # remove disk copies after
```

`files migrate-to-db` selects only rows with `content IS NULL AND file_path IS
NOT NULL`, so it never touches a `db` row that already holds its bytes.

## Auth notes

App login is OAuth2/OIDC via Keycloak, with PKCE. `pixi run up` imports the
`trainhard` realm with a fixed dev user, `dev@trainhard.local` / `dev-password`,
and publishes the admin console at http://localhost:9090/admin (`admin` / `admin`).
The login pages use the bundled `trainhard` theme; an existing dev Keycloak
database keeps its previous theme until the realm is re-imported as described in
[Traps](docs/README.md#traps) (or set the login theme in the admin console).
The API sets `HttpOnly` cookies after `/api/auth/callback`. Create API keys at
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
`trainhard` CLI invocation (`python -m trainhard_hub`).

**Web UI:** coaches connect their cookie at `/coach/profile`. It is encrypted
at rest with `[encryption].key` / `TRAINHARD__ENCRYPTION__KEY` and used for
sync from the app.

**CLI:** `athletes list` and `sync` decrypt that stored cookie for
`--email <user>`. `--cookie <value>` overrides it for a single run. The cookie
typically lasts about a week — when it expires, paste a fresh value from your
browser session (see the help on `/coach/profile` for step-by-step
instructions).

## Tests

```bash
pixi run test-lib      # trainhard library unit tests (no Postgres)
pixi run docs          # library Sphinx site
pixi run up            # needed for hub tests
pixi run test          # pytest hub/tests (Postgres trainhard_test on :5435)
pixi run ui-test       # vitest in ui/
```
