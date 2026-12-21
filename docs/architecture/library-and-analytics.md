# Library & Analytics

The `trainhard` package: parse FIT/GPX files and compute endurance statistics.
Standalone — installable and testable with no database, no HTTP, and no hub.

## Layout

```
trainhard/
  src/trainhard/
    __init__.py          # public re-exports + __all__ + __version__
    io/
      _activity.py       # format sniffing entry point
      _fit.py            # FIT session/laps/records, gzip, track sampling
      _gpx.py            # GPX track parsing
    analytics/
      _power_curve.py    # 1 Hz power, MMP, histograms, FTP/MAP/CP
      _hr_curve.py       # 1 Hz HR, histograms
      _pmc.py            # CTL / ATL / TSB
      _align.py          # rigid alignment + series construction
      _elastic.py        # elastic (stretchable) alignment
      _windows.py        # window summaries, altitude/distance series
  tests/                 # unit tests, no Postgres
  doc/                   # Sphinx site
  examples/              # sphinx-gallery plot_*.py
```

## Entry points

- `parse_activity_from_bytes(data)` — the only parsing entry point callers need.
  It sniffs the format (`is_fit_bytes`), accepts gzip-compressed payloads, and
  returns a `ParsedFit` (session, laps, records). GPX input yields an empty
  `laps` list. `parse_activity` is an alias of it.
- `track_from_parsed(parsed, max_points=…)` — subsamples a parsed activity into
  map/chart points plus laps, `has_gps`, and `bounds`. The hub's `/track`
  endpoint and the SDK both go through this.
- Analytics: `compute_power_curve`, `compute_hr_curve`, `compute_pmc`,
  `align_series`, `align_elastic_segments`, `summarize_windows` are re-exported
  from the package root. Everything else is imported from `trainhard.analytics`
  or `trainhard.io`.

## Invariants

- **Runtime dependencies are `fitparse`, `numpy`, and `pandas` only.** The
  library never imports FastAPI, SQLAlchemy, httpx, or `trainhard_hub`, and
  carries no config, ORM model, or external API client
  ([library/hub boundary](../adr/2026-12-21-library-hub-boundary.md)).
- **Modules with a leading `_` are private.** Public names are re-exported from
  the package `__init__.py` files and listed in `__all__`;
  `tests/test_public_api.py` asserts the top-level ones. Add a name to `__all__`
  in the same change that makes it public.
- **Curves and alignment work on 1 Hz series, never on raw records.** Missing
  seconds keep their position: forward-filled for at most `GAP_FILL_S` (5 s) and
  left NaN beyond that. The exception is the power series, which by default fills
  *every* missing second with 0 W ("no signal" is "no power" for rolling-mean
  curves) — that default is what stored power curves are computed from.
- **Bin edges and durations are a storage contract.** A power curve stores the
  full histogram of rolling means, so `DURATIONS_S` (25 values, 1 s → 4 h),
  `BIN_WIDTH_W` / `BIN_MAX_W` (10 W bins over 0–2000 W), and the HR binning are
  baked into `ride_power_curve.histogram` and `ride_hr_curve.histogram`. Changing
  them invalidates stored histograms and needs a backfill.
- **A curve point is `max_power` + histogram, and MMP is just the maximum.**
  Storing the histogram is what makes percentiles and cross-ride aggregation by
  bin summing possible ([why](../adr/2026-12-21-per-ride-histogram-curves.md)).
- **MMP monotonicity is enforced on read.** `enforce_monotonic_decreasing`
  caps a longer duration's peak at the shorter one below it, so a noisy short
  sample cannot produce an impossible curve.
- **Outlier handling is a pure function of the rows given to it.**
  `outlier_fences` and `percentiles_from_hist` know nothing about date ranges or
  athletes; the hub decides the scope. Its `/power-curve` endpoint fences over the
  athlete's whole history, gated by `MIN_RIDES_FOR_FENCE`, and drops upper
  outliers by default.
- **Threshold estimation is opt-in statistics, not a prescription.**
  `compute_ftp`, `compute_map`, and the CP fits return estimates with their fit
  window (`fit_min_s`, `fit_max_s`); the athlete's *used* FTP/MAP live in the hub
  as threshold events.
- **No writers.** The library does not encode FIT or GPX. Workout templates and
  planning live in the hub.

## Commands

- `pixi run test-lib` — `pytest tests` with coverage, run from `trainhard/`.
  Must pass without Docker Compose. `--doctest-modules` is configured, but the task
  points pytest at `tests/` only, so docstring examples under `src/` are *not*
  collected — put a runnable check in `trainhard/tests/` instead.
- `pixi run docs` — Sphinx HTML into `trainhard/doc/_build/html`.

## How to add an analytic

1. Implement it in `analytics/_<name>.py`, taking 1 Hz series or `ParsedFit`
   rather than raw records.
2. Export it from `analytics/__init__.py`, and from the package root only if it
   belongs in the top-level surface.
3. Use numpydoc (`Parameters`, `Returns`, `Examples`) and add a
   `trainhard/tests/` unit test.
4. If it is interesting to a reader, add or extend an `examples/plot_*.py`
   gallery script rather than a prose-only page.
5. Add any new term to the [lexicon](../lexicon.md).

## Traps

- `parsed.laps` is empty for GPX. Never index it without checking.
- `parse_activity_from_bytes` also accepts GPX from Strava exports, so do not
  assume power fields exist; every power/HR code path starts with
  `has_power_data` / `has_hr_data`.
- `trainhard/AGENTS.md` is loaded by agents working inside `trainhard/`; it
  repeats the boundary rules in short form. Keep the two consistent.
- The hub re-parses the stored blob on every `/track` call. Recomputing a
  1 Hz series inside a request is intentional, but do not add a second
  full-file parse per request.
