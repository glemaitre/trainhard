import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { router } from "../router";
import { authReady, currentUser, fetchAuthed, type UserSummary } from "./auth";

const user: UserSummary = {
  id: "user-1",
  email: "dev@trainhard.local",
  is_coach: true,
  is_athlete: false,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

function response(status: number): Response {
  return { status, ok: status >= 200 && status < 300 } as Response;
}

function stubFetch(handler: (url: string) => Response): ReturnType<typeof vi.fn> {
  const mock = vi.fn((input: string) => Promise.resolve(handler(String(input))));
  vi.stubGlobal("fetch", mock);
  return mock;
}

function isRefresh(url: string): boolean {
  return url.endsWith("/api/auth/token/refresh");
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

  it("refreshes once and retries after a 401", async () => {
    let attempts = 0;
    const fetchMock = stubFetch((url) => {
      if (isRefresh(url)) return response(200);
      attempts += 1;
      return response(attempts === 1 ? 401 : 200);
    });

    const resp = await fetchAuthed("/api/athletes");

    expect(resp.status).toBe(200);
    expect(attempts).toBe(2);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(String(fetchMock.mock.calls[1][0])).toBe("/api/auth/token/refresh");
    expect(router.currentRoute.value.name).toBe("athletes");
    expect(currentUser.value).toEqual(user);
  });

  it("logs out and lands when the refresh fails", async () => {
    const fetchMock = stubFetch((url) => (isRefresh(url) ? response(401) : response(401)));

    const resp = await fetchAuthed("/api/athletes");

    expect(resp.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(String(fetchMock.mock.calls[2][0])).toBe("/api/auth/logout");
    expect(currentUser.value).toBeNull();
    expect(router.currentRoute.value.name).toBe("landing");
  });

  it("does not refresh a second time when the retry still fails", async () => {
    let refreshes = 0;
    const fetchMock = stubFetch((url) => {
      if (isRefresh(url)) {
        refreshes += 1;
        return response(200);
      }
      if (url.endsWith("/api/auth/logout")) return response(204);
      return response(401);
    });

    const resp = await fetchAuthed("/api/athletes");

    expect(resp.status).toBe(401);
    expect(refreshes).toBe(1);
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(router.currentRoute.value.name).toBe("landing");
  });
});
