# Lexicon

One word per concept. Use these words in code, CLI, docs, and UI text.

This repo overloads "session" four ways and "template" two ways. The lexicon
fixes that: pick the word these tables give you, and never use a bare
"session" or "template" in new prose.

## Words to avoid

| Never say                                        | Say instead                                                        |
| ------------------------------------------------ | ------------------------------------------------------------------ |
| session (for a recorded activity)                 | **ride** (one parsed FIT `session` message)                        |
| session (for a scheduled workout)                 | **planned workout**                                                |
| session (for a browser sign-in)                   | **web session** (OIDC cookie) or the **SQLAlchemy session**        |
| template (unqualified)                            | **ride type** (catalog entry) or **legacy template** (in-code)     |
| workout (when you mean the parsed file)           | **ride**, or **workout file** for the FIT/GPX bytes                |
| athlete (when you mean the storage/ownership unit) | **workspace** (the `athletes` row that owns everything)           |
| file / data / blob (unqualified)                  | **workout file**                                                   |
| job / task / run (for ingest)                     | **sync**                                                           |

## Domain

- **athlete**: a person a coach trains. The `athletes` row is simultaneously the
  **workspace**: it owns workouts, planned workouts, saved routes, threshold
  events, and recovery days. Say *athlete* for the person, *workspace* when you
  mean the row that scopes data. The API field is `athlete_id` either way.
- **user**: a local account (`users`), created by the first OIDC login (or by a
  test/admin helper), never by accepting an invitation — acceptance only sets
  flags, creates or claims a workspace, and adds links. Carries `is_coach` and
  `is_athlete` role flags, never a role list.
- **coach**: a user who may read and write the workspaces they are linked to.
- **coach link**: the `coach_athletes` row that grants one coach access to one
  workspace. Access is "owner or linked coach", nothing else.
- **coach team**: a coach-owned name and color used to group roster cards
  (`coach_teams`). Names are trimmed and unique case-insensitively per coach; a
  team grants no workspace access.
- **team assignment**: the `coach_team_members` row that places one athlete in
  at most one of the caller's coach teams. It works for coached athletes and the
  coach's own workspace, and is removed when the coach link, athlete, or team is
  deleted.
- **connector**: the user whose stored TrainingPeaks cookie a workspace syncs with
  (`athletes.tp_connected_by_user_id`). An athlete may be their own connector; a
  linked coach becomes it by connecting the workspace through their own roster.
  Removing that coach clears the connector until someone reconnects.
- **integration permission**: the per-link switch
  (`coach_athletes.can_manage_integrations`) that lets a linked coach connect, sync,
  and disconnect a workspace's integrations. It starts off for new links, applies to
  every source, and is granted or withdrawn only by the workspace owner; a linked
  coach of a workspace with no owner keeps it implicitly. A coach without it may
  still read connection status and ask for it, recorded in
  `coach_athletes.integrations_requested_at`.
- **invitation**: a single-use token that grants a coach link or a workspace on
  acceptance (`invitations`). Two kinds: `coach_invites_athlete` and
  `athlete_invites_coach`. It stores only the token hash, expires (seven days by
  default), records `accepted_at` or `declined_at`, and no access exists before
  acceptance. In-app listing and acceptance by id need a verified email; link
  acceptance matches on email only.
- **coaching request**: a `coach_invites_athlete` invitation with `athlete_id`
  null. It creates no workspace or coach link; accepting it links the inviter to
  the accepting athlete's own workspace, created if missing.
- **claim**: a `coach_invites_athlete` invitation with `athlete_id` set. It needs
  a coach link to a workspace with no owner, and accepting it makes the invitee
  the owner while leaving the coach link, its permission, and the connections in
  place. It deletes the invitee's own workspace only when that workspace is
  empty; two histories are never merged.
- **workout**: what TrainingPeaks reports for one date — planned and actual
  summary numbers, comments, `workout_id` primary key (`workouts`).
- **ride**: one parsed FIT `session` message belonging to a workout (`rides`).
  A workout can have several rides (a brick, a multi-file upload).
- **lap**: one FIT `lap` message of a ride (`ride_laps`).
- **detected lap**: a ride window aligned to one prescribed step group
  (`ride_detected_laps`). Not a FIT lap.
- **workout file**: the FIT/GPX bytes a ride is parsed from
  (`workout_files`), in Postgres `content` BYTEA or an S3-compatible object store.
  "Activity file" means the same thing.
- **storage backend**: where workout file bytes live — `db` (Postgres `content`,
  the code default), `file` (legacy on-disk path), or `s3` (any S3-compatible
  object store, keyed by `workout_files.storage_key`, and the local-development
  default). Each row's `storage_backend` decides where it is read;
  `[storage] backend` in config decides where new files are written.
