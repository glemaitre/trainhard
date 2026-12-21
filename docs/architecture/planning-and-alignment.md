# Planning & Alignment

How a prescription becomes a planned workout, and how a recorded ride is matched
to it and measured against it.

## The chain

```
ride type (catalog, workout_session_templates)
    └─ block layout: steps, repeats, targets (FTP/MAP/watt/cadence)
          └─ planned workout (planned_workouts)
                ├─ params.snapshot: frozen name + source layout + expanded steps
                └─ estimated_tss / estimated_duration_h / estimated_if + ftp_used / map_used
                      └─ matched recorded workout (workouts.fulfilling_plan)
                            └─ alignment → rides.layout_offset_s / layout_match_score
                                              → ride_detected_laps
```

## Ride types (the catalog)

`domain/workouts/templates.py` owns the block-layout types
(`BlockLayout`, `BlockLayoutStep`, `BlockLayoutRepeat`, `ExpandedBlockLayoutStep`,
`CadenceTarget`, `TimeEnd`), the expansion and estimation functions, and the
legacy in-code `TEMPLATES` / `WorkoutTemplate` tuples.

- **Catalog rows live in Postgres** (`workout_session_templates`), seeded by a
  migration, and are edited through `/api/workout-templates`. The legacy in-code
  templates stay only so old `planned_workouts` rows still resolve; new work uses
  catalog entries with typed block layouts.
- `group` is constrained to `endurance`, `sprint`, `power_interval`,
  `cadence_force`; `environment` to `indoor`, `outdoor`, `unspecified`.
- **Archiving, not deleting.** `archived_at` retires a ride type; deleting would
  orphan the plans that reference it by slug.
- **TSS comes from the resolved power profile**, not from a stored number:
  `estimate_block_layout` computes NP as the 4th-power mean over the segment
  durations, then `IF = NP/FTP` and `TSS = (Σt/3600)·IF²·100` (Coggan). Grappe
  prescriptions are written in %MAP and converted with `FTP_OVER_MAP` (0.79, from
  `domain/workouts/templates.py`). That ratio is duplicated in the frontend as
  `MAP_FROM_FTP_RATIO` (`ui/src/lib/zones.ts`) and `FTP_OVER_MAP`
  (`ui/src/lib/blockLayout.ts`), so change all three together.

## Planned workouts and snapshots

`domain/planning/snapshot.py` freezes a prescription into
`planned_workouts.params.snapshot`:

- `source_block_layout` — the layout as authored, kept so the plan can be
  re-expanded later.
- `block_layout` — the **expanded** steps, resolved against the athlete's
  thresholds *at planning time*.
- `name` — the frozen title, stored beside the layouts rather than inside
  `metadata`.
- `metadata` — description, group, environment, template id, duration, distance.

`estimated_tss`, `estimated_duration_h`, `estimated_if`, and the `ftp_used` /
`map_used` that produced them are stored on the row. **Catalog edits never
rewrite an existing plan**, and `ftp_used` is recorded so a planned TSS does not
silently drift when the athlete's FTP changes.

`patch_requires_rebuild` decides whether a PATCH must rebuild the snapshot
(`block_layout`, `template_id`, `name`, `total_duration_s`, `distance_m`,
`planned_day`); `source_layout_for_patch` reuses the frozen source layout unless
the client sent a new one, and drops it when switching to a different ride type.

## Date-effective thresholds

`domain/athletes/service.py` is the only writer of threshold history.

- `athlete_threshold_events` holds one row per `(athlete, metric, effective_on)`
  for `ftp`, `map`, and `hr_max`. There is at most one row per date: saving the
  same date again **updates that row in place**, and `delete_threshold_event`
  (exposed as `DELETE /api/athletes/{id}/thresholds/{event_id}`) removes one and
  recomputes the cache. It is a dated history, not an append-only log.
- `threshold_event_effective_on` returns the latest event at or before a date,
  falling back to the earliest event when nothing precedes it — so an athlete who
  first recorded an FTP in March still gets a value for a January ride, rather
  than `None`.
- `upsert_threshold_events` creates the `effective_on` row first, seeded from the
  previous event's value and source (`fallback_to_earliest=False`), then applies
  only the fields the caller sent. A new date therefore never introduces a gap in
  the history.
- `Athlete.ftp_watts` / `map_watts` / `hr_max_bpm` (and their `*_source` fields)
  are a **cache** of the latest event, maintained by `recompute_threshold_cache`.
  Read the cache for display and the event table for history; never write the
  cache directly.

