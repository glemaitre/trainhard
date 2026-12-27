# trainhard docs

Read [`lexicon.md`](lexicon.md) first: one word per concept. Read
[`architecture/`](architecture/README.md) (Living Subsystem Maps) for the single
current-truth reference of each subsystem, and keep the affected map in sync in
the same PR. [`adr/`](adr/README.md) is reserved for major, cross-cutting
decisions and durable engineering memory.

This file is the entry point: what the system is, how to run it, how to add
things, what will bite you, and what is known to be missing. Details live in the
maps (see [the map template](architecture/README.md#map-template)); package
READMEs and `trainhard/doc/` stay the human-facing setup and API reference.

## System picture

```
 ui/ (Vue 3) ──HTTP + OIDC cookies──▶ hub/src/trainhard_hub
                                        ├─ interfaces/http  FastAPI routers, SSE sync stream
                                        ├─ interfaces/cli   typer app (`trainhard`)
                                        ├─ domain           identity, invitations, athletes,
                                        │                   planning, workouts, ingest
                                        └─ infrastructure   Postgres ORM + Alembic, FIT
                                                            storage (BYTEA or S3),
                                                            TrainingPeaks, Polar,
                                                            Keycloak OIDC, Fernet
                                        │
        Postgres :5435 ◀────────────────┘──▶ tpapi.trainingpeaks.com · Polar AccessLink
                                        │
                                        └──▶ trainhard/ (library: FIT/GPX + analytics)
```

The six maps, each owning one subsystem:

- [Library & Analytics](architecture/library-and-analytics.md) — FIT/GPX parsing,
  1 Hz series, power/HR curve histograms, FTP/MAP/CP, PMC, alignment.
- [Hub & Persistence](architecture/hub-and-persistence.md) — layering, config
  layering, schema, engine and session rules, FIT blob storage, Alembic, CLI, SDK.
- [Ingest & Integrations](architecture/ingest-and-integrations.md) — the
  TrainingPeaks cookie→bearer flow, the sync pipeline, Polar OAuth, recovery days,
  and the test fakes.
- [Planning & Alignment](architecture/planning-and-alignment.md) — the ride-type
  catalog, frozen snapshots, date-effective thresholds, plan matching, detected laps.
- [Auth & Access](architecture/auth-and-access.md) — Keycloak OIDC, cookies,
  API keys, invitations, workspace authorization, secrets at rest.
- [UI & Shell](architecture/ui-and-shell.md) — routing and guards, the api client,
  dumb components, theme tokens, the playground, Vitest.

## Proposals

Not-yet-accepted plans for work larger than one PR. Unlike the maps and the ADRs,
these are **not current truth** — they describe work that has not been done, and
are folded into the affected map and then deleted once implemented. See
[`proposals/`](proposals/README.md).

## Data flow of one sync

1. `pixi run trainhard sync --email you@example.com --athlete "Jane Doe" --start … --end …`,
   or the UI's sync action, which streams the same progress events over SSE.
2. The coach's encrypted `Production_tpAuth` cookie is exchanged at
   `GET /users/v3/token` for a short-lived Bearer token.
3. Workouts, details, and missing files are processed serially under the request
   throttle and per-workspace advisory lock.
4. Every missing FIT/GPX file is downloaded, then parsing, storage, and SQL run off
   the event loop through `get_fit_storage()` (S3 in local development, otherwise
   the `db` code default). Each workout commits in one short transaction, so a later
   sync resumes from committed work. Parseable rides include laps, power/HR curves,
   a stored track, and aligned detected laps. A downloaded file that does not parse
   is kept without a ride; only a failed download makes the workout absent.
5. Same-day 1:1 plan links happen once at the end using pending workout ids read from
   the database, including commits from an interrupted sync. Flags clear in the same
   transaction, so later syncs do not relink user-unlinked plans or repeat ambiguities.
6. Workspaces linked to Polar then ingest sleep, Nightly Recharge, and daily
   activity into `athlete_recovery_days`.
7. The UI reads summary rows for lists and the stored track for the default
   `/api/workouts/{id}/track`. Cache misses and non-default point counts parse the
   workout file. Per-second samples are never stored as rows.

## Repo layout

- `trainhard/` — standalone library, import `trainhard`. Rules: [`../trainhard/AGENTS.md`](../trainhard/AGENTS.md).
- `hub/` — application package, import `trainhard_hub`, CLI `trainhard`. Rules: [`../hub/AGENTS.md`](../hub/AGENTS.md).
- `ui/` — Vue 3 + TypeScript + Vite app. Rules: [`../ui/AGENTS.md`](../ui/AGENTS.md).
- `docker/` — Compose files for app Postgres, Mailpit, Keycloak, and Silo, plus
  the `up.sh` provisioning script and the API/UI container images.
- `data/` — legacy on-disk FIT root, read by `files migrate-to-db` and
  `files migrate-to-s3`; the S3 migration leaves these files in place.
- `orca.yaml` — Orca default dev tab and the per-workspace VM recipe.
- `pixi.toml` — every task and dependency; `pixi.lock` is authoritative.

## Commands

Every task is a `pixi run <task>`; the `[tasks]` table in [`../pixi.toml`](../pixi.toml)
is the source of truth. Do not add a `justfile` or a second task runner.

| Task                                             | Does                                                                                          |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `pixi install`                                   | Create the `default` development environment explicitly. The API image uses the slim `prod` environment (`pixi install -e prod`) |
| `pixi run dev`                                   | Install Python and UI dependencies, start the Compose stack, migrate, then run the API and UI with honcho |
| `pixi run up` / `down` / `clean`                  | Start / stop / remove the Compose stack; `clean` preserves volumes and databases               |
| `pixi run migrate`                                | `python -m trainhard_hub db init` — Alembic to head                                             |
| `pixi run seed`                                   | Opt-in local demo dataset; pass `--reset` to delete and rebuild its demo-owned rows            |
| `pixi run api`                                    | FastAPI on `127.0.0.1:8000`                                                                     |
| `pixi run ui` / `ui-build` / `ui-test` / `ui-install` | Vite dev server / production build / vitest / `npm install`                                 |
| `pixi run trainhard <cmd>`                        | The product CLI: `db` (`init`, `seed`, `post-deploy`), `sync`, `athletes`, `power-curve`, `hr-curve`, `track`, `files`, `users` |
| `pixi run alembic …`                              | Alembic itself, for `revision`                                                                  |
| `pixi run test-lib` / `test` / `ui-test`          | The library, hub, and UI test suites                                                            |
| `pixi run test-release`                           | Release-promoter tests with fake commands and temporary Git repositories                        |
| `pixi run docs`                                   | Sphinx site for the library into `trainhard/doc/_build/html`                                    |
| `pixi run lint`                                   | pre-commit over all files                                                                       |

Library-only work is `pixi run test-lib`, plus `pixi run docs` when the public API
or the gallery examples changed.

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

## How to add an analytic

1. Implement it in `trainhard/src/trainhard/analytics/_<name>.py`, taking 1 Hz
   series or a `ParsedFit` rather than raw records.
2. Export it from `analytics/__init__.py`, and from the package root only if it
   belongs in the top-level surface — `trainhard/tests/test_public_api.py` asserts
   those names.
3. Add a unit test in `trainhard/tests/` and a runnable docstring example; `pixi run test-lib` collects both.
4. Follow [`trainhard/AGENTS.md` → Documentation](../trainhard/AGENTS.md#documentation).
5. Adding a duration or moving a bin edge is a storage-contract change: existing
   `histogram` rows are invalidated and need a backfill
   ([ADR 0003](adr/2026-12-21-per-ride-histogram-curves.md)).

## How to add a ride type

1. Author the block layout with the typed steps and targets in
   `domain/workouts/templates.py`, or add a catalog row through
   `/api/workout-templates`.
2. Fix the `group` and `environment`, which are constrained in the schema, and give
   it a slug id — `planned_workouts.template_id` references that slug as a plain
   string, not a foreign key.
3. To create a new planned row from an existing layout, go through
   `build_snapshot` so the prescription, the estimates, and the `ftp_used` /
   `map_used` are frozen together.
4. Retire an old ride type with `archived_at` (the `DELETE` on the catalog
   archives it); never delete a row that plans still reference.
5. Add a test in `hub/tests/domain/workouts/test_templates.py` and update
   [Planning & Alignment](architecture/planning-and-alignment.md) if the chain moved.

## Tests

```bash
pixi run test-lib      # trainhard/tests + src doctests — no Docker
pixi run up            # needed for hub tests (Postgres on :5435)
pixi run test          # hub/tests — integration against Postgres
pixi run ui-test       # vitest in ui/
pixi run test-release  # release logic — fake commands and local Git fixtures
pixi run lint          # pre-commit, same checks as CI
```

Hub tests are **integration tests**: `hub/tests/conftest.py` points
`TRAINHARD_CONFIG_FILE` at a missing file so `hub/config.toml` is never read, sets
`TRAINHARD__ENV=test` so `hub/config.local.toml` is skipped, creates
`trainhard_test` if missing, and applies migrations. The test database persists
across tests and runs: use unique emails and ids, or clean up the fixed fake ids
with an autouse fixture. Reuse the fixtures (`client`, `session`, `test_config`,
`make_user`, `registered_user`, `fake_tp`, `fake_polar`) instead of new ones.
`fake_tp` / `fake_polar` monkeypatch both the router and the ingest module, so
**no test reaches the network**. Tests marked `keycloak` need the local Keycloak stack.
Prefer `pytest -k …` while iterating; run the full suite before a PR.

**The suite keeps the `db` write backend.** `hub/tests/conftest.py` sets
`TRAINHARD__ENV=test` and points `TRAINHARD_CONFIG_FILE` at a missing file, so
`hub/config.local.toml` (and its `backend = "s3"`) is never loaded for the suite.
It runs on the code default (`db`) and stays runnable against Postgres alone. The
S3 write path is covered by the integration tests that talk to Silo directly
([`../hub/tests/infrastructure/test_storage.py`](../hub/tests/infrastructure/test_storage.py)),
which skip only when the endpoint is unreachable.

**A skip is not a pass.** The `engine` fixture skips the whole DB-backed suite
when Postgres is unreachable *or* when migrations cannot be applied — including a
pending stub revision. CI does not fail on skips, so check the skip count before
trusting a green run. CI itself runs these suites in
`.github/workflows/tests.yaml` (pixi locked) plus `.github/workflows/pre-commit.yaml`,
which uses plain Python 3.12 and Node 22 rather than pixi.
`.github/workflows/docs.yaml` builds the Sphinx site on every pull request and
deploys it to GitHub Pages on pushes to `main`. On pushes to `main`, after all
tests pass, the `Publish images` job in `tests.yaml` pushes the exact API image
that `test-api-image` smoke-tested (passed between jobs as an artifact) and
builds the UI image for `linux/amd64`, tagging both with the full commit SHA at
`ghcr.io/glemaitre/trainhard-api` and `ghcr.io/glemaitre/trainhard-ui`. Pull
requests do not publish. The `test-release` job covers the tag-release promoter.
`.github/workflows/release.yaml` promotes those same-digest SHA images for a
validated CalVer tag, publishes generated release notes, and proposes the
`trainhard-infra` release-file PR; see [Application releases](../README.md#application-releases)
for prerequisites and the maintainer procedure. Dependabot checks GitHub Actions
weekly and, when updates exist, opens one grouped pull request, which the user merges.

## Traps

- **Orca runs setup and default tabs concurrently.** It cannot make a tab wait
  for setup. `orca.yaml` therefore has no setup script and only one `dev` tab;
  `pixi run dev` completes installation, service startup, and migrations before
  honcho launches the API and UI. Do not split these steps back into concurrent
  Orca commands.
- **Worktree databases are logical, not full-stack isolation.** The main checkout
  uses `trainhard`; a linked worktree derives a stable `trainhard_<hash>` name.
  `pixi run up` creates a missing selected database without changing an existing
  one, and all app processes resolve the same name. Keycloak, S3, Mailpit, host
  ports, and the Postgres volume stay shared. `pixi run clean` preserves volumes;
  see the README for explicit selection and per-database cleanup.
- **`pixi run seed` is opt-in and local-only.** It refuses to run unless
  `TRAINHARD__ENV=local`; `pixi run up` and `pixi run dev` never run it. Demo
  rows use reserved id ranges starting at `9_000_000_000` and fixed demo-athlete
  UUIDs. `--reset` deletes the demo athletes and only reserved demo rows in the
  dev workspace, keeping the dev login, workspace and user-created rows there.
  User plans linked to demo rides survive but become unlinked. Any S3 objects
  left unreferenced after the rebuild remain for `files gc`; same-day resets can
  reuse objects, while later dates can orphan old ones.
- Say **ride**, not session. "Session" means four different things here (see the
  lexicon); say "SQLAlchemy session" or "web session" explicitly.
- A `workouts` row can have several `rides` (brick days, multi-file uploads);
  never assume one.
- `/track` and alignment only ever look at the **first** `workout_files` row
  (lowest `id`) of a workout, so extra rides of a brick day are neither shown nor
  aligned. A track-cache miss or changed alignment fingerprint can persist a
  missing ride, track, or refreshed alignment: those GET paths write.
- Per-second FIT samples are not rows. Default `/track` reads the deferred JSON
  stored track on `rides`; cache misses and non-default `max_points` parse the
  workout file (default 2000 points, max 10 000).
- The athlete's *current* FTP/MAP/HRmax is a cache of the newest threshold event,
  and a planned workout keeps the `ftp_used` it was estimated with. Never
  recompute an old plan against today's thresholds.
- Matching never crosses calendar days, and ambiguity is a question for the human,
  not a guess.
- Never edit `hub/config.local.toml` to hold a real secret — it is tracked and
  ships a development Fernet key. Real values go in `hub/config.toml` (git-ignored).
- `trainhard_hub.api` and `trainhard_hub.cli` are compatibility shims; new code
  belongs under `interfaces/`.
- **Realm import is skip-if-exists.** `docker/keycloak/trainhard-realm.json` only
  reaches an empty Keycloak database, so a realm change (for example
  `pkce.code.challenge.method: S256` or `verifyEmail`) needs the Keycloak volume
  dropped — `pixi run down` then `docker volume rm
  trainhard-dev_keycloak-postgres-data` — before `pixi run up`. Without that the
  running realm keeps the old settings and silently does not enforce the change.
- **The Keycloak healthcheck probes its management port with bash `/dev/tcp`.** The
  image ships no `curl`/`wget`, so `KC_HEALTH_ENABLED=true` and port 9000 are what
  `docker/docker-compose.keycloak.yml` waits on, and the ~50 s JVM start plus realm
  import is covered by 60 retries of 5 s, not by `start_period`.
- **Automating Keycloak login needs a browser-like cookie jar.** Keycloak marks its
  cookies `Secure` even over http, so Python's `cookiejar`/`httpx` drops them and
  the login POST fails with `Restart login cookie not found`; `curl` keeps them on
  `localhost`.
- **The admin console is separate from the dev user.** `http://localhost:9090/admin`
  (`admin` / `admin`) administers the realm; the app logs in as `dev@trainhard.local`
  / `dev-password`. They use separate realm-scoped SSO sessions: the admin console
  signs in to `master`, while the app uses `trainhard`.
- **Keycloak's cookies are large.** The `access_token` cookie is ~1.4 KB of value
  (a ~1.48 KB `Set-Cookie` header) and the refresh cookie ~0.7 KB, so both together
  are ~2.2 KB. That fits the 4 KB browser limit, but extra claims or scopes spend
  the headroom.

## Known limits

- **TrainingPeaks has no public API.** The cookie→bearer flow is
  reverse-engineered from `trainingpeaks-mcp` and can break without warning. The
  cookie also expires after roughly a week; when it does, the app records
  `users.tp_cookie_rejected_at` and shows a Reconnect action so the connector must
  paste a fresh one. There is no refresh path
  ([ADR 0004](adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)).
- **Polar has no refresh flow either.** An expired access token stops the sync and
  the workspace must reconnect. Activity is only fetched for the last 364 days, in
  28-day windows.
- **API sync coordination is single-process.** The in-memory registry rejoins SSE
  clients and owns browser-independent sync tasks in one API process. Postgres
  advisory locks also exclude the CLI, but running several API replicas is unsupported.
  Durable `syncs` rows store status and progress and mark syncs interrupted at
  startup so the UI does not show them as finished.
- **Network integrations are only proven against fakes.** No test touches the real
  TP or Polar API, so an upstream payload change is first noticed by a user.
  `pytest.mark.keycloak` covers the local OIDC stack only.
- **A skip is not a pass.** A missing Postgres or a pending stub revision turns the
  whole hub suite green without running it (see Tests above).
- **The stub-migration guard fails open only for local/test API startup.** One
  pending revision whose `upgrade()` is still a stub aborts the entire upgrade, so
  no other pending revision is applied either. In `local` and `test`, the API logs
  a warning and starts on the old schema, and the missing column surfaces as a
  runtime error rather than a startup failure. In every other environment the API
  does not migrate: a read-only revision check refuses an empty or outdated
  database, so run `trainhard db init` before starting it. CLI commands that call
  `init_schema()` fail outright with `EmptyUpgradeError`
  ([ADR 0007](adr/2026-12-21-refuse-unfinished-migrations.md)).
- **S3 is the local-development default, not the code default.**
  `hub/config.local.toml` sets `[storage] backend = "s3"`, so a fresh dev checkout
  writes new files to Silo, while the code-level default in
  `common/config.py` stays `db` for any environment whose config omits the key.
  Reads always follow the row's `storage_backend`, so `db`, `file` and `s3` rows
  coexist until every environment has migrated. The hub suite keeps the `db`
  default (see Tests above).
- **Orphaned objects wait for `files gc`.** Upload happens before the row commit
  and `delete()` never removes an object, so unreferenced objects accumulate in
  the bucket; only `files gc` removes them, only under the `activity-files/`
  prefix, and only after the `--min-age` grace period (default 24 h). It is a dry
  run by default. Do not run `--delete` while `sync` or `files migrate-to-s3` is
  writing: gc decides from a listing, and a concurrent re-upload of the same key
  can be removed. Point gc at the database that owns the bucket, because it
  decides from one database's rows. In local mode, `--delete` is refused when
  other databases exist on the Postgres server unless `--force` is passed; only
  override that guard after verifying that no other database uses the bucket.
  A dry run does not prove ownership. One bucket per database.
- **A backup now covers two stores: Postgres and the bucket.** `pg_dump` no
  longer contains the activity files, and dropping the Postgres volume leaves the
  objects in place. A restore needs both, and the two must be kept consistent.
- **Bump the curve contract carefully.** `DURATIONS_S`, the power/HR bin edges,
  and `WORK_STEP_KJ` are baked into stored curve columns; changing them
  invalidates existing rows and needs a backfill.
- **Disable is not a session kill in Keycloak.** Introspection returns `active:
  false` for a disabled user, but re-enabling the user makes their old, unexpired
  tokens active again; the sessions are not deleted by the disable.
- **`email_verified` gates in-app invitations only.** The received list
  (`GET /api/invitations/received`) returns nothing and in-app accept or decline
  by id answers 404 until the invitee's email is verified. Accepting or declining
  by copied link still matches on email equality even when the address is
  unverified, by design.
- **The realm client secret is inline in `docker/keycloak/trainhard-realm.json`.**
  Whether realm import supports environment placeholders for secrets is untested.
- **Partial realm import is unverified.** Only full import was tested for preserving
  supplied user ids; whether partial import keeps them is unknown.
- **A provider outage can still end a live SSO session.** A failed refresh now
  answers 503 and keeps the cookies, so an outage during the refresh itself no
  longer logs anyone out. The retried request after a successful refresh can still
  be refused: `token_is_active` fails closed when introspection errors or is
  unreachable, and a JWKS miss on a cold cache is a 401 too, so the UI's automatic
  logout can end a session that was still valid.
- **The hub sends no email.** Invitation links are copied by hand, so an invitation
  expires unnoticed if nobody passes it on. Keycloak's own recovery and verification
  emails *do* go through its SMTP server, which is Mailpit in dev.
- **Alignment work is compute-heavy but cached** by `rides.layout_fingerprint`; a
  prescription or threshold change forces a recompute at sync or on `/track`.
- **The UI has no shared store.** Cross-view state needs a new composable under
  `views/`, and every new API shape must be typed in `lib/api.ts` by hand.
- **Cross-tab refresh coordination needs Web Locks.** `refreshInFlight` in
  `ui/src/lib/auth.ts` is module state, so it shares one refresh per page only.
  A `trainhard.auth.token-refresh` Web Lock serializes refreshes across tabs of one
  origin: a tab that waited sends the token the previous holder rotated in, because
  tabs share one cookie jar. Each refresh aborts after 30 s, so a stalled request
  releases the lock instead of blocking every tab indefinitely. Browsers without
  `navigator.locks` keep the per-page promise, and two tabs there still race the
  single-use token: Keycloak rotates
  refresh tokens (`revokeRefreshToken`), the losing refresh is rejected
  (`invalid_grant`), and the whole token family is revoked, so every tab on that
  session is signed out. A shorter access token TTL is safe within one tab, not
  across tabs.
- **A database from before the Keycloak switch cannot log in as the dev user.**
  Kratos assigned a random id per developer, so the realm's fixed dev-user id
  cannot match the old row and provisioning fails with `Email already registered`.
  Delete that row or reset the database (see the README upgrade note).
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
- Keep this file to navigation, data flow, commands, recipes, traps, and limits.
  Details belong in a map, and values (versions, ports, dependencies) belong in the
  file that owns them.
