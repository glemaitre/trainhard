import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authReady, currentUser } from "./lib/auth";
import { router } from "./router";

describe("workspace routes", () => {
  it("uses the fixed workspace shell for athlete, workout, and the components library", () => {
    expect(router.resolve("/athletes/athlete-1").meta.workspace).toBe(true);
    expect(router.resolve("/workouts/42").meta.workspace).toBe(true);
    expect(router.resolve("/athletes/athlete-1/planned-workouts/9").name).toBe("planned-session");
    expect(router.resolve("/athletes/athlete-1/planned-workouts/9").meta.workspace).toBe(true);
    expect(router.resolve("/athletes/athlete-1/recovery/2026-08-20").name).toBe("recovery-day");
    expect(router.resolve("/athletes/athlete-1/recovery/2026-08-20").meta.workspace).toBe(true);
    expect(router.resolve("/components").name).toBe("components");
    expect(router.resolve("/components").meta.workspace).toBe(true);
    expect(router.resolve("/athletes").meta.workspace).toBeUndefined();
    expect(router.resolve("/").meta.workspace).toBeUndefined();
  });
});

describe("authentication guard", () => {
  beforeEach(async () => {
    sessionStorage.clear();
    authReady.value = true;
    currentUser.value = null;
    await router.push("/register");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    currentUser.value = null;
    authReady.value = false;
  });

  it("redirects an anonymous visitor to the identity provider without a login page", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });

    await router.push("/athletes");

    expect(assign).toHaveBeenCalledTimes(1);
    const target = String(assign.mock.calls[0][0]);
    expect(target).toContain("/api/auth/login?");
    expect(target).toContain(encodeURIComponent("http://localhost:5173/athletes"));
    expect(router.hasRoute("login")).toBe(false);
  });

  it("sends an anonymous visitor on / to the identity provider", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });

    await router.push("/");

    expect(assign).toHaveBeenCalledTimes(1);
    const target = String(assign.mock.calls[0][0]);
    expect(target).toContain("/api/auth/login?");
    expect(target).toContain(encodeURIComponent("http://localhost:5173/"));
  });

  it("keeps the landing route as the fallback when the identity provider was just tried", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });
    sessionStorage.setItem("trainhard.lastLoginAttempt", String(Date.now()));

    await router.push("/");

    expect(assign).not.toHaveBeenCalled();
    expect(router.currentRoute.value.name).toBe("landing");
  });

  it("sends a stale /login bookmark to the identity provider", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });

    await router.push("/login");

    expect(assign).toHaveBeenCalledTimes(1);
    const target = String(assign.mock.calls[0][0]);
    expect(target).toContain(encodeURIComponent("http://localhost:5173/"));
  });

  it("falls back to the landing page when the identity provider was just tried", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });
    sessionStorage.setItem("trainhard.lastLoginAttempt", String(Date.now()));

    await router.push("/athletes");

    expect(assign).not.toHaveBeenCalled();
    expect(router.currentRoute.value.name).toBe("landing");
  });
});

describe("role onboarding", () => {
  afterEach(() => {
    currentUser.value = null;
    authReady.value = false;
  });

  it("sends an account without a role to the profile page", async () => {
    authReady.value = true;
    currentUser.value = {
      id: "user-1",
      email: "dev@trainhard.local",
      first_name: null,
      last_name: null,
      email_verified: false,
      is_coach: false,
      is_athlete: false,
      owned_athlete_id: null,
      coach_athlete_ids: [],
    };

    await router.push("/athletes");

    expect(router.currentRoute.value.name).toBe("coach-profile");
  });

  it("sends a roleless user on / to the profile page", async () => {
    authReady.value = true;
    currentUser.value = {
      id: "user-1",
      email: "dev@trainhard.local",
      first_name: null,
      last_name: null,
      email_verified: false,
      is_coach: false,
      is_athlete: false,
      owned_athlete_id: null,
      coach_athlete_ids: [],
    };

    await router.push("/");

    expect(router.currentRoute.value.name).toBe("coach-profile");
  });
});

describe("landing route for signed-in users", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    currentUser.value = null;
    authReady.value = false;
  });

  it("sends a signed-in coach on / to the athletes page", async () => {
    authReady.value = true;
    currentUser.value = {
      id: "user-1",
      email: "dev@trainhard.local",
      first_name: null,
      last_name: null,
      email_verified: false,
      is_coach: true,
      is_athlete: false,
      owned_athlete_id: null,
      coach_athlete_ids: [],
    };

    await router.push("/");

    expect(router.currentRoute.value.path).toBe("/athletes");
  });

  it("sends a signed-in athlete on / to their own workspace", async () => {
    authReady.value = true;
    currentUser.value = {
      id: "user-1",
      email: "dev@trainhard.local",
      first_name: null,
      last_name: null,
      email_verified: false,
      is_coach: false,
      is_athlete: true,
      owned_athlete_id: "athlete-7",
      coach_athlete_ids: [],
    };

    await router.push("/");

    expect(router.currentRoute.value.path).toBe("/athletes/athlete-7");
  });
});
