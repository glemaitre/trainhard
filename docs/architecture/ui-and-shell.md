# UI & Shell

The Vue 3 + TypeScript + Vite app in `ui/`. A client of the hub API that owns
presentation, chart series, and route guards — no domain logic beyond that.

## Owns

- **`main.ts`, `App.vue`:** `loadCurrentUser()` before mount, then the shell
  (`TopNav` + `router-view`) whose class switches to full-height, non-scrolling
  workspace layout when the route carries `meta.workspace`.
- **`router.ts`:** the route table (including `/welcome` and `/account`),
  `publicRouteNames`, the DEV-only `/components` route, and the `beforeEach` auth
  guard.
- **`lib/api.ts`:** the typed wrapper over `/api/*` — the runtime API surface.
- **`lib/auth.ts`:** `currentUser`, `authReady`, `resolveViewMode`,
  `defaultRouteForUser`, `startLogin` / `requestLogin` (with the `loginJustAttempted`
  loop guard), `loadCurrentUser`, `fetchAuthed`, `logout`.
- **`lib/*.ts`:** pure presentation helpers (`metrics`, `pmc`, `zones`,
  `blockLayout`, `meanMax`, `powerCurveWindows`, `recovery*`, `routeServices`,
  `savedRouteMap`, `timeWindow`, `format`, `markdown`, `track`, `useTrack`).
- **`composables/`:** shared composables (`useBreadcrumb`, `useChartRangeDrag`,
  `usePowerUnit`, `useStoredPlotHeight`, `useTheme`, `useWorkspaceStats`).
  **`views/`:** the smart views and their view-private composables
  (`useAppShell.ts`, `useRosterSync.ts`, `useRosterPreferences.ts`,
  `views/activities/`, `views/planning/`, `views/components/`).
- **`components/`:** the dumb components, each with a colocated `*.spec.ts`.
  `AthleteCard.vue` renders the roster card and emits sync, claim, and team
  actions without calling the API. `PhysiologyCapacityCard.vue` renders the
  unified capacity profile and lab-test actions; `RideWPrimeCard.vue` renders
  ride W′ balance, effective CP, and domain work from props.
- **`styles/_theme.css`:** the design tokens (colors, type, the `--numbers-N`
  spacing primitives).

## How it works today

1. **Bootstrap:** `main.ts` resolves the current user *before* mounting, so the
   guard never renders a half-known shell. A refresh network error or timeout resolves
   as anonymous and marks auth ready, so the app still mounts without clearing cookies
   or leaving an unhandled rejection.
2. **The guard** lets `register`, `invite`, and `components` through. `/` is
   guarded: a signed-in visitor goes to their default route, and an anonymous
   visitor goes straight to the IDP (`requestLogin`) — there is deliberately no
   intermediate login page. The `landing` route is only the fallback shown when a
   login was just attempted (within 10 s), which stops the app and IDP from
   bouncing the browser in a loop; other guarded routes still fall back to it.
   The guard sends a roleless account to `welcome`, which replaces `coach-profile`
   as the role onboarding page. Signed-in users with a role may still open
   `welcome`; both roles may open `account`, which holds the roles and API keys
   cards. The guard keeps non-coaches off `coach-profile`; an athlete-only account
   without a workspace goes to `welcome` instead of looping on `coach-profile`.
   In athlete view mode it redirects the roster and athlete routes to the user's
   own workspace.
3. **The api client** is the single place that knows URLs, headers, and shapes.
   Auth rides on the OIDC `HttpOnly` cookies, so requests send
   `credentials: "include"` against the API origin. In development the Vite server
   proxies `/api/*` to the API, keeping cookies same-origin; in production nginx
   does the same. `fetchAuthed` answers a 401 by refreshing the access token once
   (`POST /api/auth/token/refresh`) and replaying the request; it logs out and
   navigates to `/` when the refresh itself is rejected with a 401, and also when
   the replayed request still answers 401, so the guard sends the browser on to the
   IDP (or shows the landing fallback when a login was just attempted).
   `loadCurrentUser` refreshes
   and retries `/api/users/me` the same way, but stays anonymous instead of
   redirecting, because the router guard is still deciding where to send the browser.
   Every refresh runs inside the Web Lock `trainhard.auth.token-refresh`, so tabs of
   one origin never spend the single-use refresh token at once; a tab that waited for
   the lock sends the token the previous holder just rotated into the shared cookie
   jar, so the provider sees a valid token, not a reuse.
