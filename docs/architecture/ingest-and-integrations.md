# Ingest & Integrations

Pulling TrainingPeaks workouts and files, and Polar recovery data, into Postgres.
Neither provider offers a supported public API: both are reverse-engineered, can
break without warning, and are kept behind one client class each.

## Owns

- **`infrastructure/trainingpeaks/client.py`:** `TPClient` (async, `TPAPIError` /
  `TPAuthError`), the token cache, serial request throttle, bounded download
  retries, and the high-level helpers `get_user`, `list_athletes`, `get_workouts`,
  `get_workout_details`, `get_athlete_settings`, `download_workout_file`.
  `TP_API_BASE`, `MIN_REQUEST_INTERVAL`, `TOKEN_REFRESH_BUFFER_S`,
  `DOWNLOAD_MAX_ATTEMPTS`, and `RETRY_AFTER_CAP_S` live here.
- **`infrastructure/polar/client.py`:** `PolarClient` (AccessLink v3),
  `PolarToken`, `authorization_url`, `exchange_authorization_code`,
  `register_user` / `deregister_user`, `list_sleep`, `list_nightly_recharge`,
  `list_activities`.
- **`domain/ingest/sync.py`:** `sync_athlete_window`, the `SyncProgress` event
  shape and `OnProgress` callback, the workspace advisory lock, serial workout
  pipeline, `_ensure_workout_stub`, `store_activity_file` (one
  file → `WorkoutFile` row, stored bytes, optional parsed ride with laps/curves/
  track/intervals and workout metrics), `store_parsed_ride`, `backfill_tracks`,
  `backfill_power_curves`, `backfill_power_curves_after_work`, and
  `backfill_hr_curves`.
- **`domain/ingest/sync_state.py`:** durable `Sync` status and progress creation,
  conditional progress updates, completion, latest-status lookup, and marking
  active rows interrupted at API startup.
- **`domain/ingest/backfills.py`:** `BACKFILLS` (the ordered `power-curve`,
  `hr-curve`, and `power-curve-after-work` registry) and `run_pending_backfills`,
  which records each success in `backfills`.
- **`domain/ingest/polar_sync.py`:** `sync_polar_athlete`, `apply_sleep` /
  `apply_recharge` / `apply_activity`, `iso_duration_seconds`, `_activity_windows`.
- **`interfaces/http/routers/{sync,polar,athletes}.py`:** `POST /api/athletes/{id}/sync`,
  `POST /api/athletes/{id}/sync/stream` (SSE), `GET /api/athletes/{id}/sync/status`,
  the process-local `SyncRegistry`, `POST` / `DELETE /api/athletes/{id}/trainingpeaks`
  connect and disconnect, the Polar connect redirect, `/oauth2/callback`, and disconnect.
  Every route that connects, syncs, or disconnects checks
  `domain.identity.service.require_integration_access`.
- **`hub/tests/infrastructure/fakes.py`:** `FakeTPClient`, `FakePolarClient`, and
  the fixed payloads every integration test runs against. `FakeTPClient` covers the
  coach roster, the assumed athlete-self roster, and the empty-roster fallback.

## How it works today

1. **TrainingPeaks auth and connect.** Any user stores their own
   `Production_tpAuth` cookie. Only the workspace owner, a linked coach whose
   `coach_athletes.can_manage_integrations` is true, or any linked coach of a
   workspace with no owner may connect, sync, or disconnect; a linked coach without
   the permission gets 403 while every linked coach may read the connection status.
   `require_integration_access` reads the link fresh on every request, so withdrawing
   the permission blocks the next request without disconnecting anything. An HTTP
   workspace sync decrypts the cookie of its
   connector (`athletes.tp_connected_by_user_id`), whoever starts the sync,
   exchanges it at `GET /users/v3/token` for a short-lived Bearer token cached in
   memory for one client lifetime, refreshes it 60 s before expiry under an
   `asyncio.Lock` ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)),
   and marks that connector's cookie as used. A `401` clears the cache and retries
   exactly once; a `401` on the exchange itself raises `TPAuthError` asking for a fresh
   cookie. Connect validates `tp_athlete_id` against the caller's own roster from
   `GET /users/v3/user` (`fetch_tp_roster`); an athlete account is assumed to list
   itself, or fall back to the user's `userId` when the list is empty. Unknown ids
   get 404, an id held by another workspace gets 409 with a claim-link message, and a
   missing connector or connector cookie gets 503 on a TrainingPeaks-only sync;
   when Polar is linked too, Polar still syncs and the response reports who must
   reconnect. Connect sets the connector; removing that coach clears it. Disconnect
   clears `tp_athlete_id` and the connector and deletes no data. When TrainingPeaks
   rejects a stored cookie with `TPAuthError`, the hub records
   `users.tp_cookie_rejected_at`: a sync flags the connector's cookie, while a roster
   listing or connect flags the caller's stored cookie. Storing a new cookie clears
   it. `GET /api/users/me/tp-credentials` and the athlete detail's `tp_connected_by`
   expose it as `needs_reconnect`.
