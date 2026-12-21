# 0008. Keycloak OIDC for the browser, API keys for scripts

Status: Accepted

## Context

[ADR 0005](2026-12-21-ory-oidc-and-api-keys.md) put browser sign-in on Ory: Kratos
owned identities and passwords, Hydra issued tokens, and a third container served the
self-service pages. Three services for one sign-in is operational weight for a
development-first product, and Hydra needed `offline_access` plus an admin-API session
delete to make logout stick.

## Decision

- **Keycloak owns identities and issues tokens.** Browser login is Authorization Code
  with PKCE (`S256`). `docker/keycloak/trainhard-realm.json` declares the realm, the
  `trainhard-local` client, the audience mapper, the lifetimes, and the dev user.
- **The OIDC `sub` is the local `users.id`.** Realm import honours the supplied `id`,
  so existing users keep their id and their API keys keep working. No
  `idp_issuer`/`idp_subject` mapping.
- **Every request is verified then introspected.** RS256 is pinned, the audience must
  contain the client id, `typ` must be `Bearer`, and the discovered introspection
  endpoint decides liveness, so revocation takes effect immediately. A missing
  introspection endpoint fails closed.
- **Logout is a server-to-server POST** to the discovered `end_session_endpoint`, with
  the refresh token and Basic client auth, **before** revocation, so the SSO session
  really ends.
- **Scripts keep local API keys**; the API-key half of ADR 0005 is unchanged.

Rejected: keeping Ory (three containers and their config for one sign-in); JWT-only
validation without introspection (revocation would lag until expiry); sharing the
application Postgres with Keycloak (a second database keeps realm data out of the app
volume and needs no schema plumbing); an `idp_issuer`/`idp_subject` mapping instead of
id-preserving import (schema, migration and per-request cost for a problem the import
already avoids).

## Consequences

- One JVM service replaces three containers. It uses more memory and starts slower:
  about 50 s to healthy, including the realm import.
- Realm import is skip-if-exists, so an edited realm JSON needs the Keycloak volume
  removed (`pixi run clean`) before `up`.
- The realm JSON is a tracked artifact with its own release cadence.
