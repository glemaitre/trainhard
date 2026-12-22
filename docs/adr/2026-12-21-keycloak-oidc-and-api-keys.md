# 0008. Keycloak OIDC for the browser, API keys for scripts

Status: Accepted

## Context

[ADR 0005](2026-12-21-ory-oidc-and-api-keys.md) put sign-in on three containers:
one owned identities, one issued tokens, and a third served the pages. Three
services for one sign-in is weight a development-first product should not carry.

## Decision

- **Keycloak owns identities and issues tokens** (Authorization Code with PKCE
  `S256`); `docker/keycloak/trainhard-realm.json` is the realm definition.
- **The OIDC `sub` is the local `users.id`.** Realm import honours a supplied
  `id`, so imported users keep it (the dev user is one). A database created
  before the switch has random ids and cannot match: see the README upgrade note.
- **Every request is verified then introspected.** RS256 is pinned, `aud` must
  contain the client id, `typ` must be `Bearer`, and discovery's introspection
  endpoint decides liveness, so revocation is immediate. Missing endpoint fails
  closed.
- **Logout POSTs the refresh token** to the discovered `end_session_endpoint`
  before revoking either token, so the SSO session ends; **refresh tokens
  rotate** (`revokeRefreshToken`). Scripts keep local API keys.

Rejected: keeping the three-service stack; JWT-only validation (revocation lags
until expiry); sharing the app Postgres (a second database keeps realm data out of
the app volume, with no schema plumbing); an `idp_issuer`/`idp_subject` mapping
instead of import.

## Consequences

- One JVM service replaces three containers and starts slower: about 50 s to
  healthy, including the realm import.
- Realm import is skip-if-exists, so a realm edit needs the Keycloak volume
  removed (`docker volume rm trainhard-dev_keycloak-postgres-data`) before
  `pixi run up`.
- The realm JSON is a tracked artifact with its own release cadence.
