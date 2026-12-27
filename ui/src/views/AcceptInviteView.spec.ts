import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AcceptInviteView from "./AcceptInviteView.vue";
import { api, ApiError, type InvitationPeek } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";

vi.mock("../lib/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/auth")>();
  return {
    ...actual,
    loadCurrentUser: vi.fn().mockResolvedValue(null),
    startLogin: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
  };
});

const athlete: UserSummary = {
  id: "user-1",
  email: "athlete@example.com",
  first_name: "Ada",
  last_name: "Lovelace",
  email_verified: true,
  is_coach: false,
  is_athlete: true,
  owned_athlete_id: "workspace-1",
  coach_athlete_ids: [],
};

const coach: UserSummary = {
  id: "user-2",
  email: "coach@example.com",
  first_name: "Coach",
  last_name: "Name",
  email_verified: true,
  is_coach: true,
  is_athlete: false,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

const pendingRequest: InvitationPeek = {
  kind: "coach_invites_athlete",
  inviter_name: "Coach Name",
  inviter_email: "coach@example.com",
  athlete_display: null,
  is_claim: false,
  invitee_email: athlete.email,
  expires_at: "2099-01-01T00:00:00Z",
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

const pendingCoachInvite: InvitationPeek = {
  kind: "athlete_invites_coach",
  inviter_name: "Léa Martin",
  inviter_email: "lea@example.com",
  athlete_display: "Léa Martin",
  is_claim: false,
  invitee_email: coach.email,
  expires_at: "2099-01-01T00:00:00Z",
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

async function mountView(peek: InvitationPeek | Error = pendingRequest) {
  if (peek instanceof Error) {
    vi.spyOn(api, "peekInvitation").mockRejectedValue(peek);
  } else {
    vi.spyOn(api, "peekInvitation").mockResolvedValue(peek);
  }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/invite/:token", name: "invite", component: AcceptInviteView },
      { path: "/", name: "home", component: { template: "<div />" } },
      { path: "/athletes", name: "athletes", component: { template: "<div />" } },
      {
        path: "/athletes/:athleteId",
        name: "athlete",
        component: { template: "<div />" },
      },
    ],
  });
  await router.push("/invite/token-abc");
  await router.isReady();
  const wrapper = mount(AcceptInviteView, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

function buttonTexts(wrapper: ReturnType<typeof mount>): string[] {
  return wrapper.findAll("button").map((button) => button.text());
}

beforeEach(() => {
  currentUser.value = athlete;
});

afterEach(() => {
  currentUser.value = null;
  vi.restoreAllMocks();
});

describe("AcceptInviteView invitation content", () => {
  it("shows an athlete invites a coach without the integration line", async () => {
    currentUser.value = coach;
    const { wrapper } = await mountView(pendingCoachInvite);

    expect(wrapper.text()).toContain("Léa Martin wants you as a coach");
    expect(wrapper.text()).toContain("You will be able to:");
    expect(wrapper.text()).toContain("See rides, fitness, and recovery");
    expect(wrapper.text()).toContain("Plan workouts and edit thresholds");
    expect(wrapper.text()).not.toContain("Manage integrations");
    expect(buttonTexts(wrapper)).toEqual(["Decline", "Accept"]);
  });

  it("shows the Manage integrations line when the invitation carries the permission", async () => {
    currentUser.value = coach;
    const { wrapper } = await mountView({
      ...pendingCoachInvite,
      can_manage_integrations: true,
    });

    expect(wrapper.text()).toContain("Manage integrations");
  });

  it("accepts an athlete invitation without can_manage_integrations in the body", async () => {
    currentUser.value = coach;
    const accept = vi.spyOn(api, "acceptInvitation").mockResolvedValue({ user: coach });
    const { wrapper } = await mountView(pendingCoachInvite);

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Accept")!
      .trigger("click");
    await flushPromises();

    expect(accept).toHaveBeenCalledWith({ raw_token: "token-abc" });
    expect("can_manage_integrations" in accept.mock.calls[0][0]).toBe(false);
  });

  it("accepts a coach request by link with the toggle value in the body", async () => {
    const accept = vi.spyOn(api, "acceptInvitation").mockResolvedValue({
      user: athlete,
    });
    const { wrapper, router } = await mountView(pendingRequest);

    expect(wrapper.text()).toContain("Coach Name wants to coach you");
    expect(wrapper.text()).toContain("coach@example.com");
    expect(wrapper.text()).toContain("Also let Coach Name manage my integrations");
    expect(buttonTexts(wrapper)).toEqual(["Decline", "Accept Coach Name"]);

    const toggle = wrapper.get('input[type="checkbox"]');
    expect((toggle.element as HTMLInputElement).checked).toBe(false);
    await toggle.setValue(true);
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Accept Coach Name")!
      .trigger("click");
    await flushPromises();

    expect(accept).toHaveBeenCalledWith({
      raw_token: "token-abc",
      can_manage_integrations: true,
    });
    expect(router.currentRoute.value.path).toBe("/athletes/workspace-1");
  });

  it("declines the invitation and then shows the declined state", async () => {
    const decline = vi.spyOn(api, "declineInvitation").mockResolvedValue(undefined);
    const { wrapper } = await mountView(pendingRequest);

    const button = wrapper.findAll("button").find((candidate) => candidate.text() === "Decline");
    await button!.trigger("click");
    await flushPromises();

    expect(decline).toHaveBeenCalledWith({ raw_token: "token-abc" });
    expect(wrapper.text()).toContain("This invitation was declined");
    expect(buttonTexts(wrapper)).toEqual(["Ask for a new one"]);
  });
});

describe("AcceptInviteView wrong account and end states", () => {
  it("shows the wrong-account screen with Ask for a new one and Switch account", async () => {
    const { wrapper } = await mountView({
      ...pendingRequest,
      invitee_email: "other@example.com",
    });

    expect(wrapper.text()).toContain("This invitation is for another address");
    expect(wrapper.text()).toContain("It was sent to other@example.com");
    expect(wrapper.text()).toContain("You are signed in as athlete@example.com");
    expect(buttonTexts(wrapper)).toEqual(["Ask for a new one", "Switch account"]);

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Ask for a new one")!
      .trigger("click");
    expect(wrapper.text()).toContain(
      "The person who sent this invitation can create a new link. Ask them for a new one."
    );

    const { logout, startLogin } = await import("../lib/auth");
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Switch account")!
      .trigger("click");
    await flushPromises();
    expect(logout).toHaveBeenCalled();
    expect(startLogin).toHaveBeenCalledWith(`${window.location.origin}/invite/token-abc`);
  });

  it("shows the error when switching account fails", async () => {
    const { wrapper } = await mountView({
      ...pendingRequest,
      invitee_email: "other@example.com",
    });
    const { logout } = await import("../lib/auth");
    vi.mocked(logout).mockRejectedValueOnce(new Error("Could not sign out"));

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Switch account")!
      .trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Could not sign out");
  });

  it("shows the expired state", async () => {
    const { wrapper } = await mountView({
      ...pendingRequest,
      expires_at: "2000-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation has expired");
    expect(wrapper.text()).not.toContain("Accept Coach Name");
    expect(wrapper.text()).not.toContain("Decline");
    expect(buttonTexts(wrapper)).toEqual(["Ask for a new one"]);
  });

  it("shows the cancelled state when peek returns 404", async () => {
    const { wrapper } = await mountView(new ApiError("Invitation not found", 404));

    expect(wrapper.text()).toContain("This invitation was cancelled");
    expect(wrapper.text()).not.toContain("Accept");
    expect(buttonTexts(wrapper)).toEqual(["Ask for a new one"]);
  });

  it("shows the declined state without accept or decline actions", async () => {
    const { wrapper } = await mountView({
      ...pendingRequest,
      declined_at: "2026-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation was declined");
    expect(buttonTexts(wrapper)).toEqual(["Ask for a new one"]);
  });

  it("shows the accepted state with a button back to the user's default page", async () => {
    const { wrapper, router } = await mountView({
      ...pendingRequest,
      accepted_at: "2026-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation was already accepted");
    expect(buttonTexts(wrapper)).toEqual(["Go to Trainhard"]);
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Go to Trainhard")!
      .trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/athletes/workspace-1");
  });

  it("shows no button on the accepted state when signed out", async () => {
    currentUser.value = null;
    const { wrapper } = await mountView({
      ...pendingRequest,
      accepted_at: "2026-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation was already accepted");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });

  it("keeps the signed-out Sign in to accept path and shows the error on a rejected accept", async () => {
    currentUser.value = null;
    const { startLogin } = await import("../lib/auth");
    const { wrapper } = await mountView(pendingRequest);

    expect(wrapper.text()).toContain("Sign in to accept");
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Sign in to accept")!
      .trigger("click");
    expect(startLogin).toHaveBeenCalledWith(`${window.location.origin}/invite/token-abc`);

    currentUser.value = athlete;
    vi.spyOn(api, "acceptInvitation").mockRejectedValue(
      new Error("This invitation was sent to a different email address")
    );
    const second = await mountView(pendingRequest);
    await second.wrapper
      .findAll("button")
      .find((button) => button.text().startsWith("Accept"))!
      .trigger("click");
    await flushPromises();
    expect(second.wrapper.text()).toContain(
      "This invitation was sent to a different email address"
    );
  });
});
