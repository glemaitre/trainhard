# Ingest & Integrations

Pulling TrainingPeaks workouts and files, and Polar recovery data, into Postgres.

Neither integration has a public supported API. Both are reverse-engineered and
can break without warning; keep each one isolated behind its client class.

## TrainingPeaks

`infrastructure/trainingpeaks/client.py` — `TPClient`, an async context manager
against `https://tpapi.trainingpeaks.com`.

Auth flow (mirrors the open-source `trainingpeaks-mcp` server):

1. The coach's `Production_tpAuth` browser cookie is the only long-lived
   credential. It is stored Fernet-encrypted in `users.tp_cookie_encrypted`.
2. `GET /users/v3/token` with that cookie returns a short-lived Bearer token.
3. The token is cached in memory for one client lifetime, refreshed 60 s before
   expiry (`TOKEN_REFRESH_BUFFER_S`), guarded by an `asyncio.Lock`.
4. Any `401` clears the cache and retries the request exactly once. A `401` on
   the token exchange itself raises `TPAuthError` telling the user to paste a
   fresh cookie.

See [cookie → bearer auth](../adr/2026-12-21-trainingpeaks-cookie-to-bearer-auth.md).

Endpoints used: `/users/v3/user` (roster), `/fitness/v6/athletes/{id}/workouts/{start}/{end}`,
`…/workouts/{workout_id}/details` (file infos), `/fitness/v1/athletes/{id}/settings`
(FTP, zones, weight), and `…/workouts/{workout_id}/rawfiledata/{file_id}` (bytes).
Serial requests are spaced at least `MIN_REQUEST_INTERVAL` (150 ms) apart.
**The throttle is not concurrency-safe** (no lock around `_last_request`), so the
`DETAIL_BATCH_SIZE` requests launched in one `asyncio.gather` all read the same
elapsed time, sleep together, and then go out almost simultaneously. Treat 150 ms
as a spacing for sequential calls, not as a global rate limit. `TPAPIError` means
a non-auth upstream failure; both error types are logged and surfaced, never
swallowed.

## Sync pipeline

`domain/ingest/sync.py` — `sync_athlete_window(cookie, athlete_id, athlete_name,
start, end, settings, *, workspace_id, on_progress)`.

1. Resolve targets from the TP roster (all coached athletes, one `--athlete`
   name/id, or one workspace UUID).
2. Only workspaces already linked to TrainingPeaks are synced; an unlinked
   `workspace_id` raises. Never create a workspace from a roster entry implicitly.
3. Fetch the workout list for the window, then details in batches of
   `DETAIL_BATCH_SIZE` (8) via `asyncio.gather`. The database work that follows
   stays serial on the single SQLAlchemy session, because most workouts in a
   window are already synced and the run is dominated by the read-only `details`
   round trip.
4. `_ensure_workout_stub` upserts the `workouts` row by `workout_id`, filling in
   `tss_actual` / `completed` if they were missing.
5. `sync_workout_files` downloads each file, stores the bytes through
   `FitFileStorage`, and parses them into a ride. File-level idempotency is
   `(workout_id, file_id)` plus `storage.exists`: a re-sync skips files already held.
6. `_store_ride` replaces any ride for that workout file and writes the ride,
   its FIT laps, its power and HR curves, and its detected laps. A parse failure
   is logged and the file is skipped; it never aborts the run.
7. `_copy_ride_metrics_to_workout` backfills `tss_actual` (only if null), `max_hr`
   (only if higher), and `avg_hr` (only if null) from the ride.
8. Once per workspace, `match_workouts_to_plans` links same-day 1:1 pairs and
   returns the ambiguous days for the user to resolve.
9. Then, for the same workspace, `sync_polar_athlete` runs if Polar is linked.

Progress is reported through `SyncProgress` events (`start`, `listed`, `item`,
`done`, `error`) so the CLI and the SSE endpoint share one stream. `done`
carries the ambiguity list.

Backfills recompute stored curves without re-downloading: `backfill_power_curves`
and `backfill_hr_curves` (`pixi run trainhard power-curve backfill` /
`hr-curve backfill`), each skipping work unless `--force`.

## Polar

`infrastructure/polar/client.py` — `PolarClient`, AccessLink v3.

- OAuth is Authorization Code, scope `accesslink.read_all`. `GET
  /api/athletes/{id}/polar/connect` returns the authorization URL after
  validating workspace access and that `[polar]` credentials exist; the state is
  stored in `polar_oauth_states` and consumed once by `/oauth2/callback`.
- The callback exchanges the code (`x_user_id` names the Polar user),
  **registers** the user with AccessLink (`POST /v3/users`, `member-id` = the
  workspace UUID; a `409` means already registered and is not an error), and
  refuses a Polar account already linked to another workspace.
- The access token is stored Fernet-encrypted on the workspace row with its
  expiry and `polar_connected_at`. Unlike TrainingPeaks there is no refresh
  flow: an expired token is reported in the sync stream and the user reconnects.
- `DELETE /api/athletes/{id}/polar` deregisters upstream and clears every Polar
  column. A failed deregistration is logged, not fatal.

`domain/ingest/polar_sync.py` — `sync_polar_athlete(workspace_id, settings)`:

1. Skip when there is no token; emit an `error` progress event when it expired.
2. Decrypt the token, then fetch sleep, Nightly Recharge, and daily activity.
   Activity is fetched in 28-day windows over the last 364 days
   (`_activity_windows`).
3. Merge the three payloads into one `athlete_recovery_days` row per
   workspace+date, keyed on each payload's date. Each payload is also kept
   verbatim under `raw["sleep" | "nightly_recharge" | "activity"]`.
4. `apply_sleep` / `apply_recharge` / `apply_activity` fill the typed columns:
   durations, sleep stages and hypnogram, HRV / beat-to-beat / overnight HR,
   breathing rate, steps, calories, and the ISO-8601 duration via
   `iso_duration_seconds`.
5. Stamp `synced_at` and `athletes.polar_last_synced_at`.

## Tests

`hub/tests/infrastructure/fakes.py` holds `FakeTPClient` and `FakePolarClient`
with fixed payloads. The `fake_tp` / `fake_polar` fixtures monkeypatch both the
router and the ingest module, so **tests never touch the network**. When you add
an integration call, add it to the fake too — otherwise every test that
exercises a sync path breaks.

## Traps

- The TrainingPeaks cookie expires in about a week. When it does, `TPAuthError`
  propagates with the "paste a fresh value" message; do not add silent retry
  loops or a longer-lived credential.
- Two sync endpoints exist and both cover the same window (2010-01-01 → today,
  not a caller-supplied range): `POST /api/athletes/{id}/sync` runs the sync
  inside the request, and `POST /api/athletes/{id}/sync/stream` streams the same
  `SyncProgress` events over SSE. The stream is a **POST**, so `EventSource`
  cannot consume it — the UI reads it with `fetch` plus a stream reader. Prefer
  the stream for anything long; do not add a third variant.
- `sync` on the CLI without `--cookie` / `--email` degrades to a Polar-only run
  and errors when no workspace has Polar linked. Keep that path explicit.
- Polar activity dates come from `start_time` with a `date` fallback, and the
  keys arrive hyphenated in the raw payload (`active-steps`, `daily-activity`).
  Both spellings are handled; do not drop the fallbacks.
- `MIN_RIDES_FOR_FENCE` and the outlier fences are computed over the athlete's
  whole history — a new integration that writes rides must not write partial
  rides, or fences will be wrong for everyone.
