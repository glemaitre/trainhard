# Migrating authentication from Ory to Keycloak

Status: **proposed, not started.** The migration is gated on a proof of concept (see Phase 1).

## Context

Authentication currently runs on two Ory services plus a third container for their UI:

| Service | Role |
| --- | --- |
| `kratos` | identities, passwords, self-service flows |
| `hydra` | OAuth2/OIDC provider issuing tokens |
| `kratos-ui` | self-service UI for registration, login, recovery |

Keycloak can replace all three with a single server that owns identities *and* issues tokens,
and it ships its own login, account and admin consoles.

### Why

- One identity server instead of three containers plus migration and setup jobs.
- Built-in registration, recovery, email verification, MFA/passkeys, identity brokering.
- Standard discovery, token, userinfo, JWKS, introspection, revocation and logout endpoints.
- Active ecosystem (CNCF incubating project).

### Tradeoffs

- JVM service: more memory and slower startup than the Ory containers.
- More features than this application needs, and realm/client config becomes a tracked artifact.
- Existing tokens and identities cannot be copied over trivially.
- Keycloak releases carry breaking changes that need reading (see "Keycloak-specific traps").

### Scope

Keycloak owns **authentication only**. Coach/athlete roles, workspaces, invitations, API keys,
TrainingPeaks credentials and Polar connections stay in the application database.

This migration targets a **development environment with no production users**, so accounts can be
recreated. If real users ever exist, see "If production data appears".

## Current integration

The application already speaks mostly standard OIDC, which keeps this migration small:

- Discovery + JWKS cache: `hub/src/trainhard_hub/infrastructure/oidc/configuration.py`
- Code exchange, refresh, revoke, userinfo, introspection, session deletion:
  `hub/src/trainhard_hub/infrastructure/oidc/idp_service.py`
- Token validation and request auth:
  `hub/src/trainhard_hub/infrastructure/auth/token_handlers.py`
- Login, callback, refresh, logout: `hub/src/trainhard_hub/interfaces/http/routers/auth.py`
- Public/internal URL split already exists (`base_url` / `internal_base_url`).

The Vue app talks to provider-neutral `/api/auth/*` endpoints, so it barely changes.

## Key design decisions

These were established by reviewing the code against Keycloak's documentation and source. Each one
is a place where the obvious approach is wrong.

### 1. Keep `sub` equal to `users.id`

The IdP subject is the application primary key end to end:

- provisioning inserts `User(id=user_id)` (`domain/identity/service.py`)
- every request resolves the user by `uuid.UUID(payload["sub"])` (`auth/token_handlers.py`)
- the API key *secret itself* embeds `users.id` (`domain/identity/api_keys.py`)

So importing users must preserve their ids. Keycloak's realm import does exactly that:
`DefaultExportImportManager.createUser` calls `addUser(newRealm, userRep.getId(), …)`. The Admin REST
`POST /admin/realms/{r}/users` does **not** honour a supplied id, so use realm import, not the API.

Do not introduce an `idp_issuer`/`idp_subject` mapping. It is a larger change (schema, migration,
per-request lookup, logout mapping) that solves a problem the id-preserving import already avoids.
Revisit only if a second identity provider is ever needed.

### 2. The audience mapper must include the introspecting client

Since Keycloak 26.6.2 the introspection endpoint returns `{"active": false}` unless the
**authenticated client** is in the token's `aud` claim (breaking change in the upgrading guide;
enforced in `AccessTokenIntrospectionProvider.verifyAudience`). The introspecting client here is the
application client itself, so the realm needs an Audience mapper whose *Included Client Audience* is
that client. A separate `trainhard-api` audience would break every authenticated request.

### 3. Match Hydra's session lifetimes, or users get logged out every 5 minutes

The UI never calls `/api/auth/token/refresh`; any 401 calls `logout()` and redirects
(`ui/src/lib/auth.ts`). Hydra's 1h access token TTL currently hides this. Keycloak defaults to a
5-minute access token, so the realm must set `accessTokenLifespan` to 3600 and SSO idle/max to at
least 24h to preserve today's behaviour.

### 4. Drop `offline_access`

Hydra needed it for refresh tokens; Keycloak issues refresh tokens without it. Keeping it is
actively harmful: with an offline token, a logout POST ends only the *offline* session
(`LogoutEndpoint.logoutToken` branches on `TOKEN_TYPE_OFFLINE`), leaving the browser SSO session
alive so silent re-authentication still works and logout is defeated.

### 5. Logout is a server-side POST, not a browser redirect

Today logout revokes tokens then deletes Kratos sessions so the IdP cannot silently re-issue
(`routers/auth.py`). The Keycloak equivalent is a server-to-server `POST` to
`end_session_endpoint` with the refresh token and Basic client auth. No ID-token cookie, no Vue
change, and no `manage-users` service account are required.

Order matters: the logout POST must run **before** token revocation, or the refresh token fails
verification.

### 6. Harden token validation

`jwt.decode` currently passes `options={"verify_aud": False}` and accepts whatever algorithms
discovery advertises. Pin the algorithm, verify the audience, and require `typ == "Bearer"` so a
Keycloak ID token (same issuer, `aud` = client) cannot be presented as a bearer token.

### 7. Introspection stays, but must fail closed

Local-only JWT validation would leave revoked or logged-out tokens valid for the token TTL, and
existing tests assert revoked tokens are rejected. Keep introspection, read the endpoint from
discovery, and authenticate as the confidential client. `token_is_active` currently returns `True`
when `admin_url` is empty — that fail-open must become fail-closed.

