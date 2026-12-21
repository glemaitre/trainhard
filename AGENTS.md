# AGENTS

Applies repo-wide. Child files (`trainhard/AGENTS.md`, `hub/AGENTS.md`, `ui/AGENTS.md`) add local rules.

## Workflow

- Read the closest `AGENTS.md` for the area you touch.
- Find tooling commands in [`README.md`](README.md) and the `[tasks]` table of [`pixi.toml`](pixi.toml). Every command is a `pixi run <task>`; do not add a `justfile` or other task runner.
- This project uses **pixi** exclusively for env + dependencies; do not introduce `pip`/`venv`/`uv`/`poetry`/`conda` workflows.
- Run relevant hooks/tests locally before opening a PR (`pixi run lint`, plus `pixi run test-lib` / `pixi run test` / `pixi run ui-test` as needed). Library-only changes: `pixi run test-lib` (and `pixi run docs` if you touched public API or examples).
- PR title: `type(scope): Imperative summary`. All CI checks must pass before merge.
- Avoid redundant comments that restate what obvious code already expresses.

## Layout

- `trainhard/` — standalone library, import `trainhard` (FIT/GPX parse, analytics). Rules: [`trainhard/AGENTS.md`](trainhard/AGENTS.md).
- `hub/` — application package, import `trainhard_hub` (FastAPI, CLI named `trainhard`, SDK, ingest). Rules: [`hub/AGENTS.md`](hub/AGENTS.md).
- `ui/` — Vue 3 + TypeScript + Vite app. Rules: [`ui/AGENTS.md`](ui/AGENTS.md).

## Coding Discipline

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

- State assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features, abstractions, or configurability beyond what was asked.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

- Don't improve adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.
- Remove imports/variables/functions that YOUR changes made unused.

Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.