2. **Throttle and download retries.** Serial requests stay at least
   `MIN_REQUEST_INTERVAL` (150 ms) apart. A download gets at most four attempts;
   `429`, `5xx`, and transport failures are retried with exponential backoff.
   `Retry-After` takes precedence and is capped at 60 seconds, and every retry and
   its actual delay are logged. JSON/detail calls retain only the single `401` retry.
3. **Resumable serial pipeline.** `sync_athlete_window` resolves targets and holds a
   Postgres advisory lock per workspace, covering API and CLI syncs. Workouts,
   details, and files are processed serially. Downloaded bytes for the current
   workout stay in memory until one short transaction commits its stub, files,
   rides, laps, curves, stored tracks, and intervals. Parsing, storage, and SQL run
   through `asyncio.to_thread`; cancellation waits for an active thread before
   releasing the advisory lock. Each active workspace sync pins one pooled connection
   for its `AUTOCOMMIT` advisory lock, acquired and released off the event loop;
   workout and progress transactions use additional short-lived connections.
4. **Idempotency and failure handling.** Files are matched on `(workout_id, file_id)`
   plus `storage.exists`, so committed work is skipped and content-addressed S3
   retries do not duplicate objects. A download that still fails rolls back its
   workout, is reported in `item` and `done.failed`, and is retried by the next sync.
   A file that downloads but fails to parse or derive is logged and stored without
   a ride; the workout and its other files commit. `TPAuthError`, storage errors,
   and database errors abort the sync and preserve earlier commits.
   `_copy_ride_metrics_to_workout` only fills `tss_actual` (if null), `avg_hr` (if
   null), and `max_hr` (if higher).
5. **Browser-independent progress.** `SyncProgress` events (`start`, `listed`, `item`,
   `done`, `error`) drive CLI and SSE output. The API starts each sync in its
   process-owned `SyncRegistry`, not in the response. SSE clients subscribe to
   replayable event history; disconnecting removes only that subscriber. A second
   stream joins the active sync, while a second non-stream request gets `409`.
   The `syncs` table stores status, message, `current`, and `total`; conditional
   updates write progress only while the row is running and unfinished. The status
   endpoint reads only this table, and successful completion preserves its last
   message. The UI reads it on mount, rejoins active progress, and shows interrupted
   or failed status on the sync button. Validation failures happen before registry
   creation and write no status row. The registry is deliberately single-process;
   multiple API replicas are unsupported.
6. **Pending plan matching and backfills.** New workout stubs set
   `plan_match_pending`. Once the serial loop finishes, matching selects only pending
   ids for the workspace, including commits from an interrupted sync, and clears the
   flags in the same transaction. Later syncs therefore do not relink user-unlinked
   plans or repeat old ambiguities. Backfills recompute stored tracks and curves from
   the stored workout file (`track backfill`, `power-curve backfill`, and
   `hr-curve backfill`, each skipping current derived data unless `--force`). After
   migrations and the health check, deployment runs `trainhard db post-deploy`: it
   refuses a schema behind head, executes unrecorded entries in `BACKFILLS` order,
   and commits each name to `backfills` only after success. A failure exits nonzero
   and stops the command; the failed and later entries remain pending, while earlier
   ones are not repeated.
