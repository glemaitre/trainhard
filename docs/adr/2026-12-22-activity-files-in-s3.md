# 0009. Activity files in S3-compatible object storage

Status: Accepted

## Context

Activity files (FIT/GPX) are the bulk of the local database — 80 MB of 107 MB, and
growing at about 150 KB per ride. They are already gzipped, so Postgres compression
saves nothing, and they dominate every `pg_dump`, restore and replica.

The reason is **not** request latency. Fetching the bytes from Postgres was
measured at 11–22 ms, and an S3 fetch was expected to land in the same
tens-of-milliseconds range, so the move does not trade a slow path for a fast one.
Parsing takes 0.6–3 s and is the real cost, and athlete statistics never touch the
files at all. The move is for database size and backup time.

[ADR 0002](2026-12-21-fit-blobs-in-postgres.md) reserved `storage_backend = "s3"`
and the `FitFileStorage` seam for exactly this.

## Decision

- Activity files live in an S3-compatible object store. Development uses **Silo**
  in Compose (`hub/config.local.toml` sets `[storage] backend = "s3"`); the code
  targets any S3-compatible service elsewhere, such as AWS S3 or Scaleway Object
  Storage.
- Keys are content-addressed: `activity-files/<sha256>`. Retries and re-syncs are
  idempotent, and identical bytes share one object.
- Upload before commit. A failed commit leaves an orphaned object, never a row
  pointing at nothing.
- Reads follow the row's `storage_backend`; the configured backend decides where
  new files are written. Postgres `content` stays readable for unmigrated `db` rows.
- `files gc` is the only deleter. It runs after a grace period and is a dry run by
  default, because Postgres cascades cannot reach the bucket.

Rejected: keeping BYTEA (the files dominate the database and every backup); a
filesystem-only store (unbacked-up state, diverging per-host paths); presigned
browser downloads (the API parses files server-side and needs the bytes).

## Consequences

- The database and the bucket are two sources of truth. Deletes no longer cascade
  to the bytes, and a backup has two parts that must be restored together.
- Unreferenced objects accumulate until `files gc` runs. A missing object raises
  `FileNotFoundError`, so `/track` keeps returning 410 rather than an empty track.
- A production bucket, IAM, versioning and lifecycle policy are out of scope until
  a deployment exists.
