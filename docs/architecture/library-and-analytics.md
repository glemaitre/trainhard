# Library & Analytics

The `trainhard` package: parse FIT/GPX bytes and compute endurance statistics.
Standalone — installable and testable with no database, no HTTP, and no hub.

## Owns

- **`trainhard/src/trainhard/__init__.py`:** the public surface (`parse_activity`,
  `parse_activity_from_bytes`, `compute_power_curve`,
  `compute_power_curve_after_work`, `compute_hr_curve`, `compute_pmc`,
  `align_series`, `align_elastic_segments`, `summarize_windows`), `__all__`, and
  `__version__` from the installed metadata with a `VERSION.txt` fallback.
- **`io/`:** `_activity.py` — `parse_activity_from_bytes` (the one entry point), the
  `parse_activity` alias, `parse_activity_track_from_bytes`. `_fit.py` —
  `ParsedFit`, `ParsedRide`, `ParsedTrack`, `is_fit_bytes`, `decompress_if_gzip`,
  `parse_fit*`, `track_from_parsed`. `_gpx.py` — `parse_gpx_full_from_bytes`.
- **`analytics/_power_curve.py`:** `DURATIONS_S`, `WORK_STEP_KJ`, and the power
  bin constants, `build_1hz_power_series`, `compute_power_curve`,
  `compute_power_curve_after_work`, `AfterWorkPowerCurvePoint`, `has_power_data`,
  `compute_ftp`, `compute_map`, the 2- and 3-parameter CP fits, `hampel_filter`,
  `outlier_fences`, `outlier_rides`, `percentiles_from_hist`,
  `aggregate_histograms`, `enforce_monotonic_decreasing`.
- **`analytics/_physiology.py`:** `CapacityProfile`, `ThresholdPriors`, the
  lactate/CPET input dataclasses, `fit_capacity_model`,
  `predict_capacity_power`, `decompose_power_curve`, `DurabilityDecay`,
  `compute_domain_work`, and `compute_w_prime_balance`.
- **`analytics/_metabolic.py`:** `MetabolicProfile`,
  `calibrate_metabolic_model`, `mader_lactate_rates`, and the Mader constants;
  CPET/lactate calibration also supplies Level 3 inputs to
  `fit_capacity_model`.
- **`analytics/_hr_curve.py`:** the HR bin constants, `build_1hz_hr_series`,
  `compute_hr_curve`, `has_hr_data`.
- **`analytics/_align.py`, `_elastic.py`:** `align_series` plus
  `build_1hz_cadence_series`, `series_from_segments`, `MIN_ALIGN_SCORE`;
  `align_elastic_segments` and its stretch/slack constants.
- **`analytics/_windows.py`, `_pmc.py`:** `summarize_windows`,
  `build_1hz_altitude_series`, `build_1hz_distance_series`, `WindowSummary`;
  `compute_pmc` with the CTL/ATL defaults.

## How it works today

1. **One parsing entry point:** `parse_activity_from_bytes` sniffs the format
   (`is_fit_bytes`), accepts gzip, and returns a `ParsedFit` (session, laps,
   records). GPX yields an empty `laps` list. Callers never choose a parser.
2. **Everything is a 1 Hz series.** `build_1hz_*` de-duplicates records by second,
   forward-fills missing seconds for at most `GAP_FILL_S` (5 s), and leaves longer
   gaps NaN. The exception is power, which by default fills *every* missing second
   with 0 W ("no signal" is "no power" for rolling means) — that default is what
   stored power curves are computed from.
3. **A curve stores a histogram, not just a peak.** For each of the 25
   `DURATIONS_S` (1 s → 4 h) a power curve keeps `max_power` (the MMP) plus the
   binned rolling means: 200 bins of 10 W over 0–2000 W. HR does the same with
   1 bpm bins. Percentiles fall out of the summed CDF, so a date range aggregates
   by adding bin counts. `compute_power_curve_after_work` instead returns one
   `max_power_by_step` list per duration: the suffix maximum of the rolling mean
   indexed at each 100 kJ work step, starting only at windows whose start is at
   or after that level. Index 0 equals `compute_power_curve`'s `max_power`,
   lists stop at the first step with no fitting window, and power never rises
   with the step index.
4. **Threshold estimation returns fits, not prescriptions:** `compute_ftp`
   (20-min × 0.95, 60-min direct, 2-parameter CP, 3-parameter CP) and
   `compute_map` (Pinot & Grappe 2014), each reporting the window it fitted. For
   hub `per_kg=true` responses, each ride is divided by its day's body weight
   before aggregation and fitting, so power is W/kg and CP W′ is J/kg.
5. **PMC** turns a `{day: tss}` mapping into `ctl` (42-day EWMA), `atl` (7-day),
   and `tsb`; the hub passes the athlete's whole history so the curve warms up.
