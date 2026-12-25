# Ingest & Integrations

Pulling TrainingPeaks workouts and files, and Polar recovery data, into Postgres.
Neither provider offers a supported public API: both are reverse-engineered, can
break without warning, and are kept behind one client class each.

## Owns

- **`infrastructure/trainingpeaks/client.py`:** `TPClient` (async, `TPAPIError` /
  `TPAuthError`), the token cache, concurrency-safe request throttle, bounded
  download retries, and the high-level helpers `get_user`, `list_athletes`,
  `get_workouts`, `get_workout_details`, `get_athlete_settings`,
  `download_workout_file`. `TP_API_BASE`, `MIN_REQUEST_INTERVAL`,
  `TOKEN_REFRESH_BUFFER_S`, and `DOWNLOAD_MAX_ATTEMPTS` live here.
- **`infrastructure/polar/client.py`:** `PolarClient` (AccessLink v3),
  `PolarToken`, `authorization_url`, `exchange_authorization_code`,
  `register_user` / `deregister_user`, `list_sleep`, `list_nightly_recharge`,
  `list_activities`.
- **`domain/ingest/sync.py`:** `sync_athlete_window`, the `SyncProgress` event
  shape and `OnProgress` callback, the workspace advisory lock, four-worker
  download pipeline, `upsert_athlete`, `_ensure_workout_stub`,
  `sync_workout_files`, `store_activity_file` (one file → `WorkoutFile` row,
  stored bytes, parsed ride with laps/curves/intervals, workout metrics),
  `store_parsed_ride`, `backfill_power_curves`, `backfill_hr_curves`, and
  `SYNC_CONCURRENCY`.
- **`domain/ingest/sync_state.py`:** durable `SyncRun` status creation, completion,
  latest-status lookup, and marking running rows interrupted at API startup.
- **`domain/ingest/polar_sync.py`:** `sync_polar_athlete`, `apply_sleep` /
  `apply_recharge` / `apply_activity`, `iso_duration_seconds`, `_activity_windows`.
- **`interfaces/http/routers/{sync,polar}.py`:** `POST /api/athletes/{id}/sync`,
  `POST /api/athletes/{id}/sync/stream` (SSE), `GET /api/athletes/{id}/sync/status`,
  the process-local `SyncRegistry`, the Polar connect redirect, `/oauth2/callback`,
  and disconnect.
- **`hub/tests/infrastructure/fakes.py`:** `FakeTPClient`, `FakePolarClient`, and
  the fixed payloads every integration test runs against.

## How it works today

1. **TrainingPeaks auth.** The coach's `Production_tpAuth` cookie is exchanged at
   `GET /users/v3/token` for a short-lived Bearer token, cached in memory for one
   client lifetime, refreshed 60 s before expiry under an `asyncio.Lock`
   ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)). A `401`
   clears the cache and retries exactly once; a `401` on the exchange itself raises
   `TPAuthError` asking for a fresh cookie.
2. **Throttle and download retries.** A lock around `_throttle` spaces every request
   start at least `MIN_REQUEST_INTERVAL` (150 ms) apart, including concurrent calls.
   Details and downloads share a four-slot semaphore in the sync pipeline. A download
   gets at most four attempts; `429`, `5xx`, and transport failures are retried with
   exponential backoff, `Retry-After` takes precedence, and every retry is logged.
   JSON/detail calls retain only the single `401` retry.
3. **Resumable sync pipeline.** `sync_athlete_window` resolves targets and holds a
   Postgres advisory lock per workspace, covering both API and CLI syncs. Four
   workers fetch details and missing files. Each worker holds at most one downloaded
   byte buffer; multi-file workouts spool to a temporary directory. FIT parsing and
   storage calls run in worker threads. A database lock serializes writes, and each
   workout commits in one short transaction containing its stub, files, rides, laps,
   curves, and intervals. Parsing finishes before storage starts, keeping the S3
   upload-to-commit gap short. Cancellation waits for an active worker-thread commit
   before releasing its lock or temporary files.
4. **Idempotency and failure handling.** Files are matched on `(workout_id, file_id)`
   plus `storage.exists`, so committed work is skipped and content-addressed S3
   retries do not duplicate objects. A workout that still cannot download, parse, or
   derive a file is rolled back, reported in its `item` event and in `done.failed`;
   other workouts continue and the next sync retries it. `TPAuthError` and database
   errors still abort the sync and preserve earlier commits. Direct callers of
   `store_activity_file` retain its existing parse/derivation savepoint behavior.
   `_copy_ride_metrics_to_workout` only fills `tss_actual` (if null), `avg_hr` (if
   null), and `max_hr` (if higher).
