# 0001. Library/hub boundary

Status: Accepted

## Context

The repo holds both a reusable scientific library (`trainhard`) and an
application that persists and serves ride data (`trainhard_hub`). The temptation
is to put analytics where the data is: compute curves in the ingest use case,
read the ORM from a plotting helper, or let the parser reach for a config value.

That coupling makes the library untestable without Postgres, prevents anyone
from `pip install trainhard` on its own, and turns every ORM change into a
library change.

## Decision

Keep two packages with a one-way dependency:

- `trainhard` is standalone: `fitparse`, `numpy`, and `pandas` are its only
  runtime dependencies. It has **no** FastAPI, SQLAlchemy, httpx, or
  `trainhard_hub` import, no config, no ORM models, and no external API client.
  It parses bytes and computes statistics on in-memory series.
- `trainhard_hub` imports `trainhard` (`trainhard.io`,
  `trainhard.analytics`) and owns everything else: persistence, HTTP, CLI,
  integrations, planning, and thresholds.

Rejected alternatives: one package with optional extras (wheel becomes heavy and
the boundary stops being checkable); a shared `common` package (a third home for
ambiguous code); letting the hub reimplement parsers or curve math (two
diverging definitions of TSS).

## Consequences

- The library's test suite (`pixi run test-lib`) runs with no Docker.
- The hub must convert ORM rows and blobs into plain inputs before calling the
  library. That conversion is the seam that keeps the boundary honest.
- Any analytic the UI needs must be exposed by the library (or the hub) rather
  than reimplemented in TypeScript. The exception so far is the 0.79 FTP/MAP
  ratio, which lives in the hub's `templates.py` and twice in the UI; if a third
  consumer needs it, move it into the library instead of adding a fourth copy.
- The API docs (`trainhard/doc/`, Sphinx) describe the library's public surface
  only. Hub endpoints are documented by the maps and OpenAPI.
