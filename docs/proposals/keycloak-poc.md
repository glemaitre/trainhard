# Keycloak proof of concept

Status: **spike result**, not a plan. It is the Phase 1 gate of
[the Keycloak migration](keycloak-migration.md), so read that file's "Design decisions"
first. No application code changed; every claim below is observed output from this
machine, not reasoning.

Environment: Keycloak `quay.io/keycloak/keycloak:26.8.4`
(`sha256:787cf57bff6f1b363a17e15bb87e08b9807159c67c22dc643cf794b740157504`) on
Postgres 18, unmodified `hub/src/` on branch `glemaitre/keycloak-poc`, 2026-12-21.

## How to run it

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

### 1. Discovery `issuer` from both hostnames

```console
$ curl -s http://localhost:9090/realms/trainhard/.well-known/openid-configuration
issuer                     = http://localhost:9090/realms/trainhard
authorization_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/auth
token_endpoint             = http://localhost:9090/realms/trainhard/protocol/openid-connect/token
userinfo_endpoint          = http://localhost:9090/realms/trainhard/protocol/openid-connect/userinfo
introspection_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/token/introspect
end_session_endpoint       = http://localhost:9090/realms/trainhard/protocol/openid-connect/logout

$ docker exec <mail container> wget -qO- http://keycloak:8080/realms/trainhard/.well-known/openid-configuration
issuer                     = http://localhost:9090/realms/trainhard
authorization_endpoint     = http://localhost:9090/realms/trainhard/protocol/openid-connect/auth
token_endpoint             = http://keycloak:8080/realms/trainhard/protocol/openid-connect/token
userinfo_endpoint          = http://keycloak:8080/realms/trainhard/protocol/openid-connect/userinfo
introspection_endpoint     = http://keycloak:8080/realms/trainhard/protocol/openid-connect/token/introspect
end_session_endpoint       = http://localhost:9090/realms/trainhard/protocol/openid-connect/logout
```

The issuer is identical from both hostnames, so JWT `iss` validation works in both
places. Under `hostname-backchannel-dynamic=true` the token, userinfo and introspection
endpoints become internal while `authorization_endpoint` and `end_session_endpoint`
stay public — this answers the "Open questions" entry in the plan.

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
`trainhard-local`) introspected by a second confidential client that is not in `aud`:

```
introspect as trainhard-local (in aud)      -> HTTP 200 {"active": true, ...}
introspect as poc-introspector (not in aud) -> HTTP 200 {"active": false}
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

Editing `displayName` in the realm file and restarting did **not** change the live realm
(it still reported `trainhard (dev)`), so a config edit needs a reset. The reset is to
drop this stack's volume and start again; it re-imports the file, keeps the fixed user id
and leaves the shared stack alone:

```bash
docker compose -f docker/docker-compose.keycloak.yml down -v
docker compose -f docker/docker-compose.keycloak.yml up -d --wait
```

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

1. **The `offline_access` logout trap did not reproduce on 26.8.4.** The plan's decision 4
   expects an offline-token logout to end only the offline session and leave the browser
   SSO session alive. Observed instead: log in with `offline_access`, confirm silent
   re-auth works and the refresh token has `typ: Offline`, POST the logout, then the next
   authorization request asks for credentials. The offline logout ends the browser
   session, so `offline_access` is harmless here (still worth dropping: Hydra needed it,
   Keycloak does not, and it lengthens the refresh token). Re-check on the Keycloak
   version the migration actually pins; this is one observation on one version.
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
   `Secure` even over http; browsers send those on `http://localhost` (a secure context)
   but `curl` and `httpx` do not, and the login POST then fails with
   `Restart login cookie not found`. And Keycloak's redirect puts `code` **after**
   `state` and `session_state`, so truncating the `Location` header hides it.
5. **Open question answered:** with `hostname-backchannel-dynamic=true`, discovery fetched
   from the internal hostname keeps the public `issuer` and `authorization_endpoint` and
   only rewrites the backchannel endpoints (item 1). The `idp_internal_base_url` rewrite
   in `configuration.py` is still useful for the container case but is not required for
   discovery correctness.
