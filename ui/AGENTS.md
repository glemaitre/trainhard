# AGENTS (ui)

Inherits `/AGENTS.md`.

Vue 3 + TypeScript + Vite app in [`ui/`](./). The Vite dev server proxies `/api` to FastAPI on `:8000`. Browser auth uses `credentials: "include"` against the API origin.

- Smart/dumb pattern is mandatory: use stores/services only in `src/views/` (or view-private composables under `src/views/` that components never import).
- Components in `src/components/` must stay dumb and communicate through props, events, and models only. Type-only imports from `lib/api.ts` are allowed; runtime `api.*` / auth mutations are not.
- Reuse or extend components from `src/components/` before creating new UI controls.
- In `<script setup>`, keep declarations in this idiomatic order: props & emits → composable calls → injected values → refs → template refs → computed → functions → lifecycle hooks → watchers → `defineExpose`.
- Scoped CSS is mandatory; prefer nesting under one root class with short semantic names.
- Use `_theme.css` design tokens (`src/styles/_theme.css`) instead of ad-hoc values.
- Use the `--numbers-N` primitives for spacing and absolute sizes; `N` generally follows the
  pixel-equivalent size at a 16px root. Keep semantic aliases such as `--page-padding` when they
  clarify intent.
- No Pinia unless a second view must share the same client state; prefer view-local composables.
- The DEV-only `/components` view (`src/views/components/`) is a fixture playground for dumb components. To add a tab: create `ComponentsViewX.vue` next to the others, import it in `ComponentsView.vue`, and add a parentless `WorkspaceNavItem`. Do not call the API from playground tabs.
