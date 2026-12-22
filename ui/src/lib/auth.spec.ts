import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { router } from "../router";
import { authReady, currentUser, fetchAuthed, loadCurrentUser, type UserSummary } from "./auth";

const user: UserSummary = {
  id: "user-1",
  email: "dev@trainhard.local",
  is_coach: true,
  is_athlete: false,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

const REFRESH_URL = "/api/auth/token/refresh";
const LOGOUT_URL = "/api/auth/logout";
const ME_URL = "/api/users/me";

function response(status: number): Response {
  return { status, ok: status >= 200 && status < 300 } as Response;
}

function jsonResponse(status: number, body: unknown): Response {
  return { ...response(status), json: () => Promise.resolve(body) } as Response;
}

type FetchHandler = (url: string, init?: RequestInit) => Response | Promise<Response>;

function stubFetch(handler: FetchHandler): ReturnType<typeof vi.fn> {
  const mock = vi.fn((input: string, init?: RequestInit) =>
    Promise.resolve(handler(String(input), init))
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

function callsTo(mock: ReturnType<typeof vi.fn>, url: string): [string, RequestInit?][] {
  return mock.mock.calls.filter((call) => String(call[0]) === url) as [string, RequestInit?][];
}

function didLogout(mock: ReturnType<typeof vi.fn>): boolean {
  return callsTo(mock, LOGOUT_URL).length > 0;
}

// Two tabs are two module instances, so each gets its own `refreshInFlight`.
function freshTab(): Promise<typeof import("./auth")> {
  vi.resetModules();
  return import("./auth");
}

// Minimal Web Locks: exclusive per name, FIFO, released when the callback settles.
function stubWebLocks(): ReturnType<typeof vi.fn> {
  const chains = new Map<string, Promise<unknown>>();
  const request = vi.fn((name: string, run: () => Promise<Response>) => {
    const previous = chains.get(name) ?? Promise.resolve();
    const next = previous.then(run);
    chains.set(
      name,
      next.then(
        () => undefined,
        () => undefined
      )
    );
    return next;
  });
  vi.stubGlobal("navigator", { locks: { request } });
  return request;
}

describe("fetchAuthed", () => {
  beforeEach(async () => {
    authReady.value = true;
    currentUser.value = user;
    await router.push("/athletes");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    currentUser.value = null;
    authReady.value = false;
  });

  it("refreshes once and replays the request after a 401", async () => {
    const init: RequestInit = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "tempo" }),
    };
    let attempts = 0;
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) return response(200);
      attempts += 1;
      return response(attempts === 1 ? 401 : 200);
    });

    const resp = await fetchAuthed("/api/athletes", init);

    expect(resp.status).toBe(200);
    expect(attempts).toBe(2);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(callsTo(fetchMock, REFRESH_URL)[0][1]).toMatchObject({
      method: "POST",
      credentials: "include",
    });
    // The retry replays the same method, headers, body and credentials.
    expect(fetchMock.mock.calls[2][1]).toEqual(fetchMock.mock.calls[0][1]);
    expect(router.currentRoute.value.name).toBe("athletes");
    expect(currentUser.value).toEqual(user);
  });

  it("logs out and lands when the refresh is rejected", async () => {
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) return response(401);
      if (url === LOGOUT_URL) return response(204);
      return response(401);
    });

    const resp = await fetchAuthed("/api/athletes");

    expect(resp.status).toBe(401);
    expect(fetchMock.mock.calls.map((call) => String(call[0]))).toEqual([
      "/api/athletes",
      REFRESH_URL,
      LOGOUT_URL,
    ]);
    expect(currentUser.value).toBeNull();
    expect(router.currentRoute.value.name).toBe("landing");
  });

  it("does not log out when the refresh fails for a non-auth reason", async () => {
    const fetchMock = stubFetch((url) => (url === REFRESH_URL ? response(503) : response(401)));

    await expect(fetchAuthed("/api/athletes")).rejects.toThrow("HTTP 503");

    expect(didLogout(fetchMock)).toBe(false);
    expect(currentUser.value).toEqual(user);
    expect(router.currentRoute.value.name).toBe("athletes");
  });

  it("shares one refresh across parallel 401s", async () => {
    let requests = 0;
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) return response(200);
      requests += 1;
      return response(requests <= 2 ? 401 : 200);
    });

    const [first, second] = await Promise.all([
      fetchAuthed("/api/athletes"),
      fetchAuthed("/api/athletes"),
    ]);

    expect([first.status, second.status]).toEqual([200, 200]);
    expect(callsTo(fetchMock, REFRESH_URL)).toHaveLength(1);
    expect(didLogout(fetchMock)).toBe(false);
    expect(currentUser.value).toEqual(user);
    expect(router.currentRoute.value.name).toBe("athletes");
  });

  it("does not refresh a second time when the retry still fails", async () => {
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) return response(200);
      if (url === LOGOUT_URL) return response(204);
      return response(401);
    });

    const resp = await fetchAuthed("/api/athletes");

    expect(resp.status).toBe(401);
    expect(callsTo(fetchMock, REFRESH_URL)).toHaveLength(1);
    expect(fetchMock.mock.calls.map((call) => String(call[0]))).toEqual([
      "/api/athletes",
      REFRESH_URL,
      "/api/athletes",
      LOGOUT_URL,
    ]);
    expect(router.currentRoute.value.name).toBe("landing");
  });
});

