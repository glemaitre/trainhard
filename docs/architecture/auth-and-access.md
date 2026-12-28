# Auth & Access

Two credentials (OIDC cookies for the browser, API keys for scripts), two roles
(coach and athlete, as booleans), and one authorization rule ("owner or linked
coach") plus an integration permission on each coach link. The hub stores no
passwords and sends no mail of its own — Keycloak owns both.

## Owns

- **`infrastructure/oidc/configuration.py`:** the discovery document and JWKS
  cache, and the rewrite of the token, JWKS, userinfo, introspection, revocation
  and end-session URLs from `idp.base_url` (browser) to
  `idp_internal_base_url` (in-container).
- **`infrastructure/oidc/idp_service.py`:** `get_authorization_url`,
  `exchange_code_for_token`, `refresh_access_token`, `revoke_token`,
  `token_is_active` (discovery introspection), `end_idp_session`
  (server-to-server logout), `fetch_user_info`.
- **`infrastructure/auth/oauth_state.py`:** `save_oauth_state` (state, PKCE
  verifier, success URI), `pop_oauth_state`, `purge_expired_oauth_states`.
- **`infrastructure/auth/token_handlers.py`:** `resolve_request_user_id`,
  `looks_like_api_key`, `bearer_token`, `presented_credential`,
  `decode_oidc_token`, `verify_api_key`.
- **`domain/identity/service.py`:** `provision_user_from_oidc`,
  `create_user_with_roles`, `create_workspace`, `user_summary`,
  `accessible_athlete_ids`, `require_athlete_access`,
  `require_integration_access`, `integration_permission_state`,
  `coach_can_manage_workspace`, `fetch_tp_roster`, `resolve_tp_cookie`.
- **`domain/identity/api_keys.py`:** `hash_api_key_secret`, `generate_api_key`,
  `create_api_key`, `list_api_keys`, `revoke_api_key`.
- **`domain/invitations/service.py`:** `create_invitation` (`generate_invite_token`,
  `hash_invite_token`), `accept_invitation`, `decline_invitation`,
  `replace_invitation_link`, `list_received_invitations`, `remove_coach_link`,
  `request_integration_access`, `list_coach_links`,
  `set_coach_integration_permission`, `clear_integration_request`, and
  `peek_invitation`.
- **`infrastructure/crypto.py`:** `encrypt` / `decrypt` (Fernet) and
  `SecretCryptoError`.
- **`interfaces/http/routers/{auth,users,api_keys,invitations,athletes}.py`:**
  the `/api/auth/*` login flow, `/api/users/me*`, `/api/users/me/api-keys`,
  `/api/invitations*`, `DELETE /api/athletes/{athlete_id}/coaches/{coach_user_id}`,
  `GET /api/athletes/{athlete_id}/coaches`,
  `PUT /api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations`,
  `DELETE /api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations-request`,
  `POST /api/athletes/{athlete_id}/integrations-request`, and `POST` / `DELETE`
  `/api/athletes/{athlete_id}/trainingpeaks`.

## How it works today

1. **Login** is Authorization Code with PKCE (S256) against Keycloak, which owns
   identities, passwords and the login, account and admin pages. Registration opens
   with `prompt=create`; the realm asks for the email, first name and last name and
   has `verifyEmail` enabled, so Keycloak sends its verification mail before the
   account's `email_verified` claim turns true. `provision_user_from_oidc` stores
   `sub`, `email`, `given_name`, `family_name` and `email_verified` from userinfo on
   every login, because the identity provider is the source of truth. `GET /api/auth/login`
   generates a verifier with `secrets.token_urlsafe(64)`, sends its S256 challenge,
   stores the verifier on the single-use `auth_oauth_states` row, and returns a
   redirect (or the URL as JSON). `GET /api/auth/callback` consumes that row, refuses
   a state with no verifier, replays the verifier at the token endpoint, provisions
   the user, sets the cookies, and redirects to a validated in-app URI
   ([ADR 0008](../adr/2026-12-21-keycloak-oidc-and-api-keys.md)).
2. **The OIDC `sub` is the local `users.id`** (a UUID). `provision_user_from_oidc`
   creates the row on first login and enforces email uniqueness by raising rather
   than merging two identities.
3. **Credential resolution is ordered and exclusive:** `X-API-Key`, then a Bearer
   token that *looks like* an API key (one `:`, base64 user part, no `.`), then any
   other Bearer token as OIDC, then the `access_token` cookie. The first one present
   decides — a bad `X-API-Key` fails the request even when a valid cookie is also sent.
4. **OIDC tokens are verified then introspected.** `decode_oidc_token` checks the
   signature against Keycloak's JWKS pinned to RS256, checks the issuer, requires
   `aud` to contain the client id, and requires `typ == "Bearer"`, then asks the
   discovered introspection endpoint whether the token is still active, so
   revocation takes effect immediately. The pin and the `typ` check are mandatory:
   Keycloak also advertises HS256/384/512, and an ID token carries the realm issuer
   with `aud` = client id and introspects as active. Every failure is the same
   `UnauthorizedError("Could not validate credentials")`.
5. **Logout** POSTs the refresh token to the discovered `end_session_endpoint`
   with Basic client auth **before** revoking either token, so the SSO session ends
   and the next authorization request asks for credentials; then both cookies are
   cleared. The POST needs the refresh cookie: without it nothing ends the SSO
   session, because there is no service account and no `id_token_hint`.
6. **API keys** are `base64(uuid):base64(64 random bytes)`; new keys store only
   the SHA-256 hex digest of the secret and the cleartext is shown once.
   `verify_api_key` looks up that digest together with the user id, excluding
   revoked and expired rows. If no current-format row matches, it verifies the
   user's remaining argon2 rows and replaces the first matching hash with the
   SHA-256 digest in the same transaction. It stamps `last_used_at` only when
   the value is NULL or more than one minute old. Revocation is a soft delete.
7. **Authorization** is `require_athlete_access`: owner, or a `coach_athletes` link.
   Connecting, syncing, or disconnecting an integration uses
   `require_integration_access` instead; it reads the caller's link fresh on every
   request so a withdrawal takes effect on the next one, and allows the owner, a
   linked coach whose link has `can_manage_integrations`, or any linked coach of a
   workspace with no owner. A linked coach without the permission gets 403
   (`Only the athlete or a coach they allow can change integrations`); callers with
   no access get the same errors as `require_athlete_access`. Reading the athlete
   detail, connection status, `/sync/status`, and the rest of the workspace still
   needs only a coach link. The integration permission is per coach link and covers
   every source:

   | Action | Owner | Linked coach | Coach with manage integrations |
   | --- | --- | --- | --- |
   | Read data, plan, edit thresholds | yes | yes | yes |
   | See connection status | yes | yes | yes |
   | Connect, sync, disconnect | yes | no | yes |
   | Invite, accept, or remove a coach | yes | no | no |
   | Grant or withdraw the permission | yes | no | no |
   | End the coaching link | yes | own link | own link |

   A linked coach without the permission asks through
   `POST /api/athletes/{athlete_id}/integrations-request`, which sets
   `coach_athletes.integrations_requested_at` (again updates the time) and returns
   409 when the coach already has the permission or the workspace has no owner; the
   owner gets 403. Only the owner may list the workspace's coaches
   (`GET /api/athletes/{athlete_id}/coaches`, including whether each coach is the
   TrainingPeaks connector), grant or withdraw the permission
   (`PUT /api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations` with
   `{"allowed": bool}`, clearing any pending request, and returning 404 when there
   is no such link), or answer "Not now"
   (`DELETE /api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations-request`,
   clearing `integrations_requested_at` and leaving the permission unchanged). A
   coach gets 403 on each, including on their own link. Withdrawing the permission
   keeps any existing connection and its connector cookie; syncing stops for that
   coach but the owner can still sync. `AthleteDetailOut` carries the caller's
   `can_manage_integrations` and `integrations_requested_at`. Inviting an athlete to
   an existing workspace needs a coach link.
   `DELETE /api/athletes/{athlete_id}/coaches/{coach_user_id}` removes only the link,
   keeping rides and plans: the owner may remove any link on the workspace, a linked
   coach only their own, and anyone else gets 403 (404 when the workspace is missing
   or the caller has no access at all). Removing the workspace's connector clears
   `athletes.tp_connected_by_user_id` in the same transaction while keeping
   `tp_athlete_id` and all data. While the workspace has no owner, its last
   remaining coach cannot leave: the count runs under a lock on the workspace row and
   returns 409, so the athlete must claim the workspace before its last coach can
   leave. There is no admin role and no cross-workspace read. Both roles may store
   their own TrainingPeaks cookie and list their own roster. There is no
   TrainingPeaks import endpoint.
8. **Invitations** store only the SHA-256 of a 32-byte token, expire (seven days by
   default), can be bound to an email, and are single-use. Access starts only on
   acceptance; no coach link exists before it. `athlete_invites_coach` adds a coach
   link and sets `is_coach` on acceptance. `coach_invites_athlete` has two forms: a
   **coaching request** (`athlete_id` null) creates no workspace at creation, and on
   acceptance links the coach to the athlete's own workspace (created if missing),
   sets `is_athlete`, and stores that workspace id; a **claim** (`athlete_id` set)
   needs a coach link to a workspace with no owner — creation returns 409 once the
   workspace has an owner — and on acceptance locks the claimed workspace row
   (`SELECT … FOR UPDATE`) before checking that it still has no owner, so only one
   claimer can win. The claimer's own workspace row is also locked before it is
   checked: when that workspace is empty (no workouts, planned workouts, saved
   routes, threshold events, recovery days, or coach link, and no TrainingPeaks or
   Polar connection), it is deleted together with any invitations, sync rows, and
   Polar OAuth states on it (`ON DELETE CASCADE`) and the claimed workspace becomes
   the invitee's own in the same transaction; a workspace holding any of the listed
   data returns 409 with `blockers` counts and changes nothing. Two histories are
   never merged, and the claimed workspace's coach link,
   its `can_manage_integrations`, and its TrainingPeaks and Polar connections stay
   untouched. A successful claim sets `is_athlete` and records the claimed
   workspace id. Acceptance locks the invitation row and refuses declined, expired,
   already-accepted, or self invitations. An invitation
   can be declined (`declined_at`) by token, or in the app by id, and a declined or
   expired one cannot be declined again. The inviter may replace the token of an
   unaccepted, undeclined invitation (expired is allowed), which resets `expires_at`
   and stops the old token from working. `invitations.can_manage_integrations`
   stores the athlete's permission choice on an `athlete_invites_coach` invitation
   and is copied to the new link on acceptance; the accepting coach cannot change it,
   and any value sent in the accept body is ignored. Accepting a coaching request by
   token or by id takes an optional `can_manage_integrations` in the body (default
   false) and stores it on the new link. A claim never touches the coach link,
   so the importing coach keeps whatever permission that link holds. Peek,
   the sent list, and the received list return `can_manage_integrations`; the sent
   list also returns the linked workspace's display name as `athlete_display`. For
   a claim, `GET /api/invitations/peek/{token}` also returns the claim workspace's
   workout count and whether the inviting coach's link has
   `can_manage_integrations` (and nothing else from the workspace) so a signed-out
   visitor can see L1.
   `GET /api/invitations/received` lists
   pending invitations addressed to the caller's email only when
   `users.email_verified` is true; in-app accept and decline by id apply the same
   check and return 404 otherwise. Accepting or declining by copied link matches on
   email equality even when the email is unverified, by design. Login never accepts
   an invitation; the callback returns to `/invite/:token` where the person
   decides.

## Invariants & protected boundaries

- **The login theme lives in `docker/keycloak/themes/trainhard/login/`,** mounted
  read-only at `/opt/keycloak/themes/trainhard` and selected by `loginTheme` in
  `docker/keycloak/trainhard-realm.json`. `template.ftl` is the only override:
  `theme.properties` keeps the parent theme's templates, `css/styles.css`, and
  PatternFly v5 loaded ahead of `css/trainhard.css`, which restyles the shared
  layout. Because `--import-realm` skips an existing realm, an existing
  dev database needs the Keycloak volume reset from [the realm import
  trap](../README.md#traps) before `pixi run up` — or set the login theme in the
  admin console.
- **The dev realm verifies email addresses.** `docker/keycloak/trainhard-realm.json`
  sets `verifyEmail: true`, so Keycloak sends its verification link through the
  Mailpit SMTP server (`mail:1025`, web UI on `:8025`). Production needs SMTP
  configured in Keycloak for the same flow.
- **Secrets at rest go through `crypto.py`.** The TrainingPeaks cookie
  (`users.tp_cookie_encrypted`, stored by a coach or an athlete) and the Polar access token
  (`athletes.polar_access_token_encrypted`) are Fernet-encrypted with
  `[encryption].key`; `require_secret_key()` fails loudly when it is missing.
- **Never leak which check failed.** All credential failures return the same
  message, and the token is never logged. That one 401 also covers an unknown
  signing key and a JWKS outage: separating those would leak which check failed,
  and the key set is cached for 300 s, so an outage normally only matters on a cold
  cache.
- **Logout ends the Keycloak SSO session before revoking the tokens.** The
  server-to-server POST needs the `refresh_token` cookie; without it nothing ends
  the SSO session, since there is no service account and no `id_token_hint`.
  Revoking first still returns 204 but leaves the SSO session alive when another
  client (the account console) shares it, so the order matters.
- **The automatic 401 logout ends the SSO session too.** Deliberate, not a side
  effect: after the UI refresh change `fetchAuthed` reaches logout only when the
  refresh answers 401 or the retried request is still refused. That normally means
  the session is gone — the earlier guard keyed off decoding the access token, which
  skipped the session end exactly when that token had expired — but an unreachable
  introspection endpoint or a JWKS miss on a cold cache can also refuse the retried
  request while the SSO session is still valid, and then the automatic logout ends a
  live session. A refresh 401 ends SSO in `oauth_refresh` before deleting the
  cookies, so the UI's follow-up logout does not need the refresh cookie it just
  lost.
- **A refresh answers 401 only for `invalid_grant`, and the 401 clears the cookies
  on the response it returns.** An expired, revoked or reused refresh token is a
  401 with both auth cookies deleted, because Keycloak rotates refresh tokens and
  reports reuse detection as `invalid_grant`. Before returning that 401,
  `oauth_refresh` passes the presented refresh token to `end_idp_session`; reuse can
  invalidate the grant while leaving SSO alive, and cookie deletion must not strand
  that live SSO session. Every other provider failure — a 5xx, a non-`invalid_grant`
  4xx such as `unauthorized_client`, a discovery failure, a non-JSON token response,
  a timeout, an unreachable Keycloak — is a 503 that keeps the cookies, because only
  the first rejects the presented grant while the rest are worth retrying. The
  deletions must ride on the returned `JSONResponse`: FastAPI builds a new response
  for a raised `HTTPException` and discards the injected `Response`, so
  `clear_auth_cookies(Response)` followed by a raise sends no `Set-Cookie` at all.
  `/api/auth/callback` maps a bad or replayed code to 401, and discovery, code
  exchange, or userinfo transport and 5xx failures to 503. A userinfo 200 response
  missing `sub` or `email` is a permanent malformed upstream response, so it is a
  502 rather than a retryable 503; it is not a rejected grant and must not be a 401.
- **OAuth state is single-use, and the consumption is durable before anything can
  raise.** `pop_oauth_state` commits the delete itself, because every callback path
  after it can raise (`Missing PKCE verifier`, a failed exchange) and
  `session_scope` rolls back on error — a rolled-back delete would resurrect the
  row and its verifier for a replay. A replayed or stale `state` stays a 400; it
  never degrades into "no state". Expired rows are purged by the next
  `save_oauth_state` instead of accumulating.
- **PKCE binds the authorization code to the state it was issued for.** The verifier
  lives only on the `auth_oauth_states` row and dies with it, so a callback whose
  state has no verifier is a 400 (`Missing PKCE verifier`) rather than a code
  exchange without one. The challenge is always `S256` — never `plain`, which adds
  nothing — and the `trainhard-local` client in
  `docker/keycloak/trainhard-realm.json` requires it
  (`pkce.code.challenge.method: S256`), so an authorization request without a
  challenge is rejected by the IDP with `error=invalid_request`. That client
  requirement is only safe because the server always sends a challenge.
- **Cookies are `HttpOnly`,** so the SPA never reads the token; browser calls need
  `credentials: "include"` against the API origin, and CORS needs explicit origins
  with `allow_credentials = true` — never `*`.
- **A missing introspection endpoint fails closed.** `token_is_active` returns
  `False` when discovery does not advertise `introspection_endpoint`, so a
  misconfigured identity provider rejects tokens instead of accepting them.
- **Internal discovery still needs selected URL rewrites.** With
  `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, only the token, userinfo, introspection
  and JWKS endpoints follow the internal host; `authorization_endpoint`,
  `revocation_endpoint` and `end_session_endpoint` stay public, so the
  `configuration.py` rewrite is still needed for revocation and logout in a
  container.
- **An ID or refresh token is never accepted as a bearer.** RS256 is pinned, the
  audience is verified against the client id, and `typ` must be `Bearer`.
- **`users.email` comes from the IDP and is not re-validated on read** (dev setups
  use `.local`), so stricter validation would turn a valid stored row into a 500.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **Keycloak OIDC for the browser plus local API keys for scripts instead of local
  passwords or JWT-only validation
  ([ADR 0008](../adr/2026-12-21-keycloak-oidc-and-api-keys.md)):** one server owns
  identities, reset and lockout, and per-request introspection makes revocation
  immediate instead of waiting for expiry.
- **Plain SHA-256 instead of argon2 for API key secrets:** the secret is 64 random bytes,
  so a slow hash adds no protection against brute force; neither HMAC nor a key-id prefix
  is needed because the user id and digest already identify the row.
- **Realm import, not Admin REST `POST /users`, preserves a supplied user `id`:**
  import honours the id; the Admin REST call ignores it, so existing ids must be
  imported rather than created through that endpoint.
- **The realm Audience mapper must name `trainhard-local` itself:** since Keycloak
  26.6.2, introspection returns `{"active": false}` unless the introspecting client
  is in `aud`; a separate `trainhard-api` audience would 401 every authenticated
  request.
- **Do not request `offline_access`:** an offline refresh token outlives the SSO
  session (`offlineSessionIdleTimeout`, 30 days), so a session ended elsewhere (the
  account console, the admin API, or SSO expiry) does not end the app's cookie. The
  realm does not offer the scope, so requesting it fails with `invalid_scope`. When
  re-testing it, run login and code exchange back to back: a fresh `offline_access`
  login deletes the online session at code exchange, and an intervening request
  changes the result.
- **Logout uses Keycloak's legacy refresh-token endpoint:** if a Keycloak upgrade
  removes it, the fallback is RP-initiated logout with `id_token_hint`, which needs
  an ID-token cookie and a UI redirect.
- **Invitations by link instead of emailed self-service:** there is no mail
  infrastructure, and an invite-driven deployment is what coaches actually need.
- **Fernet for the stored upstream credentials instead of a KMS or plaintext:**
  two secrets, one deployment, and one key that must be backed up anyway.
- **PKCE on a confidential client instead of the client secret alone:** the secret
  protects the token exchange but not a code stolen from the browser or a redirect
  URI, and PKCE costs one column and one generated string. The client secret stays,
  because introspection and the end-session POST authenticate with it.
- **Two boolean role flags instead of a role table:** the product has exactly two
  roles and one authorization rule, so a grant table would be unearned machinery.
- **The first credential present wins instead of trying each in turn:** fallback
  would let a stale cookie silently outrank an explicit key.