5. **Browser-independent progress.** `SyncProgress` events (`start`, `listed`, `item`,
   `done`, `error`) still drive CLI and SSE output; `done` carries failure count and
   plan-matching ambiguities. The API starts each sync in its process-owned
   `SyncRegistry`, not in the response. SSE clients subscribe to replayable event
   history; disconnecting removes only that subscriber. A second stream joins the
   active sync, while a second non-stream request gets `409`. `sync_runs` persists
   status: the UI reads it on mount, rejoins running progress, and shows a row marked
   `interrupted` at API startup as incomplete. The registry is deliberately
   single-process; multiple API replicas are unsupported. The advisory lock also
   prevents a CLI sync from overlapping an API sync.
6. **Plan matching and backfills.** Once all workers finish, plan matching selects
   workout ids from the database window, including workouts committed by an earlier
   interrupted sync, and runs once. Backfills recompute stored curves without
   re-downloading (`power-curve backfill`, `hr-curve backfill`, each skipping unless
   `--force`).
7. **Polar** is Authorization Code with scope `accesslink.read_all`. The callback
   exchanges the code, registers the user (`409` means already registered, not an
   error), refuses a Polar account already linked elsewhere, and stores the
   encrypted token with its expiry. A sync then merges sleep, Nightly Recharge, and
   daily activity into one `athlete_recovery_days` row per workspace+date; activity
   is fetched in 28-day windows over the last 364 days.

## Invariants & protected boundaries

- **The TrainingPeaks cookie is the only long-lived credential** and is stored
  Fernet-encrypted in `users.tp_cookie_encrypted`. The Bearer token is never
  persisted, and neither credential is logged
  ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)).
- **Upstream failures are surfaced, never silently swallowed.** `TPAuthError` /
  `TPAPIError` / `PolarAuthError` / `PolarAPIError` reach the caller with an
  actionable message. The only retries are the single `401` retry and the logged,
  bounded download retries described above; an expired cookie still stops the sync.
- **Database writes stay serial and workout-atomic.** A SQLAlchemy session is never
  shared by concurrent tasks. Interruption can lose only in-flight workouts, never
  earlier commits. Request transactions commit before a long sync or stream starts
  so authentication writes do not hold row locks.
- **Only workspaces already linked to TrainingPeaks sync.** A roster entry never
  creates a workspace implicitly, and an unlinked `workspace_id` raises.
- **Demo workout ids start at `9_000_000_000`.** `trainhard db seed` gives each
  demo slot the block `9_000_000_000 + slot * 1_000_000`, so demo
  workout ids and real TrainingPeaks ids never overlap, and `--reset` can name
  exactly what it owns. Demo athletes have no `tp_athlete_id`, so sync never
  touches them.
- **Tests never touch the network.** `fake_tp` / `fake_polar` monkeypatch both the
  router and the ingest module. A new integration call must be added to the fake in
  the same change, or every sync test breaks.
- **Polar has no refresh flow.** An expired token is reported in the progress
  stream and the workspace must reconnect; deregistration failures are logged, not fatal.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **The browser cookie exchanged for a Bearer token instead of a password or a
  stored token ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)):**
  TrainingPeaks has no third-party OAuth, and the cookie is the credential the
  coach already holds.
- **In-memory fakes for the whole suite instead of recorded fixtures or live
  calls:** recorded payloads go stale silently, and hitting a private API from CI
  is neither allowed nor reproducible.
- **Four workout workers with temporary-file spooling instead of unbounded gathers:**
  downloads run in parallel while downloaded byte buffers stay bounded and each
  workout still commits atomically.
- **A process-local registry plus Postgres advisory locks instead of Redis or Celery:**
  the API is one process today; this covers browser reconnects and CLI exclusion
  without another service. Multiple replicas would need a different registry.
- **One `SyncProgress` stream for CLI and SSE instead of two output paths:** the
  UI and the terminal then report the same thing by construction.
- **Recovery data merged per day instead of one table per Polar payload:** the UI
  reads a single day, and the raw payloads are kept alongside it.