describe("loadCurrentUser", () => {
  beforeEach(() => {
    authReady.value = true;
    currentUser.value = null;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    currentUser.value = null;
    authReady.value = false;
  });

  it("refreshes once and retries before treating a 401 as anonymous", async () => {
    let meCalls = 0;
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) return response(200);
      if (url === ME_URL) {
        meCalls += 1;
        return meCalls === 1 ? response(401) : jsonResponse(200, user);
      }
      return response(404);
    });

    await expect(loadCurrentUser()).resolves.toEqual(user);

    expect(meCalls).toBe(2);
    expect(callsTo(fetchMock, REFRESH_URL)).toHaveLength(1);
    expect(didLogout(fetchMock)).toBe(false);
    expect(currentUser.value).toEqual(user);
  });

  it("stays anonymous when the refresh is rejected", async () => {
    const fetchMock = stubFetch(() => response(401));

    await expect(loadCurrentUser()).resolves.toBeNull();

    expect(didLogout(fetchMock)).toBe(false);
    expect(currentUser.value).toBeNull();
  });
});

describe("cross-tab refresh", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("serializes refreshes from two tabs: the second waits for the first", async () => {
    const lockRequest = stubWebLocks();
    const events: string[] = [];
    let refreshCalls = 0;
    let dataCalls = 0;
    let releaseFirst!: () => void;
    const firstRefresh = new Promise<Response>((resolve) => {
      releaseFirst = () => resolve(response(200));
    });
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) {
        refreshCalls += 1;
        events.push("refresh-start");
        const done = refreshCalls === 1 ? firstRefresh : Promise.resolve(response(200));
        return done.then((resp) => {
          events.push("refresh-end");
          return resp;
        });
      }
      dataCalls += 1;
      return response(dataCalls <= 2 ? 401 : 200);
    });

    const tabA = await freshTab();
    const tabB = await freshTab();
    const pending = [tabA.fetchAuthed("/api/athletes"), tabB.fetchAuthed("/api/athletes")];

    // Tab B has asked for the lock, so it is queued behind tab A and has not refreshed.
    await vi.waitFor(() => expect(lockRequest).toHaveBeenCalledTimes(2));
    expect(callsTo(fetchMock, REFRESH_URL)).toHaveLength(1);

    releaseFirst();
    const [a, b] = await Promise.all(pending);

    expect([a.status, b.status]).toEqual([200, 200]);
    expect(events).toEqual(["refresh-start", "refresh-end", "refresh-start", "refresh-end"]);
  });

  it("keeps the per-page refresh when navigator.locks is unavailable", async () => {
    vi.stubGlobal("navigator", { locks: undefined });
    let refreshCalls = 0;
    let dataCalls = 0;
    let releaseFirst!: () => void;
    const firstRefresh = new Promise<Response>((resolve) => {
      releaseFirst = () => resolve(response(200));
    });
    const fetchMock = stubFetch((url) => {
      if (url === REFRESH_URL) {
        refreshCalls += 1;
        return refreshCalls === 1 ? firstRefresh : response(200);
      }
      dataCalls += 1;
      return response(dataCalls <= 2 ? 401 : 200);
    });

    const tabA = await freshTab();
    const tabB = await freshTab();
    const pending = [tabA.fetchAuthed("/api/athletes"), tabB.fetchAuthed("/api/athletes")];

    // Nothing serializes the tabs and nothing throws: both spend a token at once.
    await vi.waitFor(() => expect(callsTo(fetchMock, REFRESH_URL)).toHaveLength(2));
    releaseFirst();

    const [a, b] = await Promise.all(pending);

    expect([a.status, b.status]).toEqual([200, 200]);
  });

  it("takes the lock for the loadCurrentUser refresh too", async () => {
    const lockRequest = stubWebLocks();
    let meCalls = 0;
    stubFetch((url) => {
      if (url === REFRESH_URL) return response(200);
      meCalls += 1;
      return meCalls === 1 ? response(401) : jsonResponse(200, user);
    });

    const tab = await freshTab();

    await expect(tab.loadCurrentUser()).resolves.toEqual(user);
    expect(lockRequest).toHaveBeenCalledTimes(1);
  });
});
