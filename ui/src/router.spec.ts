import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  authReady,
  currentUser,
  defaultRouteForUser,
  setViewMode,
  type UserSummary,
} from "./lib/auth";
import { router } from "./router";

vi.mock("./views/LandingView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/RegisterView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/AcceptInviteView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/WelcomeView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/AccountView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/CoachProfileView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/AthletesView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/AthleteView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/WorkoutView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/PlannedSessionView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/RecoveryView.vue", () => ({ default: { template: "<div />" } }));
vi.mock("./views/components/ComponentsView.vue", () => ({
  default: { template: "<div />" },
}));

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

describe("role onboarding and route guard", () => {
  const baseUser: UserSummary = {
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

  const roleless: UserSummary = baseUser;
  const athlete: UserSummary = {
    ...baseUser,
    is_athlete: true,
    owned_athlete_id: "athlete-7",
  };
  const athleteWithoutWorkspace: UserSummary = {
    ...baseUser,
    is_athlete: true,
    owned_athlete_id: null,
  };
  const coach: UserSummary = { ...baseUser, is_coach: true };
  const bothRoles: UserSummary = {
    ...baseUser,
    is_coach: true,
    is_athlete: true,
    owned_athlete_id: "athlete-7",
  };

  async function visit(path: string) {
    await router.push("/register");
    await router.push(path);
    return router.currentRoute.value;
  }

  beforeEach(() => {
    authReady.value = true;
    currentUser.value = null;
    setViewMode("coach");
  });

  afterEach(() => {
    currentUser.value = null;
    authReady.value = false;
  });

  it("sends a user without a role to /welcome from every route", async () => {
    currentUser.value = roleless;

    expect(defaultRouteForUser(roleless)).toBe("/welcome");
    for (const path of [
      "/",
      "/welcome",
      "/coach/profile",
      "/account",
      "/athletes",
      "/athletes/athlete-7",
    ]) {
      const route = await visit(path);
      expect(route.name).toBe("welcome");
      expect(route.path).toBe("/welcome");
    }
  });

  it("keeps a coach on /athletes and lets them open /welcome, /account, and a workspace", async () => {
    currentUser.value = coach;

    expect(defaultRouteForUser(coach)).toBe("/athletes");
    expect((await visit("/")).path).toBe("/athletes");
    expect((await visit("/welcome")).name).toBe("welcome");
    expect((await visit("/coach/profile")).name).toBe("coach-profile");
    expect((await visit("/account")).name).toBe("account");
    expect((await visit("/athletes")).name).toBe("athletes");
    expect((await visit("/athletes/athlete-7")).path).toBe("/athletes/athlete-7");
  });

  it("sends an athlete to their own workspace and keeps them off the coach profile", async () => {
    currentUser.value = athlete;

    expect(defaultRouteForUser(athlete)).toBe("/athletes/athlete-7");
    expect((await visit("/")).path).toBe("/athletes/athlete-7");
    expect((await visit("/welcome")).name).toBe("welcome");
    expect((await visit("/coach/profile")).path).toBe("/athletes/athlete-7");
    expect((await visit("/account")).name).toBe("account");
    expect((await visit("/athletes")).path).toBe("/athletes/athlete-7");
    expect((await visit("/athletes/athlete-7")).path).toBe("/athletes/athlete-7");
    expect((await visit("/athletes/someone-else")).path).toBe("/athletes/athlete-7");
  });

  it("sends an athlete without a workspace to /welcome instead of looping on the coach profile", async () => {
    currentUser.value = athleteWithoutWorkspace;

    expect(defaultRouteForUser(athleteWithoutWorkspace)).toBe("/welcome");
    expect((await visit("/")).name).toBe("welcome");
    expect((await visit("/welcome")).name).toBe("welcome");
    expect((await visit("/coach/profile")).name).toBe("welcome");
    expect((await visit("/account")).name).toBe("account");
    expect((await visit("/athletes")).name).toBe("welcome");
  });

  it("lets a user with both roles open every guarded page and route defaults by view mode", async () => {
    currentUser.value = bothRoles;

    setViewMode("coach");
    expect(defaultRouteForUser(bothRoles)).toBe("/athletes");
    expect((await visit("/")).path).toBe("/athletes");
    expect((await visit("/welcome")).name).toBe("welcome");
    expect((await visit("/coach/profile")).name).toBe("coach-profile");
    expect((await visit("/account")).name).toBe("account");
    expect((await visit("/athletes")).name).toBe("athletes");
    expect((await visit("/athletes/athlete-7")).path).toBe("/athletes/athlete-7");

    setViewMode("athlete");
    expect(defaultRouteForUser(bothRoles)).toBe("/athletes/athlete-7");
    expect((await visit("/")).path).toBe("/athletes/athlete-7");
    expect((await visit("/welcome")).name).toBe("welcome");
    expect((await visit("/coach/profile")).name).toBe("coach-profile");
    expect((await visit("/account")).name).toBe("account");
    expect((await visit("/athletes")).path).toBe("/athletes/athlete-7");
    expect((await visit("/athletes/athlete-7")).path).toBe("/athletes/athlete-7");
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
