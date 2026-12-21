# Keycloak proof of concept

Status: **spike result**, not a plan. It is the Phase 1 gate of
[the Keycloak migration](keycloak-migration.md), so read that file's "Design decisions"
first. No application code changed; every claim below is observed output from this
machine, not reasoning.

Environment: Keycloak `quay.io/keycloak/keycloak:26.8.4`
(`sha256:787cf57bff6f1b363a17e15bb87e08b9807159c67c22dc643cf794b740157504`) on
Postgres 18, unmodified `hub/src/` on branch `glemaitre/keycloak-poc`, 2026-12-21.

## How to run it

> **Historical.** Phase 3 folded this stack into `pixi run up`, so the standalone
> `trainhard-keycloak` project no longer exists and the commands below would fail.
> The endpoints and the admin login still match; current setup lives in
> [`../../README.md`](../../README.md).

The realm's SMTP points at the shared `mail` service, so start the existing dev stack
first (`pixi run up`), then this one:

```bash
docker compose -f docker/docker-compose.keycloak.yml up -d --wait
```

| Endpoint | URL |
| --- | --- |
| Realm (issuer) | `http://localhost:9090/realms/trainhard` |
| Admin console | `http://localhost:9090/admin` (`admin` / `admin`) |
| Health (management port) | `http://localhost:9091/health/ready` |
| Keycloak Postgres | `127.0.0.1:5436` |

The stack uses project name `trainhard-keycloak`, its own database and its own host
ports, and joins the shared `trainhard-dev_default` network as an **external** network
so `mail:1025` resolves. Never run `pixi run down` or `pixi run clean` for it: those
belong to the `trainhard-dev` project and would take the other stack down too. Tear
this one down with `docker compose -f docker/docker-compose.keycloak.yml down -v`.

The app side is `hub/config.toml` (git-ignored). This is the whole Keycloak switch
available before Phase 2:

```toml
api_url = "http://localhost:8000"          # must match a registered redirect URI

[db]
name = "trainhard_keycloak_poc"             # a dedicated database, not the shared one

[idp]
base_url = "http://localhost:9090/realms/trainhard"
client_id = "trainhard-local"
client_secret = "trainhard-local-secret"
scope = "openid profile email"              # no offline_access
admin_url = "http://localhost:4445"         # still Hydra: the code hardcodes its path
kratos_admin_url = "http://localhost:4434"  # still Kratos: Phase 2 replaces both

[cookie]
secure = false                              # plain http on localhost
```

## What the artifacts encode

Each trap from the plan, and where it lives:

- `docker-compose.keycloak.yml`: `KC_HOSTNAME` is a **full URL**
  (`http://localhost:9090/`) and `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, so the issuer
  stays public while backchannel endpoints follow the request host. `KC_HEALTH_ENABLED=true`,
  and the healthcheck probes the management port with bash `/dev/tcp` because the image
  has no `curl`/`wget` (it does ship `bash`). Its own `keycloak-db`, no second mail container.
- `trainhard-realm.json`: an Audience mapper whose *Included Client Audience* is
  `trainhard-local`, the introspecting client itself; `accessTokenLifespan` 3600 and SSO
  idle/max 86400; `registrationAllowed` true; SMTP at `mail:1025`; `offline_access` **not**
  in the client's optional scopes; a dev user with the fixed id
  `dec0de00-1111-4222-8333-444455556666`.

## Evidence

Every block below is copied from a command run on this machine, except the lines that say
they are a source reading from the adversarial review.

### 1. Discovery `issuer` from both hostnames

```console
$ curl -s http://localhost:9090/realms/trainhard/.well-known/openid-configuration
issuer                     = http://localhost:9090/realms/trainhard
authorization_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/auth
token_endpoint             = http://localhost:9090/realms/trainhard/protocol/openid-connect/token
userinfo_endpoint          = http://localhost:9090/realms/trainhard/protocol/openid-connect/userinfo
introspection_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/token/introspect
revocation_endpoint        = http://localhost:9090/realms/trainhard/protocol/openid-connect/revoke
end_session_endpoint       = http://localhost:9090/realms/trainhard/protocol/openid-connect/logout

