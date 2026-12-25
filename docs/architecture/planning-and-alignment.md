# Planning & Alignment

How a prescription becomes a planned workout, how a recorded ride is matched to
it, and how the recorded power is measured against the prescription.

## Owns

- **`domain/workouts/templates.py`:** the block-layout types (`BlockLayout`,
  `BlockLayoutStep`, `BlockLayoutRepeat`, `ExpandedBlockLayoutStep`, the target and
  end models), `expand_block_layout`, `estimate_block_layout`, `parse_block_layout`,
  `FTP_OVER_MAP`, and the legacy in-code `TEMPLATES` / `WorkoutTemplate` /
  `TemplateSegment` tuples.
- **`domain/planning/snapshot.py`:** `PlannedSnapshot`, `SnapshotMetadata`,
  `build_snapshot`, `parse_planned_snapshot`, `snapshot_dict`,
  `PRESCRIPTION_PATCH_FIELDS`, `patch_requires_rebuild`, `source_layout_for_patch`.
- **`domain/planning/planned_workout.py`:** `create_planned_workout`,
  `link_planned_workout`, and the shared `apply_snapshot` used by create and patch.
  Create freezes the snapshot, estimates and thresholds used; link enforces the
  same-day and conflict rules, sets `completed_workout_id`, and recomputes detected
  intervals. The HTTP router and demo seed both call these use cases.
- **`domain/planning/{resolve,match,route,saved_route}.py`:**
  `resolved_template_id`; `match_workouts_to_plans`, `MatchAmbiguity`;
  `PlannedRoute` and `parse_planned_route`; `upsert_from_planned` and the saved-route helpers.
- **`domain/athletes/service.py`:** `threshold_event_effective_on`, `weights_on`,
  `upsert_threshold_events`, `delete_threshold_event`, `recompute_threshold_cache`.
- **`domain/workouts/align.py`:** `source_layout_for_workout`,
  `expanded_steps_for_workout`, `rasterize_expanded_steps`, `align_workout_layout`,
  `persist_detected_intervals(_from_file)`, `layout_fingerprint_is_current`,
  `LayoutMatch`, `DetectedInterval`, and the alignment thresholds
  (`MIN_ELASTIC_STEP_S`, `SIGMA_OVER_MAP`).
- **`interfaces/http/routers/{planned,workouts}.py`:** catalog CRUD
  (`/api/workout-templates`), planned-workout CRUD plus link/unlink, and
  `PATCH /api/workouts/{id}` for title, ride type, and per-ride layout overrides.

## How it works today

1. **The chain:** ride type (catalog) → block layout → `create_planned_workout`
   with a frozen snapshot and estimates → `link_planned_workout` → alignment →
   detected laps.
2. **Ride types live in Postgres** (`workout_session_templates`, slug primary key),
   with `group` and `environment` check constraints. `archived_at` retires one;
   deleting would orphan plans, which reference it by slug rather than by foreign key.
3. **TSS comes from the resolved power profile,** not a stored number:
   `estimate_block_layout` computes NP as the 4th-power mean over the segment
   durations, then `IF = NP/FTP` and `TSS = (Σt/3600)·IF²·100` (Coggan). Grappe
   prescriptions are authored in %MAP and converted with `FTP_OVER_MAP` (0.79),
   which is duplicated in the frontend as `MAP_FROM_FTP_RATIO` and `FTP_OVER_MAP`.
4. **Plans freeze their prescription.** `params.snapshot` holds the name, the
   `source_block_layout` as authored, the **expanded** steps resolved against the
   athlete's thresholds at planning time, and metadata. `estimated_tss`,
   `estimated_duration_h`, `estimated_if`, and the `ftp_used` / `map_used` that
   produced them live on the row, so a later FTP change cannot silently move a
   stored planned TSS.
5. **Thresholds are date-effective.** `athlete_threshold_events` holds one row per
   `(athlete, metric, effective_on)` for FTP, MAP, HRmax, and body weight
   (`weight_kg`); a lookup takes the latest event at or before the date and falls
   back to the earliest one when nothing precedes it, so a ride predating the
   first record still gets a value. `weights_on` resolves many ride days in one
   query ([ADR 0006](../adr/2026-12-21-date-effective-threshold-history.md)).
6. **Matching happens once per workspace sync.** A day with exactly one unlinked
   plan and one unlinked workout is linked automatically and its intervals are
   persisted immediately; a day with unlinked plans *and* unlinked workouts in any
   other count is reported as a `MatchAmbiguity` for the human to resolve.
