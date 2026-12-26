# 0003. Per-ride curve histograms

Status: Accepted

## Context

The product asks for two different things from power data: the peak power-duration
curve of one ride (MMP at each duration), and percentile bands (P50/P90/P95/P99)
of the same athlete over a date range. Percentiles cannot be derived from per-ride
peaks, and re-reading every FIT blob to answer a range query would be both slow and
impossible once a blob is missing.

## Decision

Per ride and per duration *t*, compute the whole time series of rolling-mean
power over a *t*-second window and bin it into a fixed histogram, storing the bin
counts in `ride_power_curve.histogram` alongside `max_power`, `samples_count`,
and a denormalised `workout_id`. `ride_hr_curve` does the same for heart rate.

- Power: 200 bins of 10 W over 0–2000 W. HR: 1 bpm bins. Durations are the fixed
  `DURATIONS_S` set (25 values, 1 s → 4 h), chosen to cover sprint through
  long-endurance windows and the 30-second-resolution points the MAP regression
  needs.
- Peak and percentiles both come out of the same row set: MMP is
  `max_power`, and percentiles fall out of the summed CDF.
- Aggregation across rides is **summing bin counts**, which is why a date range
  needs no per-ride parse.
- Outlier handling happens at read time: Tukey fences are computed per duration
  over the athlete's ride history, and aggregate curves drop upper outliers by
  default (`exclude_outliers`).

Rejected alternatives: storing only MMP per duration (no percentiles, no
aggregation beyond min/max); storing the full rolling series (many times the size
of a histogram for the same information at query time); recomputing on every
request from blobs (unavailable blobs, unbounded latency).

## Consequences

- **The bin edges and `DURATIONS_S` are a storage contract.** Changing either
  invalidates every stored histogram and requires `trainhard power-curve backfill`
  (`--force`). The same is true for HR binning.
- **`WORK_STEP_KJ` is a storage contract.** Changing the 100 kJ work step
  invalidates every stored `ride_power_curve_after_work` list and requires
  recomputing that table (`trainhard db post-deploy` after clearing its backfill
  record, or a full curve rebuild).
- The hub computes fences over the athlete's whole history, so a partial or
  half-written ride skews the fences for every later query.
- The denormalised `workout_id` keeps range queries to one join through
  `workouts.workout_day`.