$ docker exec <mail container> wget -qO- http://keycloak:8080/realms/trainhard/.well-known/openid-configuration
issuer                     = http://localhost:9090/realms/trainhard
authorization_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/auth
token_endpoint             = http://keycloak:8080/realms/trainhard/protocol/openid-connect/token
userinfo_endpoint          = http://keycloak:8080/realms/trainhard/protocol/openid-connect/userinfo
introspection_endpoint     = http://keycloak:8080/realms/trainhard/protocol/openid-connect/token/introspect
revocation_endpoint        = http://localhost:9090/realms/trainhard/protocol/openid-connect/revoke
end_session_endpoint       = http://localhost:9090/realms/trainhard/protocol/openid-connect/logout
```

The issuer is identical from both hostnames, so JWT `iss` validation works in both
places. Under `hostname-backchannel-dynamic=true` the token, userinfo, introspection and
JWKS endpoints follow the request host, while the issuer, `authorization_endpoint`,
`revocation_endpoint` and `end_session_endpoint` stay on the public URL — this answers
the "Open questions" entry in the plan.

### 2. Login, callback and provisioning end to end

The current code performs discovery, code exchange, userinfo and provisioning without
Phase 2 changes, so this works untouched. Driven with an HTTP client that plays the
browser (`GET /api/auth/login`, follow the authorization URL, POST the login form,
`GET /api/auth/callback`), because the shared dev API owns `:8000` on this machine and
the PoC API ran on `:8100`. The client's redirect URIs stay `:8000` in the committed
realm; the `:8100` callback was added through the admin API for the run and removed
afterwards (verified: `redirectUris` is back to the two `:8000` entries).

```console
GET /api/auth/login -> 200
http://localhost:9090/realms/trainhard/protocol/openid-connect/auth?response_type=code
  &client_id=trainhard-local&redirect_uri=http%3A%2F%2Flocalhost%3A8100%2Fapi%2Fauth%2Fcallback
  &scope=openid+profile+email&state=04bcf429-6491-4728-9ab5-d1cf366e2ea3

authorization -> login page "Sign in to trainhard (dev)"
POST credentials -> 302
  http://localhost:8100/api/auth/callback?state=04bcf429-...&session_state=egLq-k5By322x6u9JUKGh23

GET /api/auth/callback -> 302  http://localhost:5173/
  Set-Cookie access_token   (1480-byte header)
  Set-Cookie refresh_token  (778-byte header)
```

Access-token claims:

```
iss = http://localhost:9090/realms/trainhard
aud = ['trainhard-local', 'account']
azp = trainhard-local
sub = dec0de00-1111-4222-8333-444455556666
typ = Bearer
exp - iat = 3600
```

Provisioned row (the app used `sub` as the primary key, so `sub == users.id`):

```console
$ psql -d trainhard_keycloak_poc -c "SELECT id, email, is_coach, is_athlete FROM users;"
                  id                  |        email        | is_coach | is_athlete
--------------------------------------+---------------------+----------+------------
 dec0de00-1111-4222-8333-444455556666 | dev@trainhard.local | f        | f
```

### 3. `prompt=create` opens registration

```console
$ curl -s "http://localhost:9090/realms/trainhard/protocol/openid-connect/auth?response_type=code
  &client_id=trainhard-local&redirect_uri=...&scope=openid+profile+email&state=x&prompt=create"
HTTP 200
<form id="kc-register-form"> ... login-actions/registration ... firstName ... lastName
```

The same request with `prompt=registration` (what today's app sends) returns the **login**
form: Keycloak ignores the Ory value. Phase 2 must switch the parameter to `create`.

### 4. Introspection

```console
$ curl -u trainhard-local:trainhard-local-secret -d token=$ACCESS \
    http://localhost:9090/realms/trainhard/protocol/openid-connect/token/introspect
{"active": true, "aud": ["trainhard-local", "account"], "sub": "dec0de00-...",
 "typ": "Bearer", "azp": "trainhard-local", "scope": "openid profile email", ...}
```

The audience rule, both directions — the same token (whose `aud` contains
`trainhard-local`) introspected by a second confidential client that is not in `aud`
(`poc-introspector`, created through the admin API for the probe and deleted after):

```console
$ pixi run python <probe>          # creates the client, then introspects with both

