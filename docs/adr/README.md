# Architecture decision records

For how the repo works today, read the **Living Subsystem Maps** under
[`../architecture/`](../architecture/README.md) first — they are the primary
current-truth reference and must be updated in place when a PR changes subsystem
behavior or invariants. **When an ADR and a subsystem map disagree, the
subsystem map is current truth.**

This folder keeps only **major, cross-cutting decisions and durable engineering
memory** (security boundaries, storage formats, package contracts). Do not add
micro-ADRs for routine changes; update the relevant subsystem map instead.

One file per decision, in the short Nygard format (Context, Decision,
Consequences).

| ADR                                                                                | Summary                                                                                     |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| [2026-12-21: Library/hub boundary](2026-12-21-library-hub-boundary.md)              | `trainhard` stays a standalone 3-dependency library; the hub depends on it, never the reverse. |
| [2026-12-21: FIT blobs in Postgres](2026-12-21-fit-blobs-in-postgres.md)            | Keep FIT/GPX bytes as one BYTEA per file; never expand per-second samples into rows.         |
| [2026-12-21: Per-ride curve histograms](2026-12-21-per-ride-histogram-curves.md)     | Store a binned histogram per ride and duration so ranges aggregate by summing bins.          |
| [2026-12-21: TrainingPeaks cookie → bearer](2026-12-21-trainingpeaks-cookie-to-bearer-auth.md) | The coach's browser cookie is the only long-lived TP credential; exchange it for a short-lived token. |
| [2026-12-21: Ory OIDC and API keys](2026-12-21-ory-oidc-and-api-keys.md)            | Hydra/Kratos for browser login, plus local argon2-hashed API keys for scripts.               |
| [2026-12-21: Date-effective thresholds](2026-12-21-date-effective-threshold-history.md) | FTP/MAP/HRmax are an append-only event history; the athlete row holds only a cache.        |
| [2026-12-21: Refuse unfinished migrations](2026-12-21-refuse-unfinished-migrations.md) | One stub `upgrade()` aborts the whole pending upgrade, so nothing is stamped.              |

## Add an ADR

Add an ADR only for a major, cross-cutting decision or durable engineering
memory. For subsystem-local behavior or invariant updates, edit the relevant map
in `../architecture/` instead.

1. Name new ADRs by date: `docs/adr/YYYY-MM-DD-<slug>.md`, with `# <Title>`,
   `Status: Accepted`, then Context, Decision, and Consequences. Keep it to about
   10 to 40 lines. Date prefixes sort chronologically and avoid numbering
   collisions across parallel branches.
2. State the decision as the code has it, and the options you rejected and why.
3. Add one row to the table above and update the affected subsystem map(s).
4. Never rewrite an accepted ADR. To change a decision, update the affected map;
   if the change is itself major and cross-cutting, write a new ADR and set the
   old one's status to `Superseded by <filename>`.
