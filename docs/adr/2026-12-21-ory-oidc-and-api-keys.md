# 0005. Ory OIDC for the browser, API keys for scripts

Status: Superseded by 2026-12-21-keycloak-oidc-and-api-keys.md

## Context

The app needs sign-in for two very different clients: a browser SPA that must not
hold credentials in JavaScript, and scripts/notebooks that call the API with no
browser and no cookie jar. It also needs invitations, since accounts are created
by coaches and athletes rather than open registration — but there is no SMTP
infrastructure to send them.

## Decision

- **Browser login goes through Ory Hydra (OAuth2/OIDC), with Ory Kratos owning
  identities and passwords.** The API is an OIDC client: it redirects to Hydra,
  handles `/api/auth/callback`, and stores tokens in `HttpOnly` cookies
  (`access_token`, `refresh_token`). JavaScript never sees a token.
- **The OIDC `sub` is the local `users.id`** (a UUID). First login provisions the
  row (`provision_user_from_oidc`) and refuses to merge two identities onto one
  email.
- **Every request re-checks the token with the provider.** Signature and issuer
  are verified against Hydra's JWKS, then the token is introspected through
  Hydra's admin API, so revocation takes effect immediately rather than at expiry.
  Audience is intentionally not verified.
- **Logout revokes both tokens *and* deletes the Kratos session**, because
  revoking tokens alone leaves the session alive and the next authorization
  request silently mints new ones without asking for credentials.
- **Scripts use local API keys**, format `base64(uuid):base64(random)`, sent as
  `X-API-Key` or `Bearer`. Only an argon2 hash is stored, the cleartext is shown
  once, and revocation is a soft delete.
- **Invitations are tokens, not emails.** A single-use token (SHA-256 hashed at
  rest, seven-day expiry, optional bound email) becomes a coach link or a claim
  of the workspace on acceptance. The accept URL is copied and handed over by hand.

Rejected alternatives: local passwords (rebuilding what Kratos already does, plus
reset and lockout flows); JWT-only validation without introspection (revocation
would lag until expiry, which is unacceptable for a shared deployment); API keys
as the browser credential (a long-lived secret in JS); magic-link email (no SMTP);
open registration (accounts are invite-driven).

## Consequences

- Browser calls need `credentials: "include"` and an origin-exact CORS policy with
  `allow_credentials = true`; `*` is not an option.
- Every request costs one provider round trip for introspection. An unreachable
  provider fails the token check closed, but an **empty** `idp.admin_url` skips
  introspection altogether and accepts any correctly signed token — that
  configuration is for throwaway setups only.
- Invitations expire silently when nobody passes the link on — an accepted limit,
  not a bug.
- OIDC discovery and JWKS are process-cached, so tests that change IDP settings
  must clear those caches as well as the settings cache.
