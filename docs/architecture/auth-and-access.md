# Auth & Access

Two credentials (OIDC cookies and API keys), two roles (coach, athlete), and one
authorization rule ("owner or linked coach"). The hub stores no passwords of its
own and sends no mail of its own — Kratos owns both.

## Identity provider

Ory Hydra is the OAuth2/OIDC provider; Ory Kratos owns identities and passwords,
with `kratos-selfservice-ui-node` serving the login pages. The whole stack is
part of the dev Compose stack — see `pixi run up` and `docker/docker-compose.ory.yml`
for its ports and versions.

- `infrastructure/oidc/configuration.py` fetches and caches the discovery document
  and rewrites public URLs to `idp_internal_base_url` so the API can reach Hydra
  from inside Docker while the browser keeps using `base_url`.
- `infrastructure/oidc/idp_service.py` does the authorization URL, code exchange
  (HTTP Basic with the client credentials), refresh, revocation, token
  introspection, and Kratos session deletion.
- The `sub` claim **is** the local `users.id` (a UUID). `provision_user_from_oidc`
  creates the row on first login and enforces email uniqueness, raising rather
  than merging two identities.

Flow: `GET /api/auth/login` returns a redirect (or the URL as JSON) →
Hydra → `GET /api/auth/callback`, which consumes the single-use
`auth_oauth_states` row, provisions the user, accepts a carried invitation if
there is one, sets the cookies, and redirects to a validated in-app success URI.

See [Ory OIDC and API keys](../adr/2026-12-21-ory-oidc-and-api-keys.md).

## Getting a user id out of a request

`infrastructure/auth/token_handlers.py` — `resolve_request_user_id`, in order:

1. `X-API-Key` header → `verify_api_key`.
2. `Authorization: Bearer` that *looks like* an API key (one `:`, base64
   user part, no `.`) → `verify_api_key`.
3. Any other Bearer token → `decode_oidc_token`.
4. `access_token` cookie → `decode_oidc_token`.

**The first credential present decides, with no fallback.** A bad `X-API-Key`
fails the request even when a valid session cookie is also present.

`decode_oidc_token` verifies the signature against Hydra's JWKS (client cached
per URI), checks the issuer, deliberately does **not** verify the audience, and
then introspects the token through Hydra's admin API so a revoked or expired
token fails even if its signature is fine. Failure is always the same
`UnauthorizedError("Could not validate credentials")` — do not leak which check
failed.

`verify_api_key` tries the caller's non-revoked, non-expired keys with argon2
verification and stamps `last_used_at` on success.

## API keys

`domain/identity/api_keys.py`. Format: `base64(uuid):base64(64 random bytes)`.
Only the argon2 hash of the secret is stored; the cleartext is returned exactly
once at creation. Management is `/api/users/me/api-keys` (list, create, revoke),
and the SDK and scripts send the key as `X-API-Key`.

An expired key is skipped during verification, and `expires_at` must be in the
future when set. Revoking is a soft delete (`revoked_at`).

## Roles and authorization

Roles are two booleans on `users` (`is_coach`, `is_athlete`), chosen on the
profile page; there is no role table.

- `accessible_athlete_ids` = owned workspace (if any) ∪ linked coach workspaces.
- `require_athlete_access(session, athlete_id, user)` is the single gate: owner,
  or a `coach_athletes` link. Everything activity-related goes through it —
  routers use the `_require_workout_access` helper, which resolves the workout
  and then defers to it.
- `coach_can_manage_workspace` additionally allows any coach to manage an
  *unclaimed* workspace (`owner_user_id is None`), which is how a coach claims an
  athlete they synced from TrainingPeaks.
- Requests are scoped to what the user may see; there is no admin role and no
  cross-workspace read.

## Invitations

`domain/invitations/service.py`. `invitations.token_hash` stores the SHA-256 of a
`secrets.token_urlsafe(32)` token; the raw token is shown once from the API/CLI.
Two kinds:

- `athlete_invites_coach` — accepting adds a `coach_athletes` link and sets
  `is_coach`.
- `coach_invites_athlete` — accepting claims the workspace as owner and sets
  `is_athlete`. Refuses when the workspace already has another owner, or when the
  invitee already owns a different workspace.

An invited `invitee_email` is enforced on acceptance, and expiry is checked.
**There is no SMTP**: the accept URL is printed/copied by hand and pasted to the
invitee.

## Secrets at rest

`infrastructure/crypto.py` is Fernet only (`encrypt` / `decrypt`, with
`SecretCryptoError` on a bad key or token). It protects the TrainingPeaks coach
cookie (`users.tp_cookie_encrypted`) and the Polar access token
(`athletes.polar_access_token_encrypted`). The key comes from
`[encryption].key` / `TRAINHARD__ENCRYPTION__KEY`, and
`Settings.require_secret_key()` fails loudly with the generation command when it
is missing.

## Traps

- Cookies are `HttpOnly`; the SPA never reads the token. Browser calls must send
  `credentials: "include"` against the API origin, and CORS must keep
  `allow_credentials = true` with explicit origins (never `*`).
- **An empty `idp.admin_url` disables introspection** and `token_is_active`
  returns `True` unconditionally — revocations then stop taking effect until the
  token expires. Keep `admin_url` set outside throwaway setups.
- Introspection and discovery fail **closed on token checks but open on
  transport**: an unreachable Hydra during discovery raises out of
  `fetch_oidc_config` as a 500, not a 401. Do not "fix" that by returning an
  unauthenticated user.
- The SPA never calls `/api/auth/token/refresh`: on any 401 the fetch wrapper logs
  the user out and sends them to the landing page. Refresh only helps clients that
  call it explicitly.
- Logout revokes both tokens **and** deletes the Kratos session. Revoking tokens
  alone leaves the Kratos session alive, and the next authorization request
  silently mints new tokens without asking for credentials.
- `pop_oauth_state` is single-use and expiring. A replayed or stale `state` must
  stay a 400, not a fallback to "no state".
- The OIDC discovery/JWKS caches are process-global; tests that change IDP
  settings must clear them and the settings cache.
- `users.email` comes from the IDP and is deliberately not re-validated on read
  (dev setups use `.local`). Do not add stricter validation that turns a valid
  stored row into a 500.