4. **Smart/dumb split:** only `views/` (or a view-private composable under
   `views/`) calls `api.*`; `components/` take props, emit events, and use models.
5. **Charts and maps** go through the existing wrappers on chart.js and leaflet.
   `lib/chartDefaults.ts` applies theme-aware tick, axis-title, axis-border, and grid
   colors to every Chart.js scale at bootstrap and on theme changes; explicit series
   colors still take precedence. A mounted chart picks up new defaults only when its
   options object is replaced, so each chart's options `computed` must depend on
   `useTheme().resolved`, as the current charts do. `ExpandableCard` preserves
   each chart wrapper's own bordered frame and legend anchor.
6. **The playground** at `/components` renders the dumb components from fixtures so
   they can be developed without a backend; it exists only in DEV builds.
7. **Sync progress survives a reload.** `AthleteView` reads the status row from
   `GET .../sync/status` on mount, rejoins a running SSE stream and its replayed
   progress, and shows interrupted or failed status on the sync button. The view owns
   all sync state and API calls.
8. **The ride page loads curves after its track.** `WorkoutView` waits for
   `useTrack` before requesting the ride power curve and the athlete power/HR
   comparison curves, so slow comparison requests do not hold up the chart.
9. **The Profile Weight card is view-fed.** `AthleteView` loads and mutates
   weight threshold events on the Profile tab; `ProfileWeightCard` only filters
   the selected time window, draws the step chart, and emits save, paging, and
   delete events.
10. **Power units stay in the views.** `usePowerUnit` persists one W/W/kg choice
    in localStorage. Views enable `perKg` only with a positive weight. `fmtPower`
    formats values already in the selected unit, while `fmtPowerWithWeight`
    converts raw watts. Unit changes clear loaded data; Performance and Profile
    reload only their visible data, and Planning does not fetch it.
11. **Profile aggregates keep their API units.** `AthleteView` requests power
    curves and FTP/MAP charts with `per_kg` when selected and drops stale replies.
    Separate watt responses feed the threshold editor. Pills, zones, and history
    use current weight.
12. **Ride power uses ride-day weight.** Overview, laps, raw charts, and *This
    ride* use the workout detail's `weight_kg`; missing weight keeps W. Only power
    comparisons refetch on a unit change, with stale-reply protection. Zone-time
    assignment stays in watts while labels are scaled.
13. **Planning and summaries preserve stored values.** Planning targets use
    current weight, and editors preserve fractional watts without emitting on a
    unit-only toggle. Embedded details receive weight from their host. Workspace
    summaries use current weight; completed-ride statistics use the completed
    workout's weight. `fmtWatts` remains only as the W branch of the formatter.
