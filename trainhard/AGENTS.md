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
- Public API documentation follows [Documentation](#documentation).
- Runtime deps stay `fitparse`, `numpy`, `pandas`, `scipy` only (see [`pyproject.toml`](pyproject.toml)).

## Documentation

### Documentation map

- **Getting started** (`trainhard/doc/overview.rst`, `trainhard/doc/install.rst`): what the library is and how to install it; not algorithms, task walkthroughs, or API listings.
- **User guide** (`trainhard/doc/user_guide/`): how and why a method works — the algorithm, assumptions, parameters that matter, limits, and references; no API listing.
- **Examples** (`trainhard/examples/plot_*.py`, sphinx-gallery): runnable, notebook-style walkthroughs of one task each; not API listings or algorithm references.
- **API reference** (`trainhard/doc/reference/`): every public name, generated from docstrings; not hand-written guides or task walkthroughs.

- The user guide and the examples use synthetic data built in place; never real activity files.
- Document each object once at its canonical public import path: the top-level `trainhard` path when the object is re-exported there, otherwise its public `trainhard.io` or `trainhard.analytics` path. Link other public paths and aliases to the canonical page instead of generating duplicate autosummary pages. For the `parse_activity` / `parse_activity_from_bytes` alias pair, `trainhard.parse_activity` is canonical because the guides and gallery use it.

### What a PR must update

| Kind of change | Required docs |
| --- | --- |
| New or changed public function, class, or constant | Complete docstring and an API reference entry; use a `#:` doc comment for a constant. |
| New or changed algorithm, default, or assumption | The matching user-guide page. |
| New user-facing capability | A gallery example or an extension of an existing one. |
| Removed or renamed public name | Update the API reference, user guide, and examples so they no longer mention the old name. |

### Gallery rules

- Use notebook style: put a text block before each sphinx-gallery cell (`# %%`) that says what the cell shows and why it matters. End the script with a short conclusion that links the API and user-guide pages.
- Do not use `print`. Show results through native representations: end a cell with the object itself so sphinx-gallery renders the last expression's `_repr_html_` or `repr`; use a `pandas.DataFrame` for tables and figures for series.

### Docstring rules

Write public docstrings in numpydoc format:

- Start with a one-line summary in the imperative, followed by an extended description.
- Document every parameter under `Parameters` with its type, meaning, and units.
- Include `Returns`, `Raises` when relevant, and `Examples` for public functions.
  Every function exported from top-level `trainhard` needs a runnable example.
- For result dataclasses, document every field with its unit under `Attributes`.
- Document public constants with a `#:` doc comment.

### How the rules are checked

- No `print` in examples: enforced by ruff `T201` once #81 lands, which removes the examples' exemption.
- Docs build fails on warnings (`-W --keep-going`): enforced by the Sphinx configuration once #82 lands.
- Numpydoc validation and dataclass `Attributes`: enforced by the numpydoc pre-commit hook and a dataclass `Attributes` test once #83 lands.
- Docstring examples: `pixi run test-lib` collects doctests from `src/`. The
  numpydoc hook cannot scope `EX01` to top-level re-exports, so their example
  rule is documented above instead.

## Commands

- `pixi run test-lib` — pytest under [`tests/`](tests/) plus `src/` doctests.
  Must pass without Compose.
- `pixi run docs` — Sphinx HTML under [`doc/_build/html`](doc/_build/html).

Do not invent FIT/GPX writers unless that is the task. Workout templates and
planning stay in `trainhard_hub`.