=== D. introspection audience negative control ===
aud: ['trainhard-local', 'account']
introspect as trainhard-local: HTTP 200 {"exp": 1797894773, "iat": 1797891173, "auth_time": 1797891173, "jti": "onrtac:1e7a3463-973a-551c-cf48-34c36dc0db4d", "iss": "http://localhost:9090/realms/trainhard", "aud": ["trainhard-local", "account"], "sub": "dec0de00-1111-4222-8333-444455556666", "typ": "Bearer", "azp": "trainhard-local", "sid": "hwAExbqhfTQdXVcHxSzyn9K6", "acr": "1", "allowed-origins": ["http://localhost:5173"], "realm_access": {"roles": ["offline_access", "default-roles-trainhard", "uma_authorization"]}, "resource_access": {"account": {"roles": ["manage-account", "manage-account-links", "view-profile"]}}, "scope": "openid profile email", "email_verified": true, "name": "Dev User", "preferred_username": "dev@trainhard.local", "given_name": "Dev", "family_name": "User", "email": "dev@trainhard.local", "client_id": "trainhard-local", "username": "dev@trainhard.local", "token_type": "Bearer", "active": true}
introspect as poc-introspector: HTTP 200 {"active": false}
cleanup: poc-introspector deleted
```

After the logout POST of item 5: `{"active": false}` for both the access and the refresh
token. For a disabled user, with the user disabled through the admin API and a fresh
token minted before that: `{"active": false}`.

### 5. A logout `POST` with the refresh token ends the SSO session

Following the plan's decision 5 (server-to-server POST, Basic client auth, refresh token,
no ID-token cookie):

```console
$ curl -u trainhard-local:trainhard-local-secret -X POST \
    -d "refresh_token=$REFRESH&client_id=trainhard-local" \
    http://localhost:9090/realms/trainhard/protocol/openid-connect/logout
HTTP 204

next authorization request with the same SSO cookie, before logout: 302 with code (silent re-auth)
next authorization request with the same SSO cookie, after logout:  HTTP 200 login page
```

### 6. Realm import preserves the supplied user `id`

```console
$ curl -H "Authorization: Bearer $ADMIN" \
    http://localhost:9090/admin/realms/trainhard/users?username=dev%40trainhard.local
id = dec0de00-1111-4222-8333-444455556666
username = dev@trainhard.local   enabled = True   requiredActions = []
```

Import log on first boot:

```
KC-SERVICES0030: Full model import requested. Strategy: IGNORE_EXISTING
Realm 'trainhard' imported
```

`sub` from the token equals that id (item 2), so the API key primary key stays valid.

### 7. Cookie size, container memory, startup time

| Measure | Value |
| --- | --- |
| `access_token` cookie | 1435 characters of value, 1480-byte `Set-Cookie` header |
| `refresh_token` cookie | 732 characters of value |
| Both cookie payloads | 2167 bytes, well under the 4 KB browser limit |
| Container memory (steady state, after the traffic above) | 716.6 MiB / 15.61 GiB, 4.48 %, 47 PIDs |
| Startup, first boot incl. realm import | JVM `started in 27.779s`; 52 s from `up` to healthy |
| Startup after a full reset (`down -v`, empty database) | JVM `started in 24.928s`; 47.4 s from `up` to healthy |

### 8. SMTP reaches the shared `mail` service

Password reset requested through the realm's "forgot password" page, then read back from
the shared Mailpit (no second mail container was added):

```
mailpit messages for dev@trainhard.local: 1
  from: keycloak@trainhard.local | to: ['dev@trainhard.local'] | subject: Reset password
