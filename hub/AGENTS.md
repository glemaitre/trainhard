# AGENTS (hub)

Inherits `/AGENTS.md`.

Python **import path is `trainhard`** (CLI `trainhard`, `from trainhard.sdk import Client`, `TRAINHARD_*` env). Sources live under [`hub/src/trainhard/`](src/trainhard/).

- Stack details live in [`pyproject.toml`](../pyproject.toml), [`pixi.toml`](../pixi.toml), and [`pixi.lock`](../pixi.lock); do not duplicate versions here.
- Keep FastAPI layering clear: `interfaces` (HTTP/CLI) → `domain` (rules) → `infrastructure` (DB/TP/FIT/storage); no business logic in `common`.
- Use typed Python and Pydantic models for API objects at the HTTP edge.
- Raise domain exceptions in domain/use cases; map to HTTP at the interface edge.
- Use FastAPI dependency injection for Session, Settings, and `FitFileStorage`. Do not open `session_scope()` inside route handlers.
- Add one logical Alembic migration under
  `hub/src/trainhard/infrastructure/database/migrations/`, with a working downgrade.
  Create migrations with `pixi run alembic revision` (optionally `--autogenerate`) so
  `revision` is a random Alembic id — never invent or "continue" sequential hex ids.
- Always use `logging.getLogger(__name__)`, never the root logger.
- CLI errors surface as a one-line `error: …` via Typer — do not let `RuntimeError` bubble into a traceback.
- `trainhard.sdk` talks HTTP only; it must not import domain or infrastructure.
- Do not hit live TrainingPeaks in tests. Fake `TPClient` behind the protocol.

## Package layout

```
hub/src/trainhard/
  common/            # Settings, logging — no use cases
  domain/            # identity, invitations, athletes, workouts, analytics, ingest
  infrastructure/    # database (ORM, Alembic, session), trainingpeaks, storage, crypto, fit
  interfaces/
    http/            # FastAPI factory, routers, schemas, exception handlers
    cli/             # Typer app
  sdk.py
```

Data flow: CLI or HTTP → ingest use case → `TPClient` → upsert ORM rows → FIT parse → `FitFileStorage.put` (BYTEA in `workout_files.content`). Per-second FIT records are not stored as rows; `/track` re-parses the blob.

Auth: local JWT (OAuth2 password). TrainingPeaks is optional, linked via `athletes.tp_athlete_id`. Coaches store an encrypted `Production_tpAuth` cookie. No SMTP — invite links are copied by hand.

Schema changes: Alembic revision under `migrations/versions/`. `pixi run api` (and FastAPI startup) runs `alembic upgrade head`, so a new revision is applied when the reloader restarts. Destructive reset: `pixi run db-reset`.

## Tests

Backend tests in `hub/tests/` are **integration tests** against local Postgres on `:5433`. If the cluster is already up, run `pixi run test` directly; otherwise `pixi run pg-start` first.

- Mirror the source layout under `hub/tests/`.
- Reuse fixtures in [`tests/conftest.py`](tests/conftest.py) (`client`, `session`, `test_config`).
- `TestConfig` ignores production `.env` secrets — override via fixtures.
- Prefer a subset (`pytest -k …`) while iterating; run the full suite before a PR.
