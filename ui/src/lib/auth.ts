import { ref } from "vue";
import type { Router } from "vue-router";
import { router } from "../router";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export interface UserSummary {
  id: string;
  email: string;
  first_name: string | null;
  last_name: string | null;
  email_verified: boolean;
  is_coach: boolean;
  is_athlete: boolean;
  owned_athlete_id: string | null;
  coach_athlete_ids: string[];
}

export const currentUser = ref<UserSummary | null>(null);
export const authReady = ref(false);

function apiUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE}${path}`;
}

export function isAuthenticated(): boolean {
  return currentUser.value !== null;
}

export async function logout(): Promise<void> {
  try {
    await fetch(apiUrl("/api/auth/logout"), { method: "POST", credentials: "include" });
  } catch {
    /* ignore network errors on logout */
  }
  currentUser.value = null;
}

async function parseError(resp: Response, method: string, path: string): Promise<string> {
  let msg = `${method} ${path} -> HTTP ${resp.status}`;
  try {
    const j = (await resp.json()) as { detail?: unknown };
    if (typeof j.detail === "string") msg = j.detail;
  } catch {
    /* ignore */
  }
  return msg;
}

// Two tabs must not spend the refresh token at once: it is single-use, and a second use
// trips Keycloak's reuse detection, which revokes the whole token family and signs out
// every tab on the session. Web Locks serializes refreshes across tabs of one origin, and
// a tab that waited sends the token the previous holder just rotated in, because tabs
// share one cookie jar. Browsers without Web Locks fall back to the per-page promise.
const REFRESH_LOCK = "trainhard.auth.token-refresh";
const REFRESH_TIMEOUT_MS = 30_000;

// Raw fetch, not fetchAuthed: refreshing the refresh call would recurse.
function sendRefreshRequest(): Promise<Response> {
  const controller = typeof AbortSignal.timeout === "function" ? undefined : new AbortController();
  const timeout = controller ? setTimeout(() => controller.abort(), REFRESH_TIMEOUT_MS) : undefined;
  const signal = controller?.signal ?? AbortSignal.timeout(REFRESH_TIMEOUT_MS);

  return fetch(apiUrl("/api/auth/token/refresh"), {
    method: "POST",
    credentials: "include",
    signal,
  }).finally(() => {
    if (timeout !== undefined) clearTimeout(timeout);
  });
}

// happy-dom and browsers that predate Web Locks expose no usable `navigator.locks`.
async function serializeRefresh(): Promise<Response> {
  const locks = navigator.locks as LockManager | null | undefined;
  if (typeof locks?.request !== "function") return sendRefreshRequest();
  // Web Locks holds the lock until the callback settles and resolves with its result.
  return await locks.request(REFRESH_LOCK, sendRefreshRequest);
}

// Shared in-flight refresh: parallel 401s in one tab must spend the token once.
let refreshInFlight: Promise<Response> | null = null;

function refreshAccessToken(): Promise<Response> {
  refreshInFlight ??= serializeRefresh().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

// Request bodies must be replayable: a 401 re-sends init, and a ReadableStream cannot be.
export async function fetchAuthed(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const send = () => fetch(apiUrl(path), { ...init, headers, credentials: "include" });
  let resp = await send();
  // One retry at most: a second 401 after a fresh token means logout.
  if (resp.status === 401) {
    const refresh = await refreshAccessToken();
    if (refresh.ok) {
      resp = await send();
    } else if (refresh.status !== 401) {
      // A transient failure is not a dead session; leave the cookies alone.
      throw new Error(`POST /api/auth/token/refresh -> HTTP ${refresh.status}`);
    }
  }
  if (resp.status === 401) {
    await logout();
    if (router.currentRoute.value.name !== "landing") {
      await router.push({ name: "landing" });
    }
  }
  return resp;
}

export async function loadCurrentUser(): Promise<UserSummary | null> {
  const send = () => fetch(apiUrl("/api/users/me"), { credentials: "include" });
  let resp: Response;
  try {
    resp = await send();
    // Bootstrap must not go through fetchAuthed: a logout redirect here would fight
    // the guard that is still deciding where to send the browser.
    if (resp.status === 401 && (await refreshAccessToken()).ok) {
      resp = await send();
    }
  } catch {
    currentUser.value = null;
    authReady.value = true;
    return null;
  }
  if (!resp.ok) {
    currentUser.value = null;
    authReady.value = true;
    return null;
  }
  const user = (await resp.json()) as UserSummary;
  currentUser.value = user;
  const modes = availableModes(user);
  if (modes.length === 1 && viewModeRef.value !== modes[0]) {
    setViewMode(modes[0]);
  }
  authReady.value = true;
  return user;
}

export function startLogin(successUri?: string, invitation?: string): void {
  const params = new URLSearchParams();
  params.set("success_uri", successUri ?? `${window.location.origin}/`);
  if (invitation) params.set("invitation", invitation);
  markLoginAttempt();
  window.location.assign(apiUrl(`/api/auth/login?${params.toString()}`));
}

const LAST_LOGIN_ATTEMPT_KEY = "trainhard.lastLoginAttempt";
const LOGIN_RETRY_WINDOW_MS = 10_000;

function markLoginAttempt(): void {
  try {
    sessionStorage.setItem(LAST_LOGIN_ATTEMPT_KEY, String(Date.now()));
  } catch {
    /* storage may be disabled */
  }
}

export function clearLoginAttempt(): void {
  try {
    sessionStorage.removeItem(LAST_LOGIN_ATTEMPT_KEY);
  } catch {
    /* storage may be disabled */
  }
}

export function loginJustAttempted(): boolean {
  try {
    return (
      Date.now() - Number(sessionStorage.getItem(LAST_LOGIN_ATTEMPT_KEY) ?? 0) <
      LOGIN_RETRY_WINDOW_MS
    );
  } catch {
    return true;
  }
}

/**
 * Start an automatic sign-in for a guarded route. Returns false when the IDP was
 * just tried, which means it accepts the session but the API rejects it — without
 * that check the app and the IDP would bounce the browser forever.
 */
export function requestLogin(successUri: string): boolean {
  if (loginJustAttempted()) return false;
  startLogin(successUri);
  return true;
}

export function startRegistration(successUri?: string): void {
  const params = new URLSearchParams();
  params.set("success_uri", successUri ?? `${window.location.origin}/`);
  params.set("display_registration", "true");
  window.location.assign(apiUrl(`/api/auth/login?${params.toString()}`));
}

export async function patchRoles(body: {
  is_coach?: boolean;
  is_athlete?: boolean;
}): Promise<UserSummary> {
  const resp = await fetchAuthed("/api/users/me/roles", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp, "PATCH", "/api/users/me/roles"));
  }
  const user = (await resp.json()) as UserSummary;
  currentUser.value = user;
  return user;
}

export type ViewMode = "coach" | "athlete";

const VIEW_MODE_KEY = "trainhard.viewMode";

function readStoredViewMode(): ViewMode {
  try {
    const stored = localStorage.getItem(VIEW_MODE_KEY);
    if (stored === "coach" || stored === "athlete") return stored;
  } catch {
    /* storage may be disabled */
  }
  return "coach";
}

const viewModeRef = ref<ViewMode>(readStoredViewMode());

/** Reactive view mode (coach | athlete). Updated by setViewMode(). */
export const viewMode = viewModeRef;

export function getViewMode(): ViewMode {
  return viewModeRef.value;
}

export function setViewMode(mode: ViewMode): void {
  viewModeRef.value = mode;
  try {
    localStorage.setItem(VIEW_MODE_KEY, mode);
  } catch {
    /* ignore */
  }
}

export function availableModes(user: UserSummary): ViewMode[] {
  const modes: ViewMode[] = [];
  if (user.is_coach) modes.push("coach");
  if (user.is_athlete) modes.push("athlete");
  return modes;
}

/** Effective view mode for a user, respecting single-role accounts. */
export function resolveViewMode(user: UserSummary | null): ViewMode {
  if (!user) return getViewMode();
  const modes = availableModes(user);
  if (modes.length === 0) return "coach";
  if (modes.length === 1) return modes[0];
  const stored = viewModeRef.value;
  return modes.includes(stored) ? stored : modes[0];
}

export function defaultRouteForUser(user: UserSummary): string {
  if (!user.is_coach && !user.is_athlete) return "/coach/profile";
  const mode = resolveViewMode(user);
  if (mode === "athlete") {
    if (user.owned_athlete_id) return `/athletes/${user.owned_athlete_id}`;
    if (user.is_coach) return "/coach/profile";
    return "/coach/profile";
  }
  return "/athletes";
}

function athleteIdFromPath(path: string): string | null {
  const m = /^\/athletes\/([^/?#]+)/.exec(path);
  return m ? m[1] : null;
}

export function isRouteAllowedForUser(path: string, user: UserSummary): boolean {
  const mode = resolveViewMode(user);
  if (mode === "coach") return true;
  if (path === "/athletes" || path.startsWith("/athletes?")) return false;
  const aid = athleteIdFromPath(path);
  if (aid && user.owned_athlete_id && aid !== user.owned_athlete_id) return false;
  return true;
}

export async function setViewModeAndRedirect(mode: ViewMode, r: Router): Promise<void> {
  setViewMode(mode);
  const user = currentUser.value;
  if (user) {
    await r.push(defaultRouteForUser(user));
  } else {
    await r.push({ name: "landing" });
  }
}

export async function redirectAfterAuth(r: Router, redirect?: string | null): Promise<void> {
  const user = currentUser.value;
  if (!user) {
    await r.replace({ name: "landing" });
    return;
  }
  if (redirect && isRouteAllowedForUser(redirect, user)) {
    await r.replace(redirect);
  } else {
    await r.replace(defaultRouteForUser(user));
  }
}
