import { ref } from "vue";
import type { Router } from "vue-router";
import { router } from "../router";

const TOKEN_KEY = "trainhard.token";

export interface UserSummary {
  id: string;
  email: string;
  is_coach: boolean;
  is_athlete: boolean;
  owned_athlete_id: string | null;
  coach_athlete_ids: string[];
}

export const currentUser = ref<UserSummary | null>(null);
export const authReady = ref(false);

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function logout(): void {
  setToken(null);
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

export async function fetchAuthed(path: string, init: RequestInit = {}): Promise<Response> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(path, { ...init, headers });
  if (resp.status === 401) {
    logout();
    if (router.currentRoute.value.name !== "login") {
      await router.push({
        name: "login",
        query: { redirect: router.currentRoute.value.fullPath },
      });
    }
  }
  return resp;
}

export async function loadCurrentUser(): Promise<UserSummary | null> {
  const token = getToken();
  if (!token) {
    currentUser.value = null;
    authReady.value = true;
    return null;
  }
  const resp = await fetchAuthed("/api/users/me");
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

export async function login(email: string, password: string): Promise<UserSummary> {
  const body = new URLSearchParams();
  body.set("username", email);
  body.set("password", password);
  const resp = await fetch("/api/auth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp, "POST", "/api/auth/token"));
  }
  const payload = (await resp.json()) as { access_token: string };
  setToken(payload.access_token);
  const user = await loadCurrentUser();
  if (!user) throw new Error("Login succeeded but /api/users/me failed");
  return user;
}

export async function register(
  email: string,
  password: string,
  role: "athlete" | "coach" | "both" = "athlete"
): Promise<UserSummary> {
  const resp = await fetch("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, role }),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp, "POST", "/api/auth/register"));
  }
  const payload = (await resp.json()) as { access_token: string; user: UserSummary };
  setToken(payload.access_token);
  currentUser.value = payload.user;
  authReady.value = true;
  return payload.user;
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
  const mode = resolveViewMode(user);
  if (mode === "athlete") {
    if (user.owned_athlete_id) return `/athletes/${user.owned_athlete_id}`;
    if (user.is_coach) return "/coach/profile";
    return "/login";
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
    await r.push({ name: "login" });
  }
}

export async function redirectAfterAuth(r: Router, redirect?: string | null): Promise<void> {
  const user = currentUser.value;
  if (!user) {
    await r.replace({ name: "login" });
    return;
  }
  if (redirect && isRouteAllowedForUser(redirect, user)) {
    await r.replace(redirect);
  } else {
    await r.replace(defaultRouteForUser(user));
  }
}