- **storage key**: the content-addressed key of one workout file object,
  `activity-files/<sha256>` (`workout_files.storage_key`). Set only on `s3` rows;
  two rows share one key when they hold identical bytes.
- **stored track**: the deferred JSON cache on `rides.track` holding the default
  2,000-point chart points, laps, GPS bounds, and available metrics. The workout
  file remains the source of truth; alignment fields and detected laps stay
  separate live ride data.
- **ride type**: the catalog entry describing how a workout is prescribed —
  steps, durations, targets, environment (`workout_session_templates`). The UI
  says "ride type"; the API path is `/api/workout-templates`. A workout's ride
  type is `resolved_template_id`: the linked planned workout wins over the
  workout's own `template_id`.
- **legacy template**: the older in-code `WorkoutTemplate` / `TemplateSegment`
  tuples in `domain.workouts.templates`, expressed in %FTP and kept only so old
  `planned_workouts` rows still resolve. New prescriptions use block layouts.
- **block layout**: the typed prescription of a ride type or override: ordered
  steps and repeats, ends that are a duration, a distance, or open, and native
  targets that are power (FTP/MAP/watts), cadence, or heart rate. A measurement
  interval can restrict a target to part of a step.
- **step** / **repeat**: the two block layout elements. A repeat expands into
  its child steps.
- **expanded step**: a step after resolution against the athlete's thresholds,
  with concrete watts and a duration. Alignment and TSS estimation work on
  expanded steps.
- **snapshot**: the frozen prescription of one planned workout, stored in
  `planned_workouts.params.snapshot` (name, source layout, expanded steps,
  metadata). Editing the catalog never rewrites it.
- **planned workout**: one prescription on one calendar day
  (`planned_workouts`), with `estimated_tss`, `estimated_duration_h`,
  `estimated_if`, and the `ftp_used` / `map_used` it was estimated with.
- **planned route**: the persisted geometry of a planned workout
  (`planned_workouts.planned_route`), validated by `domain.planning.route`.
- **saved route**: a reusable route geometry owned by a workspace
  (`saved_routes`). Duplicates are allowed; only `upsert_from_planned` reuses an
  existing row with the same `geometry_hash`.
- **threshold event**: a date-effective physiological value in
  `athlete_threshold_events`. The 13 metrics are `ftp`, `map`, `hr_max`,
  `weight_kg`, `lthr`, `lt1_watts`, `lt1_hr`, `lt2_watts`, `lt2_hr`,
  `vt1_watts`, `vt1_hr`, `vt2_watts`, and `vt2_hr`. Latest value/source pairs on
  `athletes` cache the newest event: `ftp_watts`/`ftp_source`,
  `map_watts`/`map_source`, `hr_max_bpm`/`hr_source`, `weight_kg`/`weight_source`,
  `lthr_bpm`/`lthr_source`, `lt1_watts`/`lt1_watts_source`,
  `lt1_hr_bpm`/`lt1_hr_source`, `lt2_watts`/`lt2_watts_source`,
  `lt2_hr_bpm`/`lt2_hr_source`, `vt1_watts`/`vt1_watts_source`,
  `vt1_hr_bpm`/`vt1_hr_source`, `vt2_watts`/`vt2_watts_source`, and
  `vt2_hr_bpm`/`vt2_hr_source`. Events remain the source of truth.
- **lab test**: a dated `lactate_step` or `cpet` record in
  `athlete_lab_tests`, with JSONB stages and optional sprint and VO₂max
  measurements. The newest test on or before the model date can calibrate a
  Level 3 capacity profile.
- **zone reference**: `athletes.power_zone_reference` and
  `athletes.hr_zone_reference` choose among the `coggan`, `esie`, `lactate`, and
  `ventilatory` zone references. Analytics use the selected reference when its
  anchors are configured, then fall back to the first configured reference.
- **ESIE**: the zone reference anchored on MAP for power and %HRmax for heart
  rate. The legacy code alias `grappe` normalizes to `esie`.
- **body weight**: the athlete's mass in kilograms, stored as `weight_kg`
  threshold events with `weight_source`. A ride uses the latest event on or
  before its day, or the oldest event when the ride predates the first one.
  The profile Weight card edits this history and plots it as a step line over
  the selected time of interest.
- **recovery day**: one workspace+date of Polar sleep, Nightly Recharge, and
  daily activity (`athlete_recovery_days`).
- **integration**: an external source named in sync progress — `TrainingPeaks`
  or `Polar`.
- **sync**: one run that pulls TrainingPeaks workouts and files and/or Polar
  recovery days into Postgres.