14. **The legend is the editor.** `ChartLegendSelect` opens a disclosure panel
    in place over the plot through `DropdownMenu`'s `inPlace` mode: the trigger
    slot also renders the panel title, the panel starts at the legend's position,
    is about 25rem wide (never wider than the viewport), lifts to fit when the
    legend sits near the bottom, follows content growth, scrolls inside the
    available height, and is a `role="group"` panel rather than a menu. It closes
    only through its title, Escape (returning focus to the legend), or an outside
    click. Closing by title or an outside click commits a typed date first; Escape
    discards an uncommitted date edit. Every chart legend follows the same frame:
    single time-window legends expand into a Date section (`TimeWindowSelect`:
    1/3/6/12-month segmented presets plus From/to fields that commit on Enter or
    blur, on a calendar pick, do nothing when unedited or restored, and ignore
    incomplete, reversed, or half-typed dates); color keys and toggles
    keep their contents; curve legends list one row per curve titled by its dates
    (or *This ride*) with its effort chip, and open one curve's settings at a
    time. Each open curve has a Date section with the ride count and, for power
    curves, an Effort section holding `EffortSlider`; the ride page's fixed curve
    has Effort only, and heart-rate curves have Date only. `PowerCurveWindow.afterWork`
    is stored in kJ and part of `windowIdentity`, so changing date or effort
    refetches only that curve; views convert levels (`0, 500, …` kJ or
    `0, 5, …` kJ/kg) and snap `afterWork` to the new unit's nearest level on a
    W/W/kg switch. Every curve shares the athlete's `history_max_work` scale
    from the API; levels above a curve's window `max_work` are hatched and
    unreachable, and the response's `history_max_work`/`max_work`/`total_work`
    stay in the requested work unit (`after_kj_per_kg=0` keeps kJ/kg on the
    legacy path). The ride page's fixed curve requests the workout power curve
    at its effort level and disables its slider while a track range is selected
    because that curve is computed in the browser. Ride `MetricChart` legends
    use segmented selectors for the x-axis and rolling-average smoothing;
    `WorkoutView` owns the power, heart-rate, cadence, and elevation smoothing
    state and resets it when another workout loads. On the ride page, the
    top-level cards order Overview, Power, Heart rate, Cadence, then Laps.
    Overview's expanded sections and nested sidebar items order Block layout →
    Map → Elevation, with Block layout still gated by `layoutVisible`. The
    Elevation section renders below Map in Cards mode when altitude samples
    exist; its nested sidebar item is disabled otherwise. Its filled slate ride
    curve uses metre units, the shared resizable chart height, and the route-map
    hover cursor. It is informational (`selectable=false`, `range=null`) and has
    no distribution, mean-max, lap-analysis, or range-selection UI. Selectable
    ride `MetricChart` instances own a local zoom of the selected interval. Zoom
    slices measured and overlay series to interpolated viewport bounds and keeps
    cursors, hover, and reset behavior in seconds across time and distance
    domains; manual reset preserves the selected range, while clearing it or
    selecting outside the viewport resets zoom. `useChartRangeDrag` gives
    selectable `MetricChart` and `CombinedChart` instances the same click-drag
    interval brush: a 4 px threshold, local band/readout preview,
    drop-to-commit, and cancellation without a range event, with coordinates in
    seconds across time, distance, and zoomed viewports. A single series omits
    the Curves section, and a legend without controls renders as a plain title
    instead of an empty disclosure.
15. **The standalone ride page offers Cards and Compact ride views.** A View pane
    above Contents chooses the presentation; Cards remains the default and embedded
    ride details always use Cards without the switch.
    `useCompactRide` validates and persists the chosen view, hidden curve keys, and the
    two Compact See more disclosures in `trainhard-compact-ride`, with safe fallbacks
    when localStorage is invalid or unavailable. Compact keeps Overview identical to
    Cards, including its statistics, editing, notes, Block layout, and Map (while
    Elevation moves into Ride curves). One Ride curves card stacks available
    Elevation, Power, Heart rate, and Cadence traces in that order. The card owns
    one x-axis, smoothing choice, selected range, zoom viewport, brush preview, lap
    selection, and hover time. Controlled `zoomRange` and `brushRange` props reuse
    the same viewport slicing and `useChartRangeDrag`; Cards and embedded charts keep their local
    behavior when those props are absent. Zoom interval and Reset zoom follow the
    selected range: manual reset preserves it, while clearing it or selecting outside
    the viewport resets zoom. Click-drag shows the same 4 px-threshold band/readout on
    every visible curve, commits the shared range and `RouteMap` on drop, and cancels
    without an event. Shared ticks follow the zoomed viewport in Time and Distance,
    natural y-axis widths and plot bounds stay aligned, and DOM hover cursors retain
    exact seconds. `LapAnalysisBar` intentionally keeps its full-ride domain as in
    Cards; the summary follows the selected range, an inside lap preserves zoom, and
    an outside lap resets it. Switching views or workouts resets shared zoom. Overview
    and Ride curves stay expanded in Contents. Curve entries are show/hide toggles
    with stable accessible names and `aria-pressed`, remain visible and labelled on the
    icon rail, and do not close the mobile drawer. Laps analysis reuses `LapAnalysisBar`
    above one combined `metricWindowStats` table, including NP for power. Lap selection,
    smoothing, axis, and range are transient and reset for another workout; the
    lap-by-lap Laps table, Distribution, and Mean max remain Cards-only.
16. **The Performance Durability view is view-fed.** `AthleteView` loads
    `GET .../durability` with `work_unit` and `per_kg` following the shared power
    unit (500 kJ or 5 kJ/kg levels, W or W/kg) and drops stale replies.
    `PowerDurability` renders the fan chart and the level table (percent of fresh at
    1, 5, 20, and 60 min, FTP and MAP method menus, ride counts) from that one
    response. Method choices and the row-hover highlight are local display state;
    durability estimates are never saved as thresholds. Changing the time of
    interest in the chart legend refetches once and redraws the chart and table.

