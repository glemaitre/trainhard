# 0004. TrainingPeaks cookie → bearer authentication

Status: Accepted (amended by #155: any user stores their own cookie; a workspace sync uses its connector's cookie)

## Context

TrainingPeaks exposes no public coach API and no OAuth flow for third parties.
Coaches and athletes still want their workouts locally. The unofficial route —
used by the open-source `trainingpeaks-mcp` server — is the `Production_tpAuth`
browser cookie: a session cookie the user already holds, exchangeable at
`GET /users/v3/token` for a short-lived OAuth Bearer token.

That cookie is a full session credential for the user's account, so where it
lives is a security decision, not a storage detail.

## Decision

- The `Production_tpAuth` cookie is the only long-lived TrainingPeaks credential.
  Any user, coach or athlete, stores their own in `users.tp_cookie_encrypted`,
  Fernet-encrypted, never logged, and never written to disk in cleartext.
- A workspace's TrainingPeaks sync uses the cookie of its connector
  (`athletes.tp_connected_by_user_id`), whoever starts the sync. A coach never
  handles an athlete's cookie: connecting a workspace validates the athlete id
  against the caller's own roster.
- Only the workspace owner, a linked coach with `coach_athletes.can_manage_integrations`,
  or any linked coach of a workspace with no owner may connect, sync, or disconnect.
  Every linked coach may read connection status; withdrawing the permission does not
  disconnect an existing connection, and its connector's cookie keeps feeding the
  owner's syncs.
- Every sync, CLI run, or UI action decrypts the cookie, exchanges it at
  `/users/v3/token`, and caches the resulting Bearer token in memory for at most
  one client lifetime (refreshed 60 s before expiry, guarded by a lock). The token
  is never persisted.
- A `401` clears the cached token and retries the request exactly once. A `401` on
  the exchange itself raises `TPAuthError` telling the user to paste a fresh
  cookie, rather than retrying or re-authenticating silently.
- The HTTP client spaces sequential requests at least 150 ms apart and batches
  workout detail reads eight at a time. The throttle is not concurrency-safe, so a
  batch can still burst; it exists to be polite to a private API, not to enforce a
  rate limit.
- The CLI accepts `--cookie <value>` for a one-shot override, or `--email` to use
  a stored cookie. Test code never talks to the network; `FakeTPClient` replaces it.

Rejected alternatives: asking for the coach's password (never needed, worse
exposure); persisting the Bearer token (short-lived by design, and a second secret
to protect); a background refresh daemon (the cookie, not the token, is what
expires); storing the cookie in plaintext or in a file (it is equivalent to the
password).

## Consequences

- The user must paste a fresh cookie roughly weekly, and the failure mode is a
  clear, actionable error naming whoever has to reconnect.
- The integration is reverse-engineered: an upstream change to the exchange
  endpoint or payload shape breaks syncs, and only a real run will reveal it.
- Losing the encryption key makes stored cookies unrecoverable — by design.
  `TRAINHARD__ENCRYPTION__KEY` is a deployment-critical secret.