- **demo dataset**: the local-only rows `trainhard db seed` writes — the dev
  login, the demo athletes and their demo-owned rows. Demo rows use reserved id
  ranges starting at `9_000_000_000`, and a demo athlete has a fixed `uuid5` id
  and no `tp_athlete_id`.

## Analytics

- **1 Hz series**: a per-second array resampled from FIT records with gaps
  filled (`build_1hz_power_series`, `_hr_series`, `_cadence_series`,
  `_altitude_series`, `_distance_series`). Curves, alignment, and window
  summaries all work on 1 Hz series, never on raw records.
- **gap fill**: `GAP_FILL_S` (5 s) — the longest run of missing seconds that is
  forward-filled. Longer runs stay NaN, except in the power series, which by
  default fills every missing second with 0 W.
- **MMP**: mean maximal power — the maximum of the rolling-mean series for one
  duration. It is the `max_power` of a power curve point.
- **power curve** / **HR curve**: per duration, the MMP/peak plus a histogram of
  the whole rolling-mean series. Power uses 200 bins of 10 W over 0–2000 W;
  HR uses 1 bpm bins over 0–250 bpm. Durations are the 25 fixed
  `DURATIONS_S` values from 1 s to 4 h.
- **work done**: cumulative energy since the start of a ride,
  `cumsum(power_1hz) / 1000` kJ. An effort counts per ride; each ride in a
  multi-file workout starts at 0 kJ.
- **effort level**: the work done at which a window must **start** for an
  after-work curve: a number of kJ, or kJ per kilogram multiplied by the ride
  day's **body weight**. Increasing the level can only lower power and reduce
  the ride count. Storage keeps a 100 kJ step (`WORK_STEP_KJ`); UI levels are
  500 kJ or 5 kJ/kg.
- **after-work power curve**: the power curve over windows that start after the
  ride has reached an **effort level**. Stored per ride in
  `ride_power_curve_after_work` as one JSON list of peaks per 100 kJ step for
  each duration; the fresh `ride_power_curve` is unchanged.
- **durability**: how power holds up as work done grows; `/durability` returns
  the after-work power curve plus FTP and MAP fits at each **effort level**. The
  profile Durability view shows them as a fan chart, a table of power as a
  percentage of fresh, and an FTP/MAP-vs-work chart; those estimates are display
  only and cannot be saved as thresholds.
- **histogram aggregation**: summing bin counts across rides aggregates curves,
  which is why percentiles (`p50`, `p90`, `p95`, `p99`) are possible for a date
  range. Changing the bin edges or durations is a breaking change for stored
  histograms. Per-kg curves divide each ride's peaks by its day's **body weight**
  before aggregation; their watt-binned percentiles are null.
- **power unit**: watts (`W`) by default or watts per kilogram (`W/kg`) when
  `per_kg=true`. FTP and MAP fits use the selected unit; CP W′ is J or J/kg
  respectively. The UI has one shared W/W/kg setting.
- **outlier fence**: a Tukey fence per duration over the athlete's ride history.
  When `exclude_outliers=true` (the default), `outlier_rides` flags a ride whose
  peak is strictly above the fence for its duration and the hub drops that ride
  at every duration. Durations without a fence never flag a ride.
- **NP** / **IF** / **TSS**: normalized power (4th-power mean), intensity
  factor (NP/FTP), and training stress score, per the Coggan formulas.
- **FTP**: functional threshold power. Four estimates are exposed: 20-min ×
  0.95, 60-min direct, 2-parameter CP, 3-parameter CP.
- **MAP**: maximal aerobic power, via the Pinot & Grappe (2014) regression.
- **CP**: critical power.
- **capacity profile**: the unified physiological estimate (`CapacityProfile`).
  Level 1 fits power only, Level 2 adds threshold priors, and Level 3 adds
  lab-calibrated Mader metabolism; available inputs select the level automatically.
- **VLamax**: maximal glycolytic rate in mmol·L⁻¹·s⁻¹ in the Mader model,
  calibrated from lactate, CPET, sprint, or prior inputs.
- **effective CP**: fatigue-adjusted critical power at one ride point
  (`cp_eff_w`). It drives the W′ balance plot and is not a saved threshold.
- **W′ balance**: remaining anaerobic work capacity (`w_prime_bal_kj`) during
  a ride. Supra-CP effort depletes it linearly; at or below CP, Skiba's
  exponential rule recovers it using the CP-to-power difference.
- **domain work**: ride energy split by `compute_domain_work` into moderate
  (<T1), heavy (T1–T2), and severe (>T2), with total and above-T1 kJ.
