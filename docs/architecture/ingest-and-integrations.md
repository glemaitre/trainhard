# Ingest & Integrations

Pulling TrainingPeaks workouts and files, and Polar recovery data, into Postgres.
Neither provider offers a supported public API: both are reverse-engineered, can
break without warning, and are kept behind one client class each.

## Owns

- **`infrastructure/trainingpeaks/client.py`:** `TPClient` (async, `TPAPIError` /
  `TPAuthError`), the token cache, the request throttle, and the high-level
  helpers `get_user`, `list_athletes`, `get_workouts`, `get_workout_details`,
  `get_athlete_settings`, `download_workout_file`. `TP_API_BASE`,
  `MIN_REQUEST_INTERVAL`, `TOKEN_REFRESH_BUFFER_S` live here.
- **`infrastructure/polar/client.py`:** `PolarClient` (AccessLink v3),
  `PolarToken`, `authorization_url`, `exchange_authorization_code`,
  `register_user` / `deregister_user`, `list_sleep`, `list_nightly_recharge`,
  `list_activities`.
- **`domain/ingest/sync.py`:** `sync_athlete_window`, the `SyncProgress` event
  shape and `OnProgress` callback, `upsert_athlete`, `_ensure_workout_stub`,
  `sync_workout_files`, `store_activity_file` (one file → `WorkoutFile` row,
  stored bytes, parsed ride with laps/curves/track/intervals, workout metrics),
  `store_parsed_ride`, `backfill_tracks`, `backfill_power_curves`,
  `backfill_hr_curves`, `DETAIL_BATCH_SIZE`.
- **`domain/ingest/backfills.py`:** `BACKFILLS` (the ordered `power-curve` and
  `hr-curve` registry) and `run_pending_backfills`, which records each success in
  `backfills`.
- **`domain/ingest/polar_sync.py`:** `sync_polar_athlete`, `apply_sleep` /
  `apply_recharge` / `apply_activity`, `iso_duration_seconds`, `_activity_windows`.
- **`interfaces/http/routers/{sync,polar}.py`:** `POST /api/athletes/{id}/sync`,
  `POST /api/athletes/{id}/sync/stream` (SSE), the Polar connect redirect,
  `/oauth2/callback`, and disconnect.
- **`hub/tests/infrastructure/fakes.py`:** `FakeTPClient`, `FakePolarClient`, and
  the fixed payloads every integration test runs against.

## How it works today

1. **TrainingPeaks auth.** The coach's `Production_tpAuth` cookie is exchanged at
   `GET /users/v3/token` for a short-lived Bearer token, cached in memory for one
   client lifetime, refreshed 60 s before expiry under an `asyncio.Lock`
   ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)). A `401`
   clears the cache and retries exactly once; a `401` on the exchange itself raises
   `TPAuthError` asking for a fresh cookie.
2. **Throttle.** Serial requests are spaced at least `MIN_REQUEST_INTERVAL`
   (150 ms) apart. The throttle is not concurrency-safe, so the
   `DETAIL_BATCH_SIZE` (8) requests launched in one `asyncio.gather` read the same
   elapsed time and then fire almost together.
3. **Sync pipeline.** `sync_athlete_window` resolves targets from the roster
   (all, one name/id, or one workspace UUID), fetches the window's workout list,
   then details eight at a time, and for each workout: upserts the `workouts` stub,
   downloads each FIT/GPX file, then calls `store_activity_file`, which writes
   the bytes through `get_fit_storage()` (the Postgres `content` column or the S3
   object store), parses them, and writes the ride with its laps, curves, stored
   track, and detected laps. Database work stays serial on
   one session, because most workouts in a window are already synced and the run is
   dominated by the read-only detail round trip.
4. **Idempotency and failure handling.** Files are matched on `(workout_id, file_id)`
   plus `storage.exists`, so a re-sync skips what it holds. A parse failure is
   logged and skipped with the workout file kept, and any stale ride is deleted;
   derivation failures roll back their savepoint, delete any stale ride, and are
   logged separately without aborting the sync. Database errors propagate out of
   the sync so the SQLAlchemy session rolls back instead of being misreported as
   parse failures, aborting the current athlete's sync and skipping every later
   athlete in that run. `_copy_ride_metrics_to_workout` only fills `tss_actual` (if
   null), `avg_hr` (if null), and `max_hr` (if higher).
5. **Progress is one stream.** `SyncProgress` events (`start`, `listed`, `item`,
   `done`, `error`) drive both the CLI output and the SSE endpoint; `done` carries
   the plan-matching ambiguities.
6. **Backfills** recompute stored tracks and curves from the stored workout file
   (`track backfill`, `power-curve backfill`, `hr-curve backfill`, each skipping
   current derived data unless `--force`). After migrations and the health check,
   deployment runs `trainhard db post-deploy`: it refuses a schema behind head,
   executes unrecorded entries in `BACKFILLS` order, and commits each name to
   `backfills` only after success. A failure exits nonzero and stops the command;
   the failed and later entries remain pending, while earlier ones are not repeated.
7. **Polar** is Authorization Code with scope `accesslink.read_all`. The callback
   exchanges the code, registers the user (`409` means already registered, not an
   error), refuses a Polar account already linked elsewhere, and stores the
   encrypted token with its expiry. A sync then merges sleep, Nightly Recharge, and
   daily activity into one `athlete_recovery_days` row per workspace+date; activity
   is fetched in 28-day windows over the last 364 days.

## Invariants & protected boundaries

- **The TrainingPeaks cookie is the only long-lived credential** and is stored
  Fernet-encrypted in `users.tp_cookie_encrypted`. The Bearer token is never
  persisted, and the cookie is never logged
  ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)).
- **Upstream failures are surfaced, never swallowed.** `TPAuthError` /
  `TPAPIError` / `PolarAuthError` / `PolarAPIError` reach the caller with an
  actionable message; there is no silent retry beyond the single 401 retry.
- **Only workspaces already linked to TrainingPeaks sync.** A roster entry never
  creates a workspace implicitly, and an unlinked `workspace_id` raises.
- **Demo workout ids start at `9_000_000_000`.** `trainhard db seed` gives each
  demo slot the block `9_000_000_000 + slot * 1_000_000`, so demo
  workout ids and real TrainingPeaks ids never overlap, and `--reset` can name
  exactly what it owns. Demo athletes have no `tp_athlete_id`, so sync never
  touches them.
- **Registered backfills are idempotent and serving-safe.** To add one, append a
  stable name and callable to `BACKFILLS`; never rename a released entry, because
  its completion record is keyed by that name. The API must keep serving while its
  data is missing or partially backfilled. Curve endpoints return empty points and
  the UI shows its no-data state until the backfill commits.
- **The stored track is derived with the ride.** `store_parsed_ride` builds the
  default track from the same parsed records as the laps and curves, so replacing
  a workout file replaces the cache. `track backfill` rebuilds missing tracks and
  skips current ones on a second run. The workout file remains the source of truth.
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
- **An eight-request detail batch instead of one-at-a-time:** the window is
  dominated by that round trip, and the database work that follows is serial anyway.
- **One `SyncProgress` stream for CLI and SSE instead of two output paths:** the
  UI and the terminal then report the same thing by construction.
- **Recovery data merged per day instead of one table per Polar payload:** the UI
  reads a single day, and the raw payloads are kept alongside it.
