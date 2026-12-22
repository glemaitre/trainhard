# Keycloak identity provider

Status: **Accepted.** Phases 1-3 landed (PR #17, #20, #21, and the dev-stack PR):
Keycloak is the default dev stack. Phase 4 (decommission Ory) is the next ticket.

Replaced the Ory stack that [Auth & Access](../architecture/auth-and-access.md)
described, and superseded [ADR 0005](../adr/2026-12-21-ory-oidc-and-api-keys.md)
with [ADR 0008](../adr/2026-12-21-keycloak-oidc-and-api-keys.md). Read that map
first; this file records only what changed and what is easy to get wrong.

## Context

Login today needs three containers: Kratos (identities and passwords), Hydra
(OAuth2/OIDC tokens), and `kratos-selfservice-ui-node` (the pages). Keycloak is one
server that owns identities *and* issues tokens, and ships its own login, account
and admin consoles.

Value is operational: fewer moving parts, plus built-in registration, recovery,
email verification and MFA. The application already speaks mostly standard OIDC, so
the integration work is small.

Costs: a JVM service uses more memory and starts slower, and realm and client
configuration becomes another tracked artifact whose releases carry breaking
changes that must be read.

## Scope

Keycloak owns **authentication only**. Coach and athlete roles, workspaces,
invitations, API keys, TrainingPeaks credentials and Polar connections all stay in
the application database.

This targets a **development environment with no production users**, so accounts can
be recreated freely. Real users change the plan — see "If production data appears".

## Design decisions

Each of these was checked against the code, Keycloak's documentation, and
Keycloak's source. Several are places where the obvious approach is wrong.

1. **Keep `sub` equal to `users.id`.** The OIDC subject is the application primary
   key end to end, and the API key secret itself embeds the user id
   (`domain/identity/api_keys.py`), so recreating users would invalidate every
   issued key. Import users with their existing ids: realm import honours a
   supplied `id` (`DefaultExportImportManager.createUser`), the Admin REST
   `POST /admin/realms/{r}/users` does not. Do **not** add an
   `idp_issuer`/`idp_subject` mapping — it is a larger change (schema, migration,
   per-request lookup, logout mapping) that solves a problem the id-preserving
   import already avoids. Revisit only if a second identity provider appears.

2. **The audience mapper must include the introspecting client.** Since Keycloak
   26.6.2 the introspection endpoint returns `{"active": false}` unless the
   authenticated client is in the token's `aud`. The introspecting client here is
   the application client itself, so the realm needs an Audience mapper whose
   *Included Client Audience* is that client. A separate `trainhard-api` audience
   would 401 every authenticated request.

3. **Match Hydra's session lifetimes.** The UI refreshes an expired access token on
   401 (`ui/src/lib/auth.ts`), so Keycloak's 5-minute default no longer logs users
   out constantly within one tab. Keep `accessTokenLifespan` at 3600 and SSO idle
   and max at at least 24h for behavioural parity with Hydra; a shorter TTL needs
   the cross-tab race in [`docs/README.md`](../README.md) solved first.

4. **Drop `offline_access`.** Hydra needed it for refresh tokens; Keycloak does
   not, and this realm does not offer it, so requesting it fails login with
   `error=invalid_scope`. The real reason to drop it is lifetime, not logout: an
   offline refresh token outlives the SSO session (`offlineSessionIdleTimeout`,
   30 days), so a session ended elsewhere (account console, admin, SSO expiry) does
   not end the app's cookie. The earlier claim that an offline-token logout ends
   only the offline session is wrong: `AuthenticationManager` removes the online
   user session too, and a fresh `offline_access` login can have no online session
   at all (PR #17 review, F1).

5. **Logout stays a server-side POST.** Today logout revokes tokens and deletes the
   Kratos session. The Keycloak equivalent is a server-to-server POST to
   `end_session_endpoint` with the refresh token and Basic client auth — no
   ID-token cookie, no UI change, and no `manage-users` service account. It must run
   **before** token revocation, but not because revocation breaks it: revoking first
   makes the later logout a **silent 204** that leaves the SSO session alive when it
   has another client (for example the account console). Ordering is about the
   session really ending, so tests must assert the session ended, not that the call
   returned success. The POST needs the `refresh_token` cookie: without it nothing
   ends the SSO session, since there is no service account and no `id_token_hint`.
   Decision: the automatic 401 logout ends the session too. After the UI refresh
   change, `fetchAuthed` reaches logout only when the refresh token itself is
   rejected or the retried request is still refused. That normally means the session
   is gone, and the old guard keyed off decoding the access token and so skipped the
   end exactly when that token had expired; but a provider outage can also refuse a
   request while the session is still valid, and then the automatic logout ends a
   live session ([known limit](../README.md)).

6. **Token validation is mandatory, not hardening.** Pin RS256, verify the audience
   against the client id, and require `typ == "Bearer"`. The `typ` check is what
   rejects an ID token presented as a bearer: it carries the realm issuer with
   `aud` = client id and introspects as active. The algorithm pin is defence in
   depth rather than the thing that rejects the refresh token — a real refresh token
   has an unknown `kid`, so the JWKS lookup fails first, and its `aud` and `typ`
   reject it too; the pin keeps PyJWT from trying HMAC with an RSA key, which would
   otherwise be a 500.

7. **Introspection stays, and must fail closed.** Local-only JWT validation would
   leave revoked or logged-out tokens valid until expiry, and
   `hub/tests/infrastructure/oidc/test_idp_service.py` asserts revoked tokens are
   rejected. Keep introspection, take the endpoint from discovery, and authenticate
   as the confidential client. `token_is_active` must fail closed when discovery has
   no `introspection_endpoint`; it returned `True` before, which accepted any
   correctly signed token. Introspection answers for more than access tokens — it
   reports the ID token and the refresh token as active too — so it cannot be the
   only check. Disable is not a session kill either: re-enabling a user makes their
   old, unexpired tokens active again.

### Keycloak-specific traps

- `prompt=create` replaces Ory's `prompt=registration`, and requires realm
  registration to be enabled.
- Realm import is **skip-if-exists**, so edits to the realm JSON do not apply to an
  existing volume. Document or script the reset.
- The Keycloak image has no `curl`/`wget`; healthchecks need `KC_HEALTH_ENABLED=true`
  and a bash `/dev/tcp` probe on the management port.
- Use a full public URL for `hostname`, plus `hostname-backchannel-dynamic=true`, so
  in-container discovery still works.
- Access tokens carry `realm_access`/`resource_access` by default; measure cookie
  size.

## Phases

### 1. Proof of concept alongside Ory — the gate

No application changes. Add `docker/docker-compose.keycloak.yml` (pinned image,
`start-dev --import-realm`, its own database, SMTP pointed at the existing `mail`
service) and `docker/keycloak/trainhard-realm.json` (realm, client, audience mapper,
lifetimes, registration, a dev user with a fixed id). Point a local
`hub/config.toml` at it and verify by hand:

- discovery `issuer` from both the public and the internal hostname
- login, callback and provisioning end to end
- `prompt=create`
- introspection active, then inactive after logout and for a disabled user
- the logout POST ending the SSO session
- realm import preserving a supplied user `id`
- cookie size, container memory and startup time

**Go/no-go for the rest of this proposal.**

### 2. Backend switch

- `infrastructure/oidc/configuration.py`: add `introspection_endpoint`; rewrite it
  and `end_session_endpoint` for the internal URL.
- `infrastructure/oidc/idp_service.py`: `prompt=create`; client-authenticated
  introspection that fails closed; replace `delete_user_sessions` with the
  end-session POST.
- `interfaces/http/routers/auth.py`: end-session POST before revocation.
- `infrastructure/auth/token_handlers.py`: audience, algorithms, bearer type.
- `common/config.py`, `hub/config.local.toml`, `hub/config.sample.toml`: drop the Ory
  admin URLs and `offline_access`; point `base_url` at the realm.
- Tests: `test_idp_service.py` fakes assert the Hydra admin path and take no
  `headers`; `test_auth.py` patches `delete_user_sessions`. Add coverage for
  `prompt=create`, audience rejection and non-bearer rejection.
- Interim: every config default now points at the Keycloak realm, but `pixi run up`
  still starts only Ory, so local login through the documented dev stack is broken
  until Phase 3. Run `docker compose -f docker/docker-compose.keycloak.yml up -d
  --wait` (its own DB on `:5436`, realm on `:9090`) alongside the dev stack. Phase 3
  folds that stack into `pixi run up`; a checkout still running the standalone
  `trainhard-keycloak` project must remove it first, because it binds the same ports
  (`docker compose -p trainhard-keycloak -f docker/docker-compose.keycloak.yml down
  -v`).

### 3. Dev stack, docs and CI (done)

- `docker/scripts/up.sh`: new service list, no setup jobs (realm import replaces
  them), new banner.
- `pixi.toml`: compose file list across the tasks; drop `ory-prepare`.
- Replace the Ory smoke test with a Keycloak discovery/issuer test and rename the
  `ory` marker.
- Docs: `README.md`, `hub/AGENTS.md`, `docs/README.md` (Ory appears in the layout,
  commands, tests and known-limits sections), and the stale Ory copy in
  `ui/src/views/LandingView.vue`.
- `.gitignore`: drop the Ory dev-user entry.
- `.github/workflows/tests.yaml`: confirm the `pixi run up` wait still fits a JVM
  start plus realm import.

### 4. Decommission Ory

Delete `docker/docker-compose.ory.yml` and `docker/ory/`, and drop the Ory volume
reference. Keep the Kratos database until the change has soaked.

### 5. Hardening (done)

- PKCE (#21). The verifier lives on the `auth_oauth_states` row and is replayed at
  the token endpoint.
- Refresh-then-retry on 401 in the UI (#15).

## Documentation obligations

When this lands, the same PRs must:

- rewrite the login, logout, introspection and invariant sections of
  [Auth & Access](../architecture/auth-and-access.md);
- write a new ADR for the identity provider and set
  [ADR 0005](../adr/2026-12-21-ory-oidc-and-api-keys.md) to `Superseded by …`;
- update the Ory references in [docs/README.md](../README.md), `README.md`,
  `hub/AGENTS.md` and `docker/` descriptions;
- delete this proposal.

## If production data appears

This proposal assumes accounts can be recreated. With real users, add a phase before
decommissioning:

1. Back up the application and identity databases.
2. Freeze registration.
3. Export identities and generate an import file with `"id"` set to the existing
   user id.
4. Verify user counts match, a sample of users has `sub == users.id`, and existing
   API keys, workspaces, coach links, TP cookies and Polar connections still work.
5. Flip the config; everyone re-logs in once.
6. Soak with Ory read-only. Rollback is flipping the config back — but users who
   registered during the soak exist only in Keycloak.

Passwords: the Kratos default hasher is **bcrypt** (the config schema default;
`docker/ory/kratos.yml` sets Argon2 parameters but never `hashers.algorithm`).
Keycloak's built-in providers are believed to be PBKDF2 and Argon2 only, so unless a
bcrypt hash provider is installed, plan on a forced password reset. Verify the
provider list before relying on hash import.

## Open questions

- Whether `authorization_endpoint` stays on the public hostname under
  `hostname-backchannel-dynamic=true` when discovery is fetched internally. Check
  with `hostname-debug`.
- Answered: Keycloak's default user profile requires `firstName`/`lastName` for
  role `user`. Phase 2 sets `registrationEmailAsUsername` and accepts the extra
  fields, rather than copying Keycloak's default profile into the realm JSON and
  keeping it in sync.
- Whether partial import preserves supplied ids the way full realm import does.
- Whether realm import supports environment placeholders for secrets.
- Long-term status of the refresh-token logout POST: Keycloak's source calls it the
  legacy endpoint. If it is removed, the fallback is RP-initiated logout with
  `id_token_hint`, which does need an ID-token cookie and a UI redirect.
- `email_verified` is not checked today, yet email-bound invitations authorize on
  email equality ([Auth & Access](../architecture/auth-and-access.md)). Enabling
  verification in Keycloak would close a pre-existing gap, but is a behaviour change.
