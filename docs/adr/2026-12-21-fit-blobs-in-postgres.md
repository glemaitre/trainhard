# 0002. FIT blobs in Postgres

Status: Superseded by 2026-12-22-activity-files-in-s3.md

## Context

Every synced workout brings a FIT or GPX file of a few hundred kilobytes to a few
megabytes. TrainingPeaks holds the original, but re-downloading on every read is
slow, rate-limited, and impossible once the coach's cookie expires — so the bytes
have to be kept locally.

Two shapes were on the table: store the file and parse it on demand, or expand
every recorded sample into its own row so the database can query per-second data
directly. A ride is 1–5 hours at 1 Hz, so a per-sample table adds ~10⁴–10⁵ rows
per ride for data nobody filters on.

## Decision

- One `workout_files` row per file, with the raw bytes in `content` (Postgres
  `BYTEA`, TOAST-compressed automatically).
- `storage_backend` records where the bytes live: `db` (current), `file` (legacy
  on-disk paths), `s3` (reserved, no implementation). `file_path` is kept only so
  legacy rows stay readable; `FitFileStorage.get()` falls back to disk for them.
- Ingest parses each blob once and persists **summaries**: one `rides` row,
  `ride_laps`, `ride_power_curve`, `ride_hr_curve`, and `ride_detected_laps`.
  Per-second samples are never rows.
- `/api/workouts/{id}/track` re-parses the stored blob and downsamples it
  (`max_points`, default 2000, max 10 000) to map/chart resolution.
- `FitFileStorage` is the protocol seam (`put/get/delete/exists`);
  `get_fit_storage()` is the single construction point, so an S3 backend is a
  one-file change later.

Rejected alternatives: a per-sample table (row explosion, slow writes, no query
that needs it); filesystem-only storage (unbacked-up state, lost files, diverging
per-host paths); S3 from day one (no deployment that needs it — the seam is
enough); keeping both a file and a row (two sources of truth).

## Consequences

- The database is the backup unit; `pixi run clean` destroys it and the FIT files
  with it.
- `/track` is CPU-bound per request by design, capped by `max_points`. Caching a
  downsample would be a new decision, not an obvious fix.
- Legacy rows and the `data/` directory survive until `trainhard files migrate-to-db`
  copies them in; that command runs idempotent DDL outside Alembic and must stay
  idempotent.
- Large blobs make `pg_dump` and container volumes the operational units to size.