- **PMC**: the Performance Manager Chart — `ctl` (fitness, 42-day EWMA), `atl`
  (fatigue, 7-day), `tsb` (form, CTL − ATL).
- **alignment**: placing a prescribed block layout onto a ride's 1 Hz power.
  **rigid** alignment searches a single offset; **elastic** alignment lets
  segments stretch within `MIN_SLACK_S`–`MAX_SLACK_S`.
- **offset**: the seconds into the ride where the prescription starts
  (`rides.layout_offset_s`).
- **match score**: the alignment quality (`rides.layout_match_score`).
  `MIN_ALIGN_SCORE` (0.4) decides `layout_matched`.

## Persistence & platform

- **config layering**: `hub/config.local.toml` (tracked defaults) →
  `hub/config.toml` (git-ignored) → `TRAINHARD__*` environment variables,
  lowest to highest priority.
- **SQLAlchemy session**: the unit of work from `session_scope()`. Say it in
  full; never "session".
- **grace period**: the age an unreferenced object must reach before `files gc`
  may delete it (`--min-age` whole hours, default 24). It protects in-flight
  uploads, whose object exists before the row that will reference it commits.
- **migration**: one Alembic revision under `infrastructure/database/migrations/versions/`.
- **backfill**: one rebuild of derived ride data from stored workout files. A
  **registered backfill** is an entry in `BACKFILLS`; the `backfills` table records
  its stable name and `completed_at`. `trainhard db post-deploy` executes each
  unrecorded registered backfill in registration order.
- **stub migration**: a revision whose `upgrade()` is still `pass` or
  `raise NotImplementedError`. Its presence aborts the whole pending upgrade, so
  nothing on the path is applied or stamped — the stub included.
- **Orca workspace**: the IDE-level checkout and its dev tab and VM recipe
  ([`../orca.yaml`](../orca.yaml)). Not a workspace.
- **workspace creation recipe**: the Orca `environmentRecipes` entry in
  `orca.yaml` that provisions a disposable Scaleway VM per workspace.

## Access

- **web session**: an OIDC sign-in against Keycloak, carried by the
  `access_token` / `refresh_token` HttpOnly cookies. Not a ride, and not a
  SQLAlchemy session.
- **access token** / **refresh token**: the Keycloak-issued JWTs in those cookies.
  The access token is introspected against Keycloak's introspection endpoint on
  every request.
- **API key**: the `base64(uuid):secret` credential in `user_api_keys`, sent as
  `X-API-Key` or `Authorization: Bearer`. New keys store only a SHA-256 hash;
  a legacy argon2 hash is replaced with that digest after one successful verification.
- **OAuth state**: a single-use `auth_oauth_states` row that carries the
  post-login redirect and the PKCE verifier through the IDP round trip.

## UI

- **api client**: `ui/src/lib/api.ts`, plus the auth calls in `ui/src/lib/auth.ts`
  (`/api/users/me`, roles, `/api/auth/*`) — together, the only modules that talk
  to the backend.
- **workspace layout**: the full-height, non-scrolling page chrome a route opts
  into with `meta.workspace`. Not a workspace.
- **dumb component**: a component under `ui/src/components/` that receives props
  and emits events. It may import types from `lib/api.ts`, never `api.*`.
- **view-private composable**: shared state under `ui/src/views/` (for example
  `useAppShell.ts`) that components never import.
- **playground**: the DEV-only `/components` view listing dumb components.
- **theme token**: a `--*` variable from `ui/src/styles/_theme.css`.
- **numbers primitive**: the `--numbers-N` tokens used for spacing and absolute
  sizes, where `N` tracks the pixel-equivalent size at a 16px root.
- **legend panel**: the in-place panel a chart legend expands into over the plot,
  titled by the legend and holding its Date and Effort sections or its color
  keys and toggles. It closes only through its title, Escape (which discards an
  uncommitted date edit), or an outside click.
- **ride view**: the standalone ride page's **Cards** or **Compact** presentation.
  Cards keeps the separate metric cards; Compact keeps Overview identical and stacks
  ride curves. Embedded ride details always use Cards.
- **ride curves**: the Compact view's stacked Elevation, Power, Heart rate, and Cadence
  traces, with one shared x-axis and selection. This is distinct from the analytical
  **power curve** and **HR curve** above.
- **interval zoom**: a restricted viewport into a ride curve, held separately from the
  selected range. Manual reset preserves the selected range; clearing it or selecting
  outside the viewport resets zoom.
- **interval brush**: the click-drag range preview shared by stacked curves. Movement
  beyond 4 px creates the preview, drop commits the range, and cancellation or a short
  click creates no range event.
