import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AcceptInviteView from "./AcceptInviteView.vue";
import { api } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";

vi.mock("../lib/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/auth")>();
  return {
    ...actual,
    loadCurrentUser: vi.fn().mockResolvedValue(null),
    startLogin: vi.fn(),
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

const pendingPeek: {
  kind: string;
  inviter_name: string | null;
  inviter_email: string | null;
  athlete_display: string | null;
  invitee_email: string | null;
  expires_at: string;
  accepted_at: string | null;
  declined_at: string | null;
  can_manage_integrations: boolean;
} = {
  kind: "coach_invites_athlete",
  inviter_name: "Coach Name",
  inviter_email: "coach@example.com",
  athlete_display: null,
  invitee_email: athlete.email,
  expires_at: "2099-01-01T00:00:00Z",
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

async function mountView(peek = pendingPeek) {
  vi.spyOn(api, "peekInvitation").mockResolvedValue(peek);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/invite/:token", name: "invite", component: AcceptInviteView },
      { path: "/", name: "home", component: { template: "<div />" } },
    ],
  });
  await router.push("/invite/token-abc");
  await router.isReady();
  const wrapper = mount(AcceptInviteView, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  currentUser.value = athlete;
});

afterEach(() => {
  currentUser.value = null;
  vi.restoreAllMocks();
});

describe("AcceptInviteView", () => {
  it("offers Accept and Decline to a signed-in invitee on a pending invitation", async () => {
    const { wrapper } = await mountView();

    expect(wrapper.text()).toContain("Coach invited you to join a workspace");
    expect(wrapper.text()).toContain("Signed in as athlete@example.com");
    expect(wrapper.findAll("button").map((button) => button.text())).toEqual([
      "Accept as athlete@example.com",
      "Decline",
    ]);
  });

  it("shows the declined state without buttons", async () => {
    const { wrapper } = await mountView({
      ...pendingPeek,
      declined_at: "2026-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation was declined.");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });

  it("shows the expired state without buttons", async () => {
    const { wrapper } = await mountView({
      ...pendingPeek,
      expires_at: "2000-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation has expired.");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });

  it("shows the already accepted state without buttons", async () => {
    const { wrapper } = await mountView({
      ...pendingPeek,
      accepted_at: "2026-01-01T00:00:00Z",
    });

    expect(wrapper.text()).toContain("This invitation was already accepted.");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });

  it("shows the error and signed-in email when accept is forbidden", async () => {
    vi.spyOn(api, "acceptInvitation").mockRejectedValue(
      new Error("This invitation was sent to a different email address")
    );
    const { wrapper } = await mountView();

    const accept = wrapper.findAll("button").find((button) => button.text().startsWith("Accept"));
    await accept!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("This invitation was sent to a different email address");
    expect(wrapper.text()).toContain("Signed in as athlete@example.com");
  });

  it("declines the invitation and then shows the declined state", async () => {
    const decline = vi.spyOn(api, "declineInvitation").mockResolvedValue(undefined);
    const { wrapper } = await mountView();

    const button = wrapper.findAll("button").find((candidate) => candidate.text() === "Decline");
    await button!.trigger("click");
    await flushPromises();

    expect(decline).toHaveBeenCalledWith({ raw_token: "token-abc" });
    expect(wrapper.text()).toContain("This invitation was declined.");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });
});
