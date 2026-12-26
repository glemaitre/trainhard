# 0006. Date-effective threshold history

Status: Accepted

## Context

FTP, MAP, and HRmax change over a season. A single mutable value per athlete looks
simpler but makes history wrong: a planned workout estimated in March would be
re-reported against July's FTP, curves and zone distributions for past rides would
shift every time the athlete retests, and there would be no way to answer "what was
my FTP on 12 April".

## Decision

Keep a dated history and treat the athlete row as a cache.

- `athlete_threshold_events` holds one row per `(athlete_id, metric, effective_on)`
  for the metrics `ftp`, `map`, and `hr_max`, with the `value` and its `source`.
  A unique constraint enforces one event per metric and date: re-saving that date
  updates the row, and `DELETE /api/athletes/{id}/thresholds/{event_id}` removes it.
- `threshold_event_effective_on` resolves the value for a date: the latest event at
  or before it, falling back to the **earliest** event when nothing precedes it.
  An athlete who first records an FTP in March still gets a value for a January
  ride instead of `None`.
- `upsert_threshold_events` inherits the previous value into a new `effective_on`
  row before applying changes, so editing one date does not erase later history
  or leave holes.
- `Athlete.ftp_watts` / `map_watts` / `hr_max_bpm` (plus their `*_source` fields)
  are a **cache** of the latest event, maintained by `recompute_threshold_cache`.
  Display reads the cache; anything date-sensitive reads the events.
- A planned workout records the `ftp_used` / `map_used` it was estimated with, so
  a stored planned TSS never drifts.

Rejected alternatives: one mutable column per metric (history lost, past data
rewritten); an audit log beside a mutable value (two sources of truth, and
date-effective resolution still duplicated everywhere); versioned athlete rows
(whole-row history for three numbers).

## Consequences

- Body weight joins the same history as metric `weight_kg`, cached in
  `Athlete.weight_kg` / `weight_source`. `weights_on` resolves many ride days
  with one query so per-kg analytics never look up weight once per ride.
- Per-kg power analytics keep outlier fences in watts, then divide each retained
  ride by its own day's weight before aggregation and FTP/MAP fitting.
- Every writer must go through `upsert_threshold_events`; writing the cached
  column directly desynchronises it from the history.
- Threshold lookups need a date, so callers hold the ride's or plan's date, not
  "now". That is the point, but it means new features must thread a date through.
- Deleting an event recomputes the cache for that metric only.
- This is a dated record, not an audit log: a value can be corrected or removed,
  so an edit rewrites that date rather than appending a superseding entry. The
  rejected alternative — an immutable log with a separate current pointer — was
  more machinery than a four-number history needs.
