# AGENTS (trainhard library)

Inherits [`/AGENTS.md`](../AGENTS.md).

Standalone scientific Python package: parse FIT/GPX and compute ride statistics.
**No FastAPI, SQLAlchemy, httpx, or `trainhard_hub` imports.** Do not add hub
config, ORM models, or TrainingPeaks clients here.

## Layout

```
trainhard/
  src/trainhard/
    __init__.py          # public re-exports + __all__ + __version__
    io/                  # parse FIT/GPX
      _fit.py, _gpx.py, _activity.py
    analytics/           # curves, MAP/FTP, PMC
      _power_curve.py, _hr_curve.py, _pmc.py
  tests/                 # unit tests, no Postgres
  doc/                   # Sphinx
  examples/              # sphinx-gallery plot_*.py
```

- Import path is `trainhard` (`trainhard.io`, `trainhard.analytics`).
- Public names are re-exported from package `__init__.py` files and listed in `__all__`.
- Modules with a leading `_` are private; hub and examples should import the public names.
- Public functions use numpydoc (`Parameters`, `Returns`, `Examples`).
- Runtime deps stay `fitparse`, `numpy`, `pandas` only (see [`pyproject.toml`](pyproject.toml)).

## Commands

- `pixi run test-lib` — pytest under [`tests/`](tests/). Must pass without Compose.
- `pixi run docs` — Sphinx HTML under [`doc/_build/html`](doc/_build/html).

Do not invent FIT/GPX writers unless that is the task. Workout templates and
planning stay in `trainhard_hub`.
