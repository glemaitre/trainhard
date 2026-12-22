# Proposals

Not-yet-accepted plans for work larger than one PR: a migration, a new subsystem,
or a change that would supersede an accepted ADR.

These files are **not current truth**. The [subsystem maps](../architecture/README.md)
and the [ADRs](../adr/README.md) describe how the repo works today; a proposal
describes work that has not been done. When a proposal is accepted and
implemented, fold its outcome into the affected map — and add or supersede an ADR
when the decision is major and cross-cutting — then delete the proposal file.

| Proposal                                                        | Status                                          |
| --------------------------------------------------------------- | ----------------------------------------------- |
| [Keycloak identity provider](keycloak-migration.md)              | Phases 1-3 landed; Phase 4 (decommission Ory) pending |
| [Keycloak proof of concept](keycloak-poc.md)                     | Spike result; the gate for the migration         |