### 8. Keycloak-specific traps

- `prompt=create` is the replacement for Ory's `prompt=registration` (requires realm registration
  enabled).
- Realm import is **skip-if-exists**, so edits to the realm JSON do not apply to an existing volume.
  Either document `pixi run clean` or adopt an idempotent tool.
- Keycloak advertises many signing algorithms; pin them.
- The Keycloak image has no `curl`/`wget`, so healthchecks need `KC_HEALTH_ENABLED=true` and a bash
  `/dev/tcp` probe on the management port.
- Access tokens carry `realm_access`/`resource_access` by default; measure cookie size.
- Use the full public URL for `hostname`, plus `hostname-backchannel-dynamic=true` so in-Docker
  discovery still works.

## Phased plan

### Phase 1 — Proof of concept alongside Ory

No application code changes. Add Keycloak next to the existing stack and verify it by hand.

- `docker/docker-compose.keycloak.yml`: pinned Keycloak image, `start-dev --import-realm`,
  `KC_HOSTNAME` as a full URL, `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, `KC_HEALTH_ENABLED=true`,
  its own database, SMTP pointed at the existing `mail` service.
- `docker/keycloak/trainhard-realm.json`: realm, client, audience mapper, token/session lifetimes,
  SMTP, registration settings, and a dev user with a fixed id.

Verify: discovery issuer from both public and internal hostnames; login, callback and provisioning;
`prompt=create`; introspection active, then inactive after logout and for a disabled user; the logout
POST ending the SSO session; cookie sizes; memory and startup time.

**Go/no-go decision for the rest of the plan.**

### Phase 2 — Backend switch

- `infrastructure/oidc/configuration.py`: add `introspection_endpoint`; rewrite
  `introspection_endpoint` and `end_session_endpoint` for the internal URL.
- `infrastructure/oidc/idp_service.py`: `prompt=create`; client-authenticated introspection that
  fails closed; replace `delete_user_sessions` with an end-session POST.
- `routers/auth.py`: call the end-session POST before revoking tokens.
- `infrastructure/auth/token_handlers.py`: verify audience, pin algorithms, require bearer type.
- `common/config.py` + `hub/config.local.toml` + `hub/config.sample.toml`: drop the Ory admin URLs,
  drop `offline_access`, point `base_url` at the realm.
- Tests: update the introspection fakes (they assert the Hydra admin path and take no `headers`),
  the logout test (it patches `delete_user_sessions`), and add coverage for `prompt=create`,
  audience rejection and non-bearer rejection.

### Phase 3 — Dev stack, docs and CI

- `docker/scripts/up.sh`: new service list, no setup jobs (realm import replaces them), new banner.
- `pixi.toml`: compose file list across tasks; drop `ory-prepare`.
- Replace the Ory smoke test with a Keycloak discovery/issuer test; rename the `ory` marker.
- Docs: `README.md`, `hub/AGENTS.md`, and the stale Ory copy in `ui/src/views/LandingView.vue`.
- `.gitignore`: drop the Ory dev-user entry.
- `.github/workflows/tests.yaml`: confirm the `pixi run up` wait timeout still fits a JVM start.

### Phase 4 — Decommission Ory

Delete `docker/docker-compose.ory.yml` and `docker/ory/`, and drop the Ory volume reference. Keep the
Kratos database until the change has soaked.

### Phase 5 — Hardening (separate PRs, after cutover)

- PKCE. Needs a verifier column on `auth_oauth_states`, so it is a schema change, not a one-liner.
- Refresh-then-retry on 401 in the UI, which would allow a shorter access token TTL.

## If production data appears

The plan above assumes accounts can be recreated. With real users, add a migration phase before
Phase 4:

1. Back up the application and identity databases.
2. Freeze registration.
3. Export identities and generate an import file with `"id"` set to the existing user id.
4. Verify user counts match, a sample of users has `sub == users.id`, and existing API keys,
   workspaces, coach links, TP cookies and Polar connections still work.
5. Flip the config; everyone re-logs in once.
6. Soak with Ory read-only. Rollback is flipping the config back — but users who registered during
   the soak exist only in Keycloak.

Password handling: the Kratos default hasher is **bcrypt** (the config schema default;
`docker/ory/kratos.yml` sets Argon2 parameters but never `hashers.algorithm`). Keycloak's built-in
providers are believed to be PBKDF2 and Argon2 only, so unless a bcrypt hash provider is installed,
plan on a forced password reset. Verify the provider list before relying on hash import.

## Open questions

- Whether `authorization_endpoint` stays on the public hostname under
  `hostname-backchannel-dynamic=true` when discovery is fetched internally. Check with
  `hostname-debug`.
- Whether Keycloak's default user profile requires `firstName`/`lastName` at registration; the Ory
  identity schema requires only `email`.
- Whether partial import preserves supplied ids the way full realm import does.
- Whether realm import supports environment placeholders for secrets.
- Long-term status of the refresh-token logout POST: Keycloak's source calls it the legacy endpoint.
  If it is removed, the fallback is RP-initiated logout with `id_token_hint`, which does need an
  ID-token cookie and a UI redirect.
- `email_verified` is not checked today, yet email-bound invitations authorize on email equality.
  Enabling verification in Keycloak would close a pre-existing gap, but is a behaviour change.