See [date-effective thresholds](../adr/2026-12-21-date-effective-threshold-history.md).

## Matching completed work to plans

`domain/planning/match.py` — `match_workouts_to_plans(session, athlete_id, workout_ids)`,
called at the end of each workspace sync.

- Only days touched by the newly created workouts are considered.
- A day with exactly one unlinked plan and exactly one unlinked workout is
  linked automatically, then its detected intervals are persisted immediately
  (`persist_detected_intervals_from_file`).
- A day with unlinked plans *and* unlinked workouts in any other count becomes a
  `MatchAmbiguity` reported to the user instead of guessed; a day with only plans
  or only workouts is ignored. **Matching never crosses calendar days.**
- Plans already carrying a `completed_workout_id` are left alone;
  `PlannedWorkout.completed_workout_id` is unique, so a workout fulfils one plan.

Manual link and unlink are `POST`/`DELETE` on the planned workout
(`interfaces/http/routers/planned.py`).

## Alignment

`domain/workouts/align.py` places a prescription on a ride's 1 Hz power.

**Where the prescription comes from** (`source_layout_for_workout`), in precedence
order:

1. `workouts.block_layout` — the per-ride override, expanded with the linked
   plan's `ftp_used`/`map_used` when there is one, else with the ride day's
   date-effective thresholds.
2. The linked plan's `params.snapshot.source_block_layout`, with the plan's own
   thresholds. **The plan froze its steps against a total duration, so its
   expansion is used verbatim rather than re-expanded** (no ride-length fill).
3. The cached catalog layout of `resolved_template_id`, expanded at the ride
   day's thresholds. An archived or missing ride type yields no layout.

**How it is placed:** `rasterize_expanded_steps` turns the expanded steps into
expected 1 Hz power and cadence; then

- **rigid** (`align_series`) always runs and searches a single offset for the best
  correlation;
- **elastic** (`align_elastic_segments`) also runs when there are at least two
  structured steps, every one at least `MIN_ELASTIC_STEP_S` (300 s) long, and they
  use at least two distinct watt levels — which is what real interval sessions
  need. Each block may stretch by `SLACK_FRAC` (25%) of its length, clamped to
  `MIN_SLACK_S`–`MAX_SLACK_S`.

The candidate with the higher score wins. A single-level prescription rasterizes
to a constant, so there is no lag to search for: it comes back as `matched=True`,
`offset=0`, with an undefined score. `SIGMA_OVER_MAP` (0.075) is the elastic power
noise allowance (σ = 7.5% of MAP), not the stretch; `MIN_ALIGN_SCORE` (0.4, from
`trainhard.analytics`) is the correlation floor both modes are gated on.

`LayoutMatch` carries `offset`, `score`, `matched`, `mode`, and `bounds`. The
result is persisted on the ride (`layout_offset_s`, `layout_match_score`,
`layout_matched`, `layout_default_power_watts`, `layout_fingerprint`) so the UI
does not re-align on every read, and the aligned windows become
`ride_detected_laps` rows with their `step_group`. `layout_fingerprint` is the
cache key: when the prescription or thresholds change, the fingerprint changes and
the intervals are recomputed.

## Interface entry points

- `/api/workout-templates` — catalog CRUD (coach only for writes; archiving is a
  `DELETE` returning the archived row).
- `/api/athletes/{id}/planned-workouts` — create, patch, delete, link, unlink.
- `PATCH /api/workouts/{id}` — retitle, re-describe, and set the ride type or a
  per-ride layout override. Changing the ride type of a **linked** workout is a
  `409` (the plan owns the prescription), and adopting a different ride type
  drops a now-stale override unless the request sends its own layout.

## Traps

- Do not re-expand a planned workout's steps at read time; use the frozen
  snapshot. Re-expanding against today's FTP makes old plans report new TSS.
- Never write `athlete.ftp_watts` directly — go through `upsert_threshold_events`
  so history and cache stay consistent.
- `planned_workouts.template_id` is a slug string, not a foreign key. Resolve it
  defensively and treat a missing or archived ride type as "no layout", not an error.
- Detected laps are not FIT laps. `ride_laps` comes from the device;
  `ride_detected_laps` comes from alignment. Do not mix them in the UI.
- Alignment runs while a sync holds a session, and on `/track` for rides with no
  stored alignment. Keep it cheap: it is a fit over 1 Hz series, not a per-record loop.