7. **Polar** is Authorization Code with scope `accesslink.read_all`. Connect and
   disconnect require integration access; the callback checks the user stored with
   the OAuth state again through `require_integration_access`, so a withdrawal
   between connect and callback is refused with 403. The callback then
   exchanges the code, registers the user (`409` means already registered, not an
   error), refuses a Polar account already linked elsewhere, and stores the
   encrypted token with its expiry. A sync then merges sleep, Nightly Recharge, and
   daily activity into one `athlete_recovery_days` row per workspace+date; activity
   is fetched in 28-day windows over the last 364 days.

## Invariants & protected boundaries

- **Integration access is checked on every write.** The owner, a linked coach with
  `can_manage_integrations`, or any linked coach of a workspace without an owner may
  connect, sync, or disconnect TrainingPeaks and Polar. A linked coach without the
  permission gets 403; reading the status stays open to every linked coach. The
  permission starts off for new links; existing links were backfilled to true by the
  migration so their syncs continue, and demo seeding creates links with it on.
- **The TrainingPeaks cookie is the only long-lived credential** and each user's is
  stored Fernet-encrypted in `users.tp_cookie_encrypted`. An HTTP workspace sync
  uses its connector's cookie, never the caller's; the CLI uses the `--email` or
  `--cookie` the operator gives it. On an HTTP sync a missing connector or cookie is
  a 503 when TrainingPeaks is the only source, and a reconnect message while Polar
  still syncs when Polar is linked. The Bearer token is never persisted, and neither
  credential is logged ([ADR 0004](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md)).
- **Upstream failures are surfaced, never silently swallowed.** `TPAuthError` /
  `TPAPIError` / `PolarAuthError` / `PolarAPIError` reach the caller with an
  actionable message. The only retries are the single `401` retry and the logged,
  bounded download retries described above; an expired cookie still stops the sync
  and records `tp_cookie_rejected_at` so the UI offers a Reconnect.
- **SQLAlchemy sessions stay separate and writes serial.** Sync and request handlers
  never share a session. Download failures are workout-atomic; interruption can lose
  only the current workout, never earlier commits. Request transactions commit before
  a long sync or stream starts so authentication writes do not hold row locks.
- **Only workspaces already linked to TrainingPeaks sync.** A roster entry never
  creates a workspace implicitly, and an unlinked `workspace_id` raises. Connect
  only accepts an id present in the caller's own roster; a coach never handles an
  athlete's cookie.
- **Demo workout ids start at `9_000_000_000`.** `trainhard db seed` gives each
  demo slot the block `9_000_000_000 + slot * 1_000_000`, so demo
  workout ids and real TrainingPeaks ids never overlap, and `--reset` can name
  exactly what it owns. Demo athletes have no `tp_athlete_id`, so sync never
  touches them.
- **Registered backfills are idempotent and serving-safe.** To add one, append a
  stable name and callable to `BACKFILLS`; never rename a released entry, because
  its completion record is keyed by that name. The API must keep serving while its
  data is missing or partially backfilled. After-work points above zero and
  durability levels beyond Fresh remain empty until their backfill commits; Fresh
  durability uses the available fresh power curves throughout.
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
  user already holds.
- **One connector per workspace instead of the caller's cookie:** an athlete can
  sync without a coach, a coach never handles an athlete's cookie, and removing the
  connector stops sync until someone reconnects.
- **In-memory fakes for the whole suite instead of recorded fixtures or live
  calls:** recorded payloads go stale silently, and hitting a private API from CI
  is neither allowed nor reproducible.
- **Serial downloads for this fix instead of parallel workers:** resume and browser
  independence are independent of throughput. Parallel downloads and the
  download/S3/parse/SQL time split are follow-up #115.
- **A process-local registry plus Postgres advisory locks and progress instead of
  Redis or Celery:** the API is one process today; this covers browser reconnects,
  restart reporting, and CLI exclusion without another service. Multiple replicas
  would need a different registry.
- **One `SyncProgress` stream for CLI and SSE instead of two output paths:** the
  UI and the terminal then report the same thing by construction.
- **Recovery data merged per day instead of one table per Polar payload:** the UI
  reads a single day, and the raw payloads are kept alongside it.