```

### 9. Realm import is skip-if-exists, and how to reset

Restarting the container with the same file:

```
Importing from directory /opt/keycloak/bin/../data/import
KC-SERVICES0030: Full model import requested. Strategy: IGNORE_EXISTING
Realm 'trainhard' already exists. Import skipped
```

Editing `displayName` in the realm file to `trainhard (dev) CHANGED` and restarting did **not**
change the live realm, so a config edit needs a reset. The live value, read from the admin API
before and after that restart (the file was reverted afterwards):

```console
before: trainhard (dev)
after restart with the edited file: trainhard (dev)
```

The reset is to drop the realm's volume and start again; with the stack folded into
`trainhard-dev` that is `pixi run down`, then
`docker volume rm trainhard-dev_keycloak-postgres-data`, then `pixi run up`. It
re-imports the file and keeps the fixed user id. See
[`docs/README.md`](../../README.md).

## What I could not verify

- **The Vue SPA.** The flow was driven by an HTTP client, not the browser UI, so the
  rendered login page and the callback redirect into the SPA were not checked visually.
  No UI file changed in this ticket, and the shared dev UI owns `:5173`.
- **Authenticated API calls.** `token_is_active` still posts to Hydra's
  `/admin/oauth2/introspect`, so a request carrying a Keycloak cookie gets 401. That is
  Phase 2 work (`interfaces/http/routers/auth.py`, `infrastructure/oidc/idp_service.py`),
  out of scope here.
- **`prompt=create` through the app.** The app still sends `prompt=registration`
  (item 3), so the parameter was verified against Keycloak directly.
- **Partial import.** Only full realm import was tested; whether Keycloak's partial
  import preserves supplied user ids is still open (plan open question).
- **Environment placeholders for the client secret.** Not tested; the dev secret is
  inline in the realm file, like the existing `hydra-setup` service.
- **Introspection for a deleted user, and for an expired token.** Only logout and
  disable were tested.
- **Importing Kratos password hashes.** Whether Keycloak can consume bcrypt hashes was not tested.

## Findings that contradict or refine the plan

1. **The plan's `offline_access` concern is real, but not for the reason it gives.**
   Decision 4 expects an offline-token logout to end only the offline session and leave the
   browser SSO session alive. The logout does end the browser session: `LogoutEndpoint`
   branches to `findOfflineUserSession`, and `AuthenticationManager` (26.8.4, lines
   367-378) then removes the online session too (source reading from the adversarial
   review, not re-derived here).

   **On a fresh `offline_access` login the online session is already gone at code exchange.**
   `AuthenticationProcessor.java:1234-1242` sets `FIRST_OFFLINE_ACCESS` only when the new
   user session has no client sessions, and `OAuth2GrantTypeBase.java:127-134` then deletes
   the online session (source reading from the adversarial review, not re-derived here).
   With nothing between the credentials POST and the exchange:

   ```console
   === E. fresh offline_access login, nothing between the login and the exchange ===
   E1 credentials POST -> 302 with a code
   E2 online sessions after the login, before the exchange: ['kpK-83r6']
   E3 refresh token typ: Offline
   E4 online sessions after the code exchange: []
   E5 silent re-auth, no logout yet: 200 login page (asks for credentials)
   E6 refresh with the offline token: HTTP 200 {"access_token": "eyJhbGci...", ...}
   E7 browser cookie names: ['AUTH_SESSION_ID', 'KC_AUTH_SESSION_HASH', 'KC_RESTART']
   ```

   That sequence is **not a valid logout test at all**: silent re-auth already asks for
   credentials before the logout runs, so it cannot show what the logout does. An earlier
   version of this file checked silent re-auth before the exchange and so reported the wrong
   sequence, with the session ending attributed to the logout.

   **The valid test starts from a session that exists.** Silent re-auth returns 302 before
   the offline logout, the offline logout returns 204, and the next authorization request
   returns the login page (B1-B7):

   ```console
   === B. online session then offline_access in the same browser session ===
   B1 silent re-auth after the online login: 302 with code (SSO session alive)
   B2 second authorization request: 302 http://localhost:8000/api/auth/callback?state=b2&session_state=8eVmgAD0CKA6PB7Y2
   B3 refresh token typ: Offline
   B4 silent re-auth before the offline logout: 302 with code (SSO session alive)
   B5 offline logout POST: 204
   B6 silent re-auth after the offline logout: 200 login page (asks for credentials)
   B7 refresh with the offline token: (400, "{'error': 'invalid_grant', 'error_description': 'Offline user session not found'}")
   ```

   **The difference is a sequence effect, not a client configuration effect.** An extra
   authorization request between the login and the exchange leaves an online session alive,
   so the session then survives the exchange:

   ```console
   === F. same login, but a silent re-auth check between the login and the exchange ===
   F1 credentials POST -> 302 with a code
   F2 silent re-auth before the exchange: 302 http://localhost:8000/api/auth/callback?...&code=... (SSO session alive)
   F3 refresh token typ: Offline
   F4 online sessions after the code exchange: ['Y0MGJ63R']
   F5 silent re-auth after the exchange: 302 http://localhost:8000/api/auth/callback?...&code=... (SSO session alive)
   ```

   Run the login and the exchange back to back; any request in between changes the result.

   **The real reason to drop `offline_access` is that an offline refresh token outlives the
   SSO session** (`offlineSessionIdleTimeout`, 30 days). When the session ends somewhere
   else — the account console, the admin API, SSO expiry — silent re-auth is gone while the
   app's refresh cookie still mints tokens, which is the logout-defeating behaviour
   decision 4 wants to avoid:

   ```console
   === C. offline token after the SSO session is gone ===
   C1 silent re-auth before ending the session: 302 with code (SSO session alive)
   C2 log out the online refresh token (session ends elsewhere): 204
   C3 silent re-auth after that logout: 200 login page (asks for credentials)
   C4 refresh with the offline token: (200, 'new access_token issued')
   ```

   Re-check on the Keycloak version the migration pins; these are single observations on
   26.8.4.
2. **The realm does not offer `offline_access` at all** once it is removed from the
   client's optional scopes: requesting it returns
   `error=invalid_scope` (`Invalid scopes: openid offline_access profile email`). The app
   cannot request it by accident.
3. **The default user profile requires `firstName` and `lastName`**, unlike the Ory
   identity schema which requires only `email`:

   ```console
   $ curl -H "Authorization: Bearer $ADMIN" .../admin/realms/trainhard/users/profile
   {"name": "email",     "required": {"roles": ["user"]}, ...}
   {"name": "firstName", "required": {"roles": ["user"]}, ...}
   {"name": "lastName",  "required": {"roles": ["user"]}, ...}
   ```

   Registration therefore asks for more than the current flow, and `prompt=create` shows
   those fields. Decide in Phase 2 whether to relax the profile or to send them.
4. **Two driver-level traps for anyone automating this.** Keycloak marks its cookies
   `Secure` even over http. curl 8.18 sends them to `http://localhost` and the login
   completes; Python's `cookiejar` — and therefore `httpx` — does not, and the login POST
   then fails with `Restart login cookie not found`:

   ```console
   $ curl -s -c /tmp/kcjar -o /tmp/kclogin.html "<authorization URL>"
   $ sed 's/#HttpOnly_//' /tmp/kcjar | grep -v '^#' | awk '{print $1, $4, $6}'
   localhost TRUE KC_RESTART
   localhost TRUE KC_AUTH_SESSION_HASH
   localhost TRUE AUTH_SESSION_ID

   $ curl -s -b /tmp/kcjar -d username=dev@trainhard.local -d password=dev-password \
       -d credentialId= "$FORM_ACTION" -o /dev/null -w 'HTTP %{http_code} -> %{redirect_url}\n'
   HTTP 302 -> http://localhost:8000/api/auth/callback?state=curlprobe&session_state=w8tUhKICK6W9hY8jRkeSUKI2&iss=http%3A%2F%2Flocalhost%3A9090%2Frealms%2Ftrainhard&code=cbe54aab-8e68-91d8-fa7a-464c3b37f2b3.w8tUhKICK6W9hY8jRkeSUKI2.e27d6777-4e7e-473f-9316-086d08661e80

   $ curl -s -d username=dev@trainhard.local -d password=dev-password -d credentialId= \
       "$FORM_ACTION" | grep -o 'Restart login cookie not found'
   Restart login cookie not found
   ```

   And Keycloak's redirect puts `code` **after** `state` and `session_state`, so
   truncating the `Location` header hides it.
5. **Open question answered:** with `hostname-backchannel-dynamic=true`, discovery fetched
   from the internal hostname keeps the public `issuer` and `authorization_endpoint` and
   only rewrites the backchannel endpoints (item 1). The `idp_internal_base_url` rewrite
   in `configuration.py` is still useful for the container case but is not required for
   discovery correctness.
