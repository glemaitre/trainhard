# 0007. Refuse unfinished migrations instead of stamping them

Status: Accepted

## Context

Schema changes start as generated revisions. During development it is normal to
commit one whose `upgrade()` is still `pass` or `raise NotImplementedError` — the
model is written, the DDL is not yet. Alembic's default behavior is to apply such a
revision: it runs the empty function and stamps the revision as applied. The
database then claims to be at head while missing the new column, and the failure
surfaces later as an unrelated runtime error, from a state that looks migrated.

## Decision

Detect stub revisions before applying anything.

- `upgrade_is_empty(source)` parses the `upgrade()` body and treats it as empty
  only when the single remaining statement is `pass` or `raise NotImplementedError`
  (a leading docstring is ignored).
- `empty_pending_revisions` walks the upgrade path from the current revision to
  head and collects the stubs.
- `abort_if_pending_upgrade_empty` runs from Alembic's `env.py` before
  `context.run_migrations()` and raises. The abort is all-or-nothing, so finished
  revisions earlier on the upgrade path stay unapplied too, and the stub stays
  pending.
- In `local` and `test`, the API lifespan catches `EmptyUpgradeError`, logs a
  warning naming the revisions, and **still starts** — an unfinished migration
  should not take the development server down, but it must not pretend the schema
  is current either. Other environments do not migrate at startup and refuse any
  revision mismatch instead.

Rejected alternatives: applying and stamping stubs and hoping the developer
notices (silently wrong schema, the exact failure this prevents); hard-failing the
API on a stub revision (a schema-in-progress would make the whole app unusable);
a CI-only check (the local and deployed databases are the ones that get corrupted).

## Consequences

- A pending stub is visible in `local` and `test`: a warning at startup, and every
  revision on the path still listed as pending by Alembic.
- The local/test API stays up on the old schema, but the CLI does not: `db init`,
  `sync`, the backfills, and `files migrate-to-db` fail with `EmptyUpgradeError`. That
  asymmetry is deliberate — a running API serves fewer features, while a CLI that
  half-migrated would be worse — but it surprises people, so the message names the
  offending revisions.
- The failure mode is honest but deferred — a query touching the missing column
  fails at request time. That is the intended trade against a silently stamped
  revision.
- The hub test suite skips when migrations cannot be applied, so one stub revision
  turns CI green with everything skipped. Check the skip count, not just the exit
  code.
- Anything that creates the schema must go through this path (`db init`, the
  local/test API lifespan, and commands that call `init_schema()`), or it bypasses
  the guard. Other API environments only check the revision and never create it.
