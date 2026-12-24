# AGENTS

Applies repo-wide. Child files (`trainhard/AGENTS.md`, `hub/AGENTS.md`, `ui/AGENTS.md`) add local rules.

## Workflow

- Read the closest `AGENTS.md` for the area you touch, and [`docs/`](docs/README.md) before changing behavior: [`docs/lexicon.md`](docs/lexicon.md) (one word per concept) plus the affected subsystem map in [`docs/architecture/`](docs/architecture/README.md).
- Public-API, example, and algorithm changes follow [`trainhard/AGENTS.md` → Documentation](trainhard/AGENTS.md#documentation).
- Keep `docs/architecture/` in sync: when a PR changes a subsystem's behavior, entry points, invariants, or protected boundaries, update its map in the same PR. ADRs in [`docs/adr/`](docs/adr/README.md) are reserved for major, cross-cutting decisions; do not add micro-ADRs.
- Find tooling commands in [`README.md`](README.md) and the `[tasks]` table of [`pixi.toml`](pixi.toml). Every command is a `pixi run <task>`; do not add a `justfile` or other task runner.
- This project uses **pixi** exclusively for env + dependencies; do not introduce `pip`/`venv`/`uv`/`poetry`/`conda` workflows.
- Run relevant hooks/tests locally before opening a PR (`pixi run lint`, plus `pixi run test-lib` / `pixi run test` / `pixi run ui-test` as needed). Library-only changes: `pixi run test-lib` (and `pixi run docs` if you touched public API or examples).
- PR title: `type(scope): Imperative summary`. All CI checks must pass before merge.
- Never give timelines or completion estimates unless explicitly asked.
- Avoid redundant comments that restate what obvious code already expresses.

## Layout

- `trainhard/` — standalone library, import `trainhard` (FIT/GPX parse, analytics). Rules: [`trainhard/AGENTS.md`](trainhard/AGENTS.md).
- `hub/` — application package, import `trainhard_hub` (FastAPI, CLI named `trainhard`, SDK, ingest). Rules: [`hub/AGENTS.md`](hub/AGENTS.md).
- `ui/` — Vue 3 + TypeScript + Vite app. Rules: [`ui/AGENTS.md`](ui/AGENTS.md).
- `docs/` — current-truth knowledge base: [`docs/README.md`](docs/README.md) (subsystem map, data flow, traps, tests, known limits), `docs/lexicon.md`, `docs/architecture/`, `docs/adr/`. Details live in the maps, not here. [`docs/proposals/`](docs/proposals/README.md) holds not-yet-accepted plans, which are not current truth.

## Testing

- Verify nontrivial changes with the smallest runnable check that can expose a mistake. Never weaken tests to make a change pass.
- Write non-redundant tests for observable behavior, edge cases, and regressions, not internal implementation details. Do not leave scratch tests in the repo.
- For UI changes, verify that user actions update the rendered UI and check the interaction in a real browser before sign-off.
- Never use `sleep` or fixed-duration timers (`setTimeout`, `waitForTimeout`) to wait for asynchronous work. Wait for the observable condition instead (`vi.waitFor`, `expect.poll`, Playwright auto-waiting, or an explicit event promise).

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
- Reuse existing helpers, components, and patterns before creating new ones; use the project's wrapper when it already replaces a native feature.
- Fix root causes at the shared point rather than patching individual callers.
- Change behavior and public interfaces only when required. Never trade explicit requirements, security, trust-boundary validation, data safety, accessibility, or necessary error handling for brevity.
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

## Writing Standards

Apply to prose (docs, PRs, explanations), not code behavior. Explicit user instructions and closer style guides override these defaults.

- Use concise American English, active voice, and familiar, precise words. Cut filler, repetition, idioms, and unnecessary jargon; define unfamiliar terms.
- Use one term per concept. Write procedures as direct instructions, including the condition, action, and expected result when needed.
- Keep code, commands, identifiers, product names, and technical details accurate.