17. **The welcome flow and account page are view-fed.** `WelcomeView` owns the
    athlete and coach onboarding steps: role choice (`PATCH /api/users/me/roles`),
    athlete name saved to the workspace (`PATCH /api/athletes/{id}`), TrainingPeaks
    cookie and roster (`PUT /api/users/me/tp-credentials`,
    `GET /api/users/me/tp-athletes`, `POST /api/athletes/{own id}/trainingpeaks`),
    and invitations (`POST /api/invitations`). A 409 on connect shows the claim-link
    message (E2); a successful connect starts the first sync through the sync API so
    it keeps running after the view closes. Reusable welcome steps and the roster
    picker are dumb components under `components/`; static steps live in
    `WelcomeView`. `InvitationForm` owns the email field, the optional integration
    toggle (only for `athlete_invites_coach`), the submit button, and the copyable
    link result; `WelcomeView` uses it in the athlete and coach flows.
    `AccountView` hosts the roles and API keys cards for both roles, linked from
    `UserMenu`; roles live only on `/account`.

18. **The athlete home has empty and first-sync states.** `AthleteView` checks
    `GET /api/athletes/{id}/sync/status` on mount; a running sync is rejoined
    through the existing SSE stream and shown in `SyncProgressLog` (A7). The
    owner alone sees `AthleteHomeEmpty` (A8) when the workspace has no workouts
    and no sync is running: **Connect rides** opens the integrations in
    Settings (which asks for a TrainingPeaks cookie first when none is stored),
    **Plan a workout** opens Planning, and **Invite a coach** opens the shared
    `InvitationForm` and creates an `athlete_invites_coach` invitation with a
    copyable link. Coaches and workspaces with workouts do not see it.

19. **The athlete coaching screens are view-fed.** On the athlete's own workspace,
    `AthleteView` delegates to the view-private `useCoaching` composable, which
    loads `GET /api/athletes/{id}/coaches`, `GET /api/invitations`, and
    `GET /api/invitations/received`. The profile home shows `AthleteRequests`: a
    coaching request card per `coach_invites_athlete` invitation with `is_claim`
    false (Decline, and Accept with the integration toggle off by default sent as
    `can_manage_integrations` to `POST /api/invitations/{id}/accept`), and one banner
    per coach with `integrations_requested_at` (Allow clears the request through
    `PUT /api/athletes/{id}/coaches/{coach_user_id}/integrations`, Not now through
    `DELETE /api/athletes/{id}/coaches/{coach_user_id}/integrations-request`).
    Claims (`is_claim` true) stay off the home list for #158. Settings shows
    `CoachesCard`, also listed under Settings in the Contents sidebar, to the owner
    only: the shared `InvitationForm` (`athlete_invites_coach`), active coaches from
    `GET .../coaches` with a per-coach integration switch that reverts on failure,
    and a `ConfirmDialog` remove confirmation that names the TrainingPeaks connector
    when `is_tp_connector` is true and shows the server's 409 message. Pending sent
    coach invitations from `GET /api/invitations` show the email and expiry or
    Declined; New link replaces the token through `POST /api/invitations/{id}/link`,
    Cancel (or Remove on a declined row) deletes it through
    `DELETE /api/invitations/{id}`, and both buttons wait for their request. A coach
    viewer never loads or sees the card. `SentInvitationsCard` stays on the coach
    profile, not on the athlete profile. `AcceptInviteView` renders the invitee's
    decision from `peek`: S2 for `athlete_invites_coach` (access list, Manage
    integrations only when the invitation carries it; accept sends no
    `can_manage_integrations`), S3 for a `coach_invites_athlete` coaching request
    (`is_claim` false; integration toggle sent in the accept body), L1 for a claim
    (`is_claim` true: the coach's name, the claimed workout count, and the
    "stays your coach" sentence with the integrations clause only when the coach
    link can manage integrations; Not me declines and Claim my history accepts
    with only `raw_token`), and an E3 wrong-account screen when the signed-in email
    differs from `invitee_email` (Ask for a new one, Switch account signs out with
    `logout` and returns through `startLogin`). A claim accept that returns 409
    with `blockers` replaces the card with L2 in two paragraphs: the blocker
    sentence (workout count, another data kind, or a different wording when a coach
    link is the blocker) and the "Nothing was changed" advice (for a coach link,
    remove the other coach in settings instead of asking the coach to coach the
    current account), and Back to my calendar goes to the user's own workspace
    without changing anything; a successful claim routes to the claimed workspace
    home. Expired, declined, accepted, and cancelled (peek 404) links use
    the same title/copy layout; the accepted state links a signed-in user back to
    `defaultRouteForUser`, and a signed-out visitor still gets Sign in to accept (or
    Sign in to claim for a claim). The repeated integration toggle is the shared
    `ToggleField` component.

