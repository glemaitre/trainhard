# Auth & Access

Two credentials (OIDC cookies for the browser, API keys for scripts), two roles
(coach and athlete, as booleans), and one authorization rule ("owner or linked
coach"). The hub stores no passwords and sends no mail of its own — Kratos owns both.

## Owns

- **`infrastructure/oidc/configuration.py`:** the discovery document and JWKS
  cache, and the rewrite from `idp.base_url` (browser) to
  `idp_internal_base_url` (in-container).
- **`infrastructure/oidc/idp_service.py`:** `get_authorization_url`,
  `exchange_code_for_token`, `refresh_access_token`, `revoke_token`,
  `token_is_active` (Hydra admin introspection), `delete_user_sessions` (Kratos
  admin), `fetch_user_info`.
- **`infrastructure/auth/token_handlers.py`:** `resolve_request_user_id`,
  `looks_like_api_key`, `bearer_token`, `presented_credential`,
  `decode_oidc_token`, `verify_api_key`.
- **`domain/identity/service.py`:** `provision_user_from_oidc`,
  `create_user_with_roles`, `create_workspace`, `user_summary`,
  `accessible_athlete_ids`, `require_athlete_access`,
  `coach_can_manage_workspace`, `resolve_tp_cookie`.
- **`domain/identity/api_keys.py`:** `generate_api_key`, `create_api_key`,
  `list_api_keys`, `revoke_api_key`.
- **`domain/invitations/service.py`:** `create_invitation` (`generate_invite_token`,
  `hash_invite_token`) and `accept_invitation`.
- **`infrastructure/crypto.py`:** `encrypt` / `decrypt` (Fernet) and
  `SecretCryptoError`.
- **`interfaces/http/routers/{auth,users,api_keys,invitations}.py`:** the
  `/api/auth/*` login flow, `/api/users/me*`, `/api/users/me/api-keys`, and
  `/api/invitations*`.

## How it works today

1. **Login** is Authorization Code against Ory Hydra (Kratos owns the identity and
   password, `kratos-selfservice-ui-node` serves the pages). `GET /api/auth/login`
   returns a redirect (or the URL as JSON), and `GET /api/auth/callback` consumes
   the single-use `auth_oauth_states` row, provisions the user, accepts a carried
   invitation if there is one, sets the cookies, and redirects to a validated
   in-app URI ([ADR 0005](../adr/2026-12-21-ory-oidc-and-api-keys.md)).
2. **The OIDC `sub` is the local `users.id`** (a UUID). `provision_user_from_oidc`
   creates the row on first login and enforces email uniqueness by raising rather
   than merging two identities.
3. **Credential resolution is ordered and exclusive:** `X-API-Key`, then a Bearer
   token that *looks like* an API key (one `:`, base64 user part, no `.`), then any
   other Bearer token as OIDC, then the `access_token` cookie. The first one present
   decides — a bad `X-API-Key` fails the request even when a valid cookie is also sent.
4. **OIDC tokens are verified then introspected.** `decode_oidc_token` checks the
   signature against Hydra's JWKS, checks the issuer, deliberately does not verify
   the audience, and then asks Hydra's admin API whether the token is still active,
   so revocation takes effect immediately. Every failure is the same
   `UnauthorizedError("Could not validate credentials")`.
5. **API keys** are `base64(uuid):base64(64 random bytes)`; only an argon2 hash is
   stored and the cleartext is shown once. `verify_api_key` skips revoked and
   expired keys and stamps `last_used_at` on success. Revocation is a soft delete.
6. **Authorization** is `require_athlete_access`: owner, or a `coach_athletes` link.
   `coach_can_manage_workspace` additionally lets any coach claim an *unclaimed*
   workspace, which is how a coach takes over an athlete they synced. There is no
   admin role and no cross-workspace read.
7. **Invitations** store only the SHA-256 of a 32-byte token, expire (seven days by
   default), can be bound to an email, and are single-use. `athlete_invites_coach`
   adds a coach link and sets `is_coach`; `coach_invites_athlete` claims the
   workspace as owner and sets `is_athlete`, refusing when it already has an owner
   or when the invitee owns a different workspace.

## Invariants & protected boundaries

- **Secrets at rest go through `crypto.py`.** The TrainingPeaks coach cookie
  (`users.tp_cookie_encrypted`) and the Polar access token
  (`athletes.polar_access_token_encrypted`) are Fernet-encrypted with
  `[encryption].key`; `require_secret_key()` fails loudly when it is missing.
- **Never leak which check failed.** All credential failures return the same
  message, and the token is never logged.
- **Logout revokes both tokens *and* deletes the Kratos session.** Revoking tokens
  alone leaves the session alive, and the next authorization request silently mints
  new ones without asking for credentials.
- **OAuth state is single-use and expiring.** A replayed or stale `state` stays a
  400; it never degrades into "no state".
- **Cookies are `HttpOnly`,** so the SPA never reads the token; browser calls need
  `credentials: "include"` against the API origin, and CORS needs explicit origins
  with `allow_credentials = true` — never `*`.
- **An empty `idp.admin_url` disables introspection** and `token_is_active` returns
  `True` for any correctly signed token. Keep it set outside throwaway setups.
- **`users.email` comes from the IDP and is not re-validated on read** (dev setups
  use `.local`), so stricter validation would turn a valid stored row into a 500.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **Ory OIDC for the browser plus local API keys for scripts instead of local
  passwords or JWT-only validation
  ([ADR 0005](../adr/2026-12-21-ory-oidc-and-api-keys.md)):** Kratos already owns
  identities, reset, and lockout, and per-request introspection makes revocation
  immediate instead of waiting for expiry.
- **Invitations by link instead of emailed self-service:** there is no mail
  infrastructure, and an invite-driven deployment is what coaches actually need.
- **Fernet for the stored upstream credentials instead of a KMS or plaintext:**
  two secrets, one deployment, and one key that must be backed up anyway.
- **Two boolean role flags instead of a role table:** the product has exactly two
  roles and one authorization rule, so a grant table would be unearned machinery.
- **The first credential present wins instead of trying each in turn:** fallback
  would let a stale cookie silently outrank an explicit key.
