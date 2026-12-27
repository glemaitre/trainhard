# Architecture decision records

For how the repo works today, read the **Living Subsystem Maps** under
[`../architecture/`](../architecture/README.md) first — they are the primary
current-truth reference and must be updated in place when a PR changes subsystem
behavior or invariants. **When an ADR and a subsystem map disagree, the subsystem
map is current truth.**

This folder keeps only **major, cross-cutting decisions and durable engineering
memory** (security boundaries, storage formats, package contracts). Routine and
subsystem-local decisions are recorded in the maps' "Key decisions & rejected
alternatives" section, which is the more common place for them. Do not add
micro-ADRs.

One file per decision, in the short Nygard format (Context, Decision,
Consequences).

| ADR                                                                                     | Summary                                                                                                   |
| --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| [0001 · 2026-12-21: Library/hub boundary](2026-12-21-library-hub-boundary.md)              | `trainhard` stays a standalone 3-dependency library; the hub depends on it, never the reverse.              |
| [0002 · 2026-12-21: FIT blobs in Postgres](2026-12-21-fit-blobs-in-postgres.md)            | Superseded by 0009. Keep FIT/GPX bytes as one BYTEA per file; never expand per-second samples into rows.   |
| [0003 · 2026-12-21: Per-ride curve histograms](2026-12-21-per-ride-histogram-curves.md)     | Store a binned histogram per ride and duration so a range aggregates by summing bins.                      |
| [0004 · 2026-12-21: TrainingPeaks cookie → bearer](2026-12-21-trainingpeaks-cookie-to-bearer-auth.md) | Any user's browser cookie is the only long-lived TP credential; a workspace sync uses its connector's cookie. |
| [0005 · 2026-12-21: Ory OIDC and API keys](2026-12-21-ory-oidc-and-api-keys.md)            | Superseded by 0008. Hydra/Kratos for browser login, plus local argon2-hashed API keys for scripts.         |
| [0006 · 2026-12-21: Date-effective thresholds](2026-12-21-date-effective-threshold-history.md) | FTP/MAP/HRmax are a dated history; the athlete row holds only a cache of the latest event.                 |
| [0007 · 2026-12-21: Refuse unfinished migrations](2026-12-21-refuse-unfinished-migrations.md) | One stub `upgrade()` aborts the whole pending upgrade, so nothing is stamped.                            |
| [0008 · 2026-12-21: Keycloak OIDC and API keys](2026-12-21-keycloak-oidc-and-api-keys.md)   | Keycloak owns identities and tokens for browser login, plus local argon2-hashed API keys for scripts.     |
| [0009 · 2026-12-22: Activity files in S3](2026-12-22-activity-files-in-s3.md)               | Move FIT/GPX bytes to S3-compatible object storage; content-addressed keys, cleanup by `files gc`.        |

Historical production-migration notes, including the password-hash findings, are
available with `git show afd0394:docs/proposals/keycloak-migration.md`; consult
them before migrating non-dev data.

## Add an ADR

Add an ADR only for a major, cross-cutting decision or durable engineering
memory. For a subsystem-local decision or an invariant update, edit the affected
map in `../architecture/` — its fourth section is where rejected alternatives
belong.

1. Name new ADRs by date: `docs/adr/YYYY-MM-DD-<slug>.md`, with a numbered title
   `# NNNN. <Title>` (the next free number), then `Status: Accepted`, then Context,
   Decision, and Consequences. Keep it to about 10 to 40 lines. Date prefixes sort
   chronologically and avoid numbering collisions across parallel branches; the
   number is what the maps cite.
2. State the decision as the code has it, and the options you rejected and why.
   A short "Rejected:" paragraph is enough — the maps carry the longer form.
3. Add one row to the table above, and cite the ADR from the affected map(s) by
   number, linking the file: `ADR NNNN` → `../adr/YYYY-MM-DD-slug.md`.
4. Never rewrite an accepted ADR. To change a decision, update the affected map;
   if the change is itself major and cross-cutting, write a new ADR and set the old
   one's status to `Superseded by <filename>`. An amendment that leaves the
   decision intact is recorded in the status line, for example
   `Status: Accepted (amended by 0009)`.