20. **The coach home and the view-only integration state are view-fed.** The coach
    home (`AthletesView`, `/athletes`) loads `GET /api/athletes` and `GET /api/teams`
    into a responsive grid of `AthleteCard` components. A stretched `RouterLink`
    opens the athlete while the boxed `DropdownMenu` keeps settings, sync, claim,
    and team actions outside that link. Cards always show last ride and team, then
    FTP/CTL/Form chips or the empty-triage state. Send claim link creates a
    `coach_invites_athlete` invitation with `athlete_id` (no email binding) and
    reveals `CopyLink`; a pending claim offers New claim link instead of creating
    a second invitation. The toolbar persists team grouping, metric sorting, and
    direction in `localStorage`; team groups collapse and Unassigned stays last.
    Manage teams creates, renames, recolors, and deletes coach teams inline.
    `useRosterSync` drives Sync all and single-card sync through the existing SSE
    stream with three concurrent requests, per-athlete status, progress, failure
    isolation, refresh on completion, and abort on unmount. Sync all is disabled
    when no row has `can_sync`. The existing invite panel, Waiting for an answer,
    and Requests sections remain below the grid. The shared
    `WelcomeInviteAthletesStep` (`coach_invites_athlete`, no integration toggle)
    whose email form success shows C3 with `CopyLink` and Done and whose
    TrainingPeaks roster shows Linked with Open for athletes the coach already
    coaches, and Invite, or Invited, for every other entry through
    `POST /api/invitations` (and links to the coach profile when no TrainingPeaks
    cookie is stored), sent coaching requests and claim links from
    `GET /api/invitations` (accepted rows hidden; claim rows read "Claim link for
    <athlete name> · <status>" using the sent list's `athlete_display`) with New
    link, Cancel, or Remove on declined rows, and received `athlete_invites_coach`
    requests from `GET /api/invitations/received` with the shared S2 card, Accept,
    and Decline. The coach profile (`CoachProfileView`) has no Import button: it
    uses the same `WelcomeInviteAthletesStep` and shows E1 with Reconnect when the
    coach's own cookie was rejected. `AthleteSettings` and the workspace sync action
    treat `can_manage_integrations === false` as view-only: the status badges carry
    a View only tag, Connect, Disconnect, and Sync disappear, and the owner-only
    message offers **Ask for permission** (`POST .../integrations-request`), which
    reads Asked today while disabled that day and Asked on <date> with **Ask again**
    later. A coach sees the S6 roster picker wording ("Choose <athlete> in your own
    TrainingPeaks roster. Syncs will use your account.") and the Settings connector
    line ("Connected by you" or "Connected by <name>"). When the athlete detail's
    `tp_connected_by.needs_reconnect` is true, the athlete home and Settings show
    the shared E1 card: the connector gets a compact **Reconnect** (opening the
    existing cookie step and clearing the flag on save), and any other viewer sees
    "<name> must reconnect TrainingPeaks" without a button. An SSE item
    or sync result carrying `trainingpeaks_error` is shown as a notice.

21. **The workspace sidebar has one outer scroller.** `WorkspaceLayout` uses a
    224px expanded content column and places an icon-only Collapse sidebar control
    in the Contents header. It scrolls the whole left panel rather than the Contents
    independently. `useWorkspaceStats` shares the Key stats chevron state across
    workspaces and persists it in `localStorage`, open by default while preserving
    an explicit saved choice; expanding shows the `WorkspaceStatsPane` groups as
    single-column metric rows with compact spacing and the same height/opacity
    and chevron rotation timing as `ExpandableCard`.
    Folding the whole sidebar still switches the stats slot to its icon rail. The optional
    `panel-view` slot occupies the pane above Contents. Navigation items marked as
    toggles expose their pressed state and stay open in the mobile drawer; ordinary
    entries keep the existing close-on-select behavior.

22. **`AthleteView` separates Performance from Profile.** The tab bar orders
    `profile`, `performance`, and `planning` on the left with `settings` as a
    trailing icon-only gear tab on the right; `performance` remains the default
    section. Legacy `?section=` values and hash-only links resolve old analytics
    links to Performance and threshold-editing links to Profile. Performance
    hosts read-only Fitness, Power, Heart rate, and Recovery cards. Those cards
    read `power_zone_reference` and `hr_zone_reference` through `lib/zones.ts`,
    fall back to the first configured reference when anchors are unset, and
    contain no links to Profile editors. Profile hosts
    `ProfilePowerThresholdsCard`, `ProfileHrThresholdsCard` with independent
    HRmax editing, and `ProfileWeightCard`. Each threshold card places a
    right-aligned `Zones | History` toggle in the main pane and scopes *See
    more* to the active tab (threshold editors and estimation models on `Zones`,
    `ThresholdHistoryTable` only on `History`). `FtpChart` offers `Compare` plus
    per-model tabs with formulas, definitions, parameter chips, and on-curve
    annotations; `MapChart` renders the matching Pinot & Grappe model brief and
    MAP callout. The two threshold cards share `ThresholdHistoryChart` for step
    lines, while the Weight card keeps its view-fed step chart.
    `/components#thresholds` exercises both threshold cards with fixtures and no
    API calls.
23. **Zone rendering shares one engine and preserves Planning anchors.** `ESIE`
    names the MAP / %HRmax reference; legacy `grappe` input still normalizes to
    `esie`. `PowerCurveCompare` builds Coggan, ESIE, lactate, and ventilatory
    bands from `lib/zones.ts`, keeps the y-axis minimum driven by the curve
    rather than forcing `0`, scales bands and anchor lines by weight in W/kg
    mode, and omits them when weight is missing or non-positive. `WorkoutView`
    resolves date-effective thresholds for the ride day and falls back when a
    convention is unset. `WorkspaceStatsPane` shows the active power anchors,
    HRmax, any active non-ESIE HR anchors, and body weight under Thresholds,
    replacing duplicate threshold pills in card headers. Planning's
    `blockLayout.ts` remains anchored on %FTP, %MAP, and watts; TSS and IF remain
    anchored on FTP.
24. **Physiology stays view-owned and fixture-driven.** `AthleteView` owns
    capacity-model and lab-test requests, stale-response guards, mutation
    refreshes, and the dedicated threshold-application busy/error route.
    `PhysiologyCapacityCard` only renders props and emits window, unit, lab-test,
    and threshold actions. Its decomposition stacks are cumulative while
    tooltips preserve the raw aerobic/lactic/alactic slices. The profile shows
    Level 1 power-only, Level 2 threshold-anchored, or Level 3 lab-calibrated
    calibration, parameter provenance, warnings, and LT1/LT2 rounding guards.
25. **Ride W′ balance is a lazy Power tab.** `WorkoutView` adds `W′ balance`
    only to Power; Cadence and Heart rate keep their existing tabs. Selecting it
    calls `api.workoutWPrimeBalance(Number(workoutId))`, with request tokens,
    workout-id guards, and reset on workout changes; initial ride load makes no
    W′ request. `RideWPrimeCard` renders loading, error, unavailable, and
    available states, calibration and summary metrics, exact three-segment
    domain-work kJ/percent labels, warnings, and a reactive dual-axis
    `ResizablePlot` for W′ balance and effective CP. `/components#physiology`
    shows both physiology cards below one static-fixture bar with zero API calls.

## Invariants & protected boundaries

- **Smart/dumb is mandatory.** A component importing `api.*` or a store, or a
  component importing a view composable, breaks the split and makes the playground
  lie. Type-only imports from `lib/api.ts` are fine.
- **No shared store.** State lives in a view or a view-private composable; there is
  no Pinia. Adopt one only when a second view genuinely needs the same client state.
- **One refresh per token, one replay per request.** `lib/auth.ts` shares a single
  in-flight `POST /api/auth/token/refresh` across concurrent 401s, because the
  refresh token is single-use and a racing refresh revokes the whole token family,
  signing out every tab on the session. The per-page in-flight promise cannot cover
  other tabs, so the refresh itself runs under the `trainhard.auth.token-refresh`
  Web Lock: tabs of one origin refresh one at a time, and a tab that waited sends the
  refresh token the previous holder just rotated into the shared cookie jar. Where
  `navigator.locks` is missing, the refresh keeps the per-page promise and does not
  throw. The refresh aborts after 30 s using `AbortSignal.timeout`, or an
  `AbortController` timer where that API is unavailable; rejection clears the in-flight
  promise and releases the lock without logging out. The refresh and logout calls use
  raw `fetch`, never `fetchAuthed`, so
  neither can refresh itself; a request is replayed at most once, so a broken API
  cannot loop;
  and a `fetchAuthed` body must be replayable, since a `ReadableStream` cannot be
  re-sent. The retry is safe because a 401 means the handler never ran: the hub
  raises it only from `get_current_user`
  (`hub/src/trainhard_hub/interfaces/http/deps.py`), so replaying a 401'd POST
  cannot duplicate a side effect. Only a 401 from the refresh logs out; any other
  refresh failure surfaces as an error and leaves the session intact.
- **Scoped CSS is mandatory,** nested under one root class with short semantic
  names, and styled from theme tokens. Use the `--numbers-N` primitives for spacing
  and absolute sizes rather than ad-hoc values.
- **Keep the `<script setup>` declaration order:** props & emits → composable calls
  → injected values → refs → template refs → computed → functions → lifecycle hooks
  → watchers → `defineExpose`.
- **The playground never calls the API,** and every new dumb component gets a tab
  (`ComponentsViewX.vue`, imported in `ComponentsView.vue`, with a parentless
  `WorkspaceNavItem`).
- **The client formats, it does not recompute.** TSS, NP, IF, PMC, and curves come
  from the API; duplicated constants (the 0.79 FTP/MAP ratio) must move together.
- **Legends expand in place and stay mounted.** Performance power/heart-rate
  cards, Profile threshold history charts, the ride mean-max charts, and the
  Fitness–Fatigue card render one
  `ChartLegendSelect` inside the plot's selector bar. `PowerCurveCompare` takes
  `#placeholder` (loading, empty, no curve points) and `#notice` (error beside
  drawn curves); `PmcChart` takes `#placeholder` only; the legend is never swapped
  between a toolbar and the plot. Views keep the previous curve on screen only
  while a changed window loads, discard late replies from an older choice in both
  the success and failure paths, and clear a failed curve while showing its error
  inside the chart frame (each failed curve is named: its dates, or *This ride*),
  so an open legend panel stays usable. A placeholder replaces the chart only when
  no curve has points. While a curve loads, its old ride count and max work are
  hidden and its row shows a loading cue; the sidebar PMC values follow the last
  successful load and reset when the athlete changes.
  The Durability view derives percentages of fresh power and MAP-from-FTP in the
  client from the loaded response, following the same ratio.
- **Markdown is sanitized with `dompurify`,** and a relative image resolves against
  the SPA route rather than the file's folder, so previews need absolute URLs.

## Key decisions & rejected alternatives ("Why we didn't do X")

- **One `api.ts` plus `auth.ts` instead of fetch calls in components:** a single
  typed surface is what keeps the dumb components testable from fixtures.
- **View-private composables instead of Pinia:** one view owns its state today;
  a store would add indirection with nothing to share.
- **Bounded browser streams instead of a batch-sync endpoint:** roster sync
  reuses the process-owned per-athlete stream, so authorization, progress
  persistence, and single-process coordination remain in one backend path.
- **Wrappers on chart.js, leaflet, marked, and simplebar instead of raw calls or a
  second library:** one place owns theme integration, resizing, and sanitizing.
- **A DEV-only playground instead of Storybook:** components already render from
  props, so a route plus fixtures is enough and adds no dependency.
- **Route meta instead of per-view layout classes:** the shell decides overflow and
  height once, from `meta.workspace`.
- **Credentials as `HttpOnly` cookies instead of tokens in JavaScript:** the SPA
  never holds a credential, so an XSS cannot exfiltrate one.
- **A `navigator.locks` lock around the refresh instead of a `BroadcastChannel` or a
  server-side single-flight:** Web Locks serializes refreshes across tabs of one origin
  in one call, with no leader election or message protocol to race. A `BroadcastChannel`
  would still need one tab to win the role of refresher. A server-side single-flight
  would also cover non-browser clients, but it is a larger change and interacts with the
  cookie-clearing bug (#16); the browser lock fixes the reported multi-tab sign-out.
