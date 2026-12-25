# AGENTS (hub)

Inherits `/AGENTS.md`.

Python **import path is `trainhard_hub`**. The product CLI remains `trainhard`.
Sources live under [`hub/src/trainhard_hub/`](src/trainhard_hub/).
Activity parsing and ride statistics live in the `trainhard` library
(`trainhard.io`, `trainhard.analytics`). Import those; do not copy parsers or
curve math back into this package.

- Stack details live in [`hub/pyproject.toml`](pyproject.toml), [`pixi.toml`](../pixi.toml), and [`pixi.lock`](../pixi.lock); do not duplicate versions here.
- Keep FastAPI layering clear: `interfaces` (HTTP/CLI) → `domain` (rules) → `infrastructure` (DB/TP/storage); no business logic in `common`.
- Use typed Python and Pydantic models for API objects at the HTTP edge.
- Raise domain exceptions in domain/use cases; map to HTTP at the interface edge.
- Use FastAPI dependency injection for Session, Settings, and `FitFileStorage`. Do not open `session_scope()` inside route handlers.
- Add one logical Alembic migration under
  `hub/src/trainhard_hub/infrastructure/database/migrations/`, with a working downgrade.
  Create migrations with `pixi run alembic revision` (optionally `--autogenerate`) so
  `revision` is a random Alembic id — never invent or "continue" sequential hex ids.
- Always use `logging.getLogger(__name__)`, never the root logger.
- CLI errors surface as one `error: …` line per problem via Typer — do not let `RuntimeError` bubble into a traceback.
- `trainhard_hub.sdk` talks HTTP only; it must not import domain or infrastructure.
- Do not hit live TrainingPeaks in tests. Fake `TPClient` behind the protocol.

## Package layout

```
hub/src/trainhard_hub/
  common/            # Settings, logging — no use cases
  devtools/          # dev and demo-data tooling; the generator has no database access
  domain/            # identity, invitations, athletes, workouts, ingest, planning
  infrastructure/    # database (ORM, Alembic, session), trainingpeaks, storage, crypto
  interfaces/
    http/            # FastAPI factory, routers, schemas, exception handlers
    cli/             # Typer app
  sdk.py
```

Data flow: CLI or HTTP → ingest use case → `TPClient` → upsert ORM rows → `trainhard.io` parse → `FitFileStorage.put` (BYTEA in `workout_files.content`, or an object in S3). Per-second FIT records are not stored as rows; default `/track` reads the stored track cached on the ride, while cache misses and non-default point counts parse the workout file.

Auth: OIDC (Keycloak) with HttpOnly cookies, plus user API keys. TrainingPeaks is optional, linked via `athletes.tp_athlete_id`. Coaches store an encrypted `Production_tpAuth` cookie. No SMTP — invite links are copied by hand.

Schema changes: Alembic revision under `migrations/versions/`. When
`Settings.env` is `local` or `test`, API startup runs `alembic upgrade head`, but
skips (does not stamp) unfinished revisions whose `upgrade()` is still `pass` or
`raise NotImplementedError`. In any other environment, startup only checks the
database revision and refuses a mismatch; run `trainhard db init` separately.
Fill in `upgrade()` before expecting the new schema. `pixi run clean` preserves
volumes. For a destructive reset, stop the app and drop only the selected database
explicitly as documented in the README's "Worktree databases" section.

## Tests

Backend tests in `hub/tests/` are **integration tests** against Postgres on `:5435`. Start the Compose stack (`pixi run up`) first.

- Mirror the source layout under `hub/tests/`.
- Reuse fixtures in [`tests/conftest.py`](tests/conftest.py) (`client`, `session`, `test_config`, `make_user`).
- Tests point `TRAINHARD_CONFIG_FILE` at a missing file so they do not read
  `hub/config.toml`, and set `TRAINHARD__ENV=test` so `hub/config.local.toml` is skipped.
- Library unit tests: `pixi run test-lib` (no Compose).
- Prefer a subset (`pytest -k …`) while iterating; run the full suite before a PR.
