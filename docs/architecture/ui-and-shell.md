# UI & Shell

The Vue 3 + TypeScript + Vite app in `ui/`. It is a client of the hub API and
holds no domain logic of its own beyond presentation, chart series, and route
guards.

## Layout

```
ui/src/
  main.ts               # loadCurrentUser(), then mount
  App.vue               # TopNav + router-view; workspace mode toggles page scroll
  router.ts             # routes, meta.workspace, beforeEach auth guard
  lib/
    api.ts              # the only runtime API surface (typed wrapper over /api/*)
    auth.ts             # currentUser, view mode, login redirect, logout
    <feature>.ts        # pure helpers: metrics, pmc, zones, blockLayout, …
  composables/          # shared composables (useBreadcrumb, useStoredPlotHeight, useTheme)
  components/           # dumb components, one *.spec.ts each
  views/                # smart views + view-private composables
  styles/_theme.css     # design tokens
```

State lives in `views/` or in composables under `views/`
(`useAppShell.ts`, plus `views/planning/`, `views/activities/`). **There is no
Pinia** and no shared store: adopt one only when a second view genuinely needs
the same client state.

## Rules that are not negotiable

- **Smart/dumb is mandatory.** Only `src/views/` (or view-private composables
  under `src/views/`) may call `api.*` or auth mutations. Components in
  `src/components/` communicate through props, events, and models; type-only
  imports from `lib/api.ts` are fine, runtime calls are not.
- **Reuse before creating a control.** Extend an existing component from
  `src/components/` before adding a new one, and keep the playground tab in sync.
- **Scoped CSS is mandatory**, nested under one root class with short semantic
  names, ordered by stylelint's idiomatic order.
- **Use theme tokens** from `src/styles/_theme.css`, never ad-hoc values. Use the
  `--numbers-N` primitives for spacing and absolute sizes (`N` roughly tracks the
  pixel-equivalent size at a 16px root, with `--numbers-1` a 0.125rem hairline);
  keep semantic aliases such as `--page-padding` when they clarify intent.
- **In `<script setup>`, keep this declaration order:** props & emits →
  composable calls → injected values → refs → template refs → computed →
  functions → lifecycle hooks → watchers → `defineExpose`.
- **Charts go through the existing wrappers** (`CombinedChart`, `PmcChart`,
  `MetricChart`, `PowerCurveCompare`, `PlannedRouteElevationChart`, …) on
  chart.js; maps go through `leaflet` wrappers such as `RouteMap`. Do not add a
  second charting or map library.

## Routing and the shell

`main.ts` resolves the current user *before* mounting, so the guard never
renders a half-known shell. `router.beforeEach` then:

- loads the user on first navigation, and lets `publicRouteNames`
  (`landing`, `register`, `invite`, `components`) through;
- redirects an unauthenticated visitor straight to the IDP (`requestLogin`),
  falling back to the landing page if a login redirect was already attempted
  within the last 10 s (`loginJustAttempted`) — there is deliberately **no
  intermediate login page**, and that guard prevents an IDP redirect loop;
- sends a freshly provisioned account with no role to `coach-profile`, since
  the roles card there is the only way to pick one;
- hides `coach-profile` from non-coaches, and in athlete view mode redirects the
  roster and athlete routes to the user's own workspace. Other workspace routes
  (`workout`, `planned-session`, `recovery-day`) are not pinned client-side; the
  API is what refuses someone else's data.

`meta.workspace = true` opts a route into full-height, non-scrolling workspace
layout (`App.vue` switches `overflow`/height on the shell class). The DEV-only
`/components` route is registered from `import.meta.env.DEV`, so the playground
does not exist in production builds.

## The api client

`lib/api.ts` is the single place that knows URLs, headers, and shapes. Views call
it; components do not. Browser auth rides on the OIDC `HttpOnly` cookies, so
requests need `credentials: "include"` against the API origin
(`VITE_API_BASE_URL`). In development the Vite dev server proxies `/api/*` to
the API (`VITE_API_PROXY_TARGET`, default `127.0.0.1:8000`), which keeps cookies
same-origin; in production nginx does the same (see `docker/ui`).

## The component playground

`/components` is a DEV-only fixture playground for dumb components. To add a tab:
create `ComponentsViewX.vue` next to the others, import it in `ComponentsView.vue`,
and add a parentless `WorkspaceNavItem`. Playground tabs must not call the API.

## Tests

Vitest with `happy-dom` and `css: true`, specs colocated as `*.spec.ts` next to
the code. Component tests assert what the user sees after an action — the
rendered UI and emitted events — rather than internal state. For asynchronous
work, wait on the observable condition (`vi.waitFor`, `expect.poll`), never on a
timer. `pixi run ui-test` runs the suite; `npm run type-check` is part of
pre-commit and CI.

## Commands

| Task                  | Command                                             |
| --------------------- | --------------------------------------------------- |
| Install deps          | `pixi run ui-install`                               |
| Dev server            | `pixi run ui` (port 5173; the Orca workspace uses 5177) |
| Production build      | `pixi run ui-build` → `ui/dist/`                    |
| Unit tests            | `pixi run ui-test`                                  |
| Format / lint / types | `npm run format`, `npm run lint`, `npm run style-lint`, `npm run type-check` in `ui/` |

The first three **rewrite files** (`--write` / `--fix`); only `type-check` is
read-only.

## Traps

- Never inline an API call in a component to "save a prop". It breaks the
  smart/dumb split and makes the playground lie.
- Do not store derived numbers in the client that the API already computes
  (TSS, NP, IF, PMC, curves); the UI formats, it does not recompute.
- Cross-check duplicated constants rather than letting them drift. The FTP/MAP
  ratio 0.79 lives in three places: `FTP_OVER_MAP` in `ui/src/lib/blockLayout.ts`,
  `MAP_FROM_FTP_RATIO` in `ui/src/lib/zones.ts`, and `FTP_OVER_MAP` in the hub's
  `domain/workouts/templates.py`. None of them is in the `trainhard` library.
- A relative image in a Markdown preview resolves against the SPA route, not the
  file's folder. Render absolute URLs.
- Markdown is sanitized with `dompurify`; do not bypass it.