6. **Alignment** rasterizes prescribed steps into expected 1 Hz power and cadence
   and searches for an offset — rigid always, elastic when the steps are long and
   multi-level. After a matched elastic Viterbi fit, an emission-scaled relative
   raw-mean likelihood test can move only the final bound to the exact recording
   end, capped by the last segment's existing slack band. It requires two finite
   samples on each side and preserves every internal grid bound; a supported
   level change retains the free cool-down edge. Autocorrelated noise often
   prevents extension, leaving the bound unchanged. Same-mean tails within the
   remaining slack and 30–120 s near-target cool-downs may still be absorbed.
7. **Unified physiology has three calibration levels.** `fit_capacity_model`
   fits Level 1 from power alone, Level 2 with Gaussian LT/VT threshold priors,
   and Level 3 when lactate or CPET inputs are present. Total power is
   `max(0, CP + W_eff / t - fade)`, approaches Pmax as duration approaches zero,
   and remains monotonic across the omni-domain ladder; aerobic, lactic, and
   alactic components stay additive. `decompose_power_curve` returns the raw
   components and `DurabilityDecay` models exponential post-work fade.
   `calibrate_metabolic_model` applies the Mader (2003) rates and bounded
   four-parameter lactate fitting to estimate VO₂max, VLamax, gross efficiency,
   LT1, MLSS, FatMax, and carbohydrate use. Level 3 refits CP around
   `MLSS / CP_TO_FTP_RATIO` rather than applying a downward FTP bias.
   `compute_w_prime_balance` depletes W′ linearly above CP and recovers it
   exponentially at or below CP; `compute_domain_work` reports moderate,
   heavy, severe, total, and above-T1 work in kJ.

## Invariants & protected boundaries

- **Runtime dependencies are `fitparse`, `numpy`, `pandas`, and `scipy` only** — no
  FastAPI, SQLAlchemy, httpx, or `trainhard_hub` import, no config, no ORM, and no
  external API client ([ADR 0001](../adr/2026-12-21-library-hub-boundary.md)).
- **Modules with a leading `_` are private.** Public names are re-exported from the
  package `__init__.py` files and listed in `__all__`; `tests/test_public_api.py`
  asserts the top-level ones.
- **Bin edges, `DURATIONS_S`, and `WORK_STEP_KJ` are storage contracts.**
  Changing any of them invalidates the stored curve rows and needs a backfill
  ([ADR 0003](../adr/2026-12-21-per-ride-histogram-curves.md)).
- **Curve helpers are pure functions of the rows you pass them.** Athlete scope,
  date range, and Tukey fences over history are the hub's decision, never the library's.
- **Outlier exclusion keeps one ride set across durations.** The hub removes a
  ride flagged by `outlier_rides` at every duration before aggregation, so
  exclusion alone cannot make MMP(k*t) exceed MMP(t). Fences always use the full
  history in watts, including for per-kg responses; normalization happens only
  after filtering. Watt-binned p50–p99 values are null when `per_kg=true`.
- **Power MMP is not capped:** `max_power` is the true maximum rolling mean. Per
  ride, only integer-multiple durations are guaranteed to be non-increasing
  (`MMP(k*t) <= MMP(t)`); efforts separated by rest can raise MMP at other
  durations. HR curves and p50–p99 percentile bands are still capped. Rows stored by
  earlier versions remain capped until `pixi run trainhard power-curve backfill --force`
  recomputes them.
- **No writers.** The library never encodes FIT or GPX; workout templates and
  planning live in the hub.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **Standalone four-dependency library instead of one package with extras
  ([ADR 0001](../adr/2026-12-21-library-hub-boundary.md)):** the wheel stays light,
  the dependency direction stays checkable, and `pixi run test-lib` needs no Docker.
- **Per-ride histograms instead of peaks only, or the full rolling series
  ([ADR 0003](../adr/2026-12-21-per-ride-histogram-curves.md)):** peaks alone
  cannot yield percentiles, and storing every rolling window costs many times a
  histogram to answer the same query.
- **Pure helpers instead of athlete-scoped ones:** the library knows nothing about
  an athlete or a date range, so one function serves a single ride and a season.
- **One fixed 25-duration ladder instead of a caller-chosen set:** cross-ride
  aggregation by bin summing only works against a shared ladder.
- **Gap filling per signal instead of one rule:** a dropped power sample is a
  coast, so power fills with 0 W; HR, cadence, altitude, and distance forward-fill
  and then go NaN.
- **Post-fit, band-capped terminal extension instead of forced in-search closure:**
  changing only the last bound preserves the Viterbi offset and internal bounds,
  while the existing slack band limits any regression and an exact `n_obs`
  endpoint handles ragged recordings without a phantom grid lap. Low extended
  Pearson retains the original matched fit.