7. **Alignment** places the prescription on the ride's 1 Hz power and cadence:
   rigid searches a single offset and always runs; elastic also runs when there
   are at least two structured steps, each at least `MIN_ELASTIC_STEP_S` (300 s)
   long, with at least two distinct watt levels, and lets each block stretch by
   `SLACK_FRAC` (25%) clamped to `MIN_SLACK_S`–`MAX_SLACK_S`. Candidate choice
   uses paired squared error over the union of both prescribed spans: inside a
   candidate's bounds its fixed or warped target is the prediction, while each
   outside region predicts its local observed mean. For power and prescribed
   cadence, each channel's squared error is divided by its observed variance over
   the shared window before per-sample averaging. Cadence is included only when
   the prescription has at least two distinct finite levels, so a constant target
   carries no placement weight. Elastic must reduce the mean loss
   by more than the per-sample standard error of the paired difference, a
   deliberately small near-tie preference rather than a significance test;
   autocorrelated power makes that standard error understate uncertainty, and
   rigid wins otherwise. Candidate selection is unchanged and uses the unextended
   elastic bounds; the terminal candidate is applied only if elastic wins. After
   a matched elastic fit, an emission-scaled relative raw-mean likelihood test
   can move only the final bound to the exact recording end, capped by the last
   segment's existing slack band. Internal bounds stay on their original grid.
   With at least two finite samples on each side, extension occurs when the
   likelihood ratio is at most the log combined sample count, while a supported
   level change keeps the free cool-down edge. The reported elastic Pearson is
   recomputed after an extension, and a low score retains the original matched
   fit. On autocorrelated noise the extension often does not fire, leaving the
   bound exactly as before. A same-mean tail within the remaining slack and a
   30–120 s near-target cool-down may still be absorbed; an extension can make a
   bound worse by at most that slack. A single-level prescription comes back
   matched at offset 0 with no scoring.

## Invariants & protected boundaries

- **Read the frozen snapshot, never re-expand a plan at read time.** Re-expanding
  against today's thresholds makes old plans report new TSS.
- **Thresholds change only through `upsert_threshold_events`.** The `ftp_watts`,
  `map_watts`, `hr_max_bpm`, and `weight_kg` columns on `athletes` (plus their
  source fields) are a cache of the latest event, maintained by
  `recompute_threshold_cache`; writing them directly
  desynchronises them from the history. Saving the same `effective_on` date updates
  that row in place, and an event can be deleted — this is a dated history, not an
  append-only audit log ([ADR 0006](../adr/2026-12-21-date-effective-threshold-history.md)).
- **Matching never crosses calendar days,** and ambiguity is a question for the
  human, not a guess. Plans already carrying a `completed_workout_id` are left
  alone, and that column is unique: a workout fulfils one plan. Every explicit
  link goes through `link_planned_workout`, which also persists detected intervals.
- **Alignment precedence is fixed** (`source_layout_for_workout`): the per-ride
  override, else the linked plan's frozen source layout with the plan's own
  thresholds, else the non-archived catalog layout resolved at the ride day's
  thresholds. A missing or archived ride type yields no layout, not an error.
- **Detected laps are not FIT laps.** `ride_laps` comes from the device;
  `ride_detected_laps` comes from alignment and carries its `step_group`.
- **A linked workout's ride type is owned by the plan.** `PATCH /api/workouts/{id}`
  answers `409` when the workout fulfils a plan, and adopting a different ride type
  drops a now-stale override unless the request sends its own layout.
- **`layout_fingerprint` is the alignment cache key.** When the prescription,
  thresholds, or `ALIGNER_VERSION` changes the fingerprint changes, and the
  intervals are recomputed. Readers check the fingerprint before downloading or
  parsing the workout file; only a missing ride/track or a changed fingerprint
  takes that fallback.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **A dated threshold history with a cached current value instead of one mutable
  column ([ADR 0006](../adr/2026-12-21-date-effective-threshold-history.md)):
  one mutable FTP would rewrite the past every time the athlete retests.
- **Frozen snapshots instead of resolving the catalog on read:** a coach editing a
  ride type must not silently change the TSS of plans already on the calendar.
- **Archiving ride types instead of deleting them:** plans reference them by slug,
  and a deleted catalog entry would leave calendar days with no prescription.
- **Rigid plus elastic alignment with a common selection loss instead of
  comparing their Pearson scores:** rigid is right for steady blocks, elastic
  handles real interval warp, and variance-normalized power and cadence error
  over one shared window makes the choice with a small rigid near-tie preference.
- **Post-fit, band-capped terminal extension instead of forced in-search closure:**
  selection uses unextended bounds and only the winning elastic candidate is
  extended, preserving the offset and earlier steps. The last segment's existing
  slack band limits any regression, and detected-lap clipping keeps an exact
  ragged endpoint from creating a trailing window.
- **Matching reported as ambiguity instead of resolved heuristically:** pairing the
  wrong ride to a plan corrupts every downstream comparison, so the human decides.
- **A slug `template_id` instead of a foreign key:** renaming or archiving a ride
  type must not orphan or block the plans that reference it.
