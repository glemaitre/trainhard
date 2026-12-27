import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import CoachProfileView from "./CoachProfileView.vue";

const coach: UserSummary = {
  id: "user-2",
  email: "anna@example.com",
  first_name: "Anna",
  last_name: "Costa",
  email_verified: true,
  is_coach: true,
  is_athlete: false,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

afterEach(() => {
  currentUser.value = null;
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("CoachProfileView", () => {
  it("no longer shows the roles card or the API keys card", async () => {
    currentUser.value = coach;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve(coach),
      } as Response)
    );
    vi.spyOn(api, "getCoachTpCredentials").mockResolvedValue({
      connected: false,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    });
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([]);
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const listKeys = vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/coach/profile", name: "coach-profile", component: CoachProfileView },
        { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      ],
    });
    await router.push("/coach/profile");
    await router.isReady();

    const wrapper = mount(CoachProfileView, { global: { plugins: [router] } });
    await flushPromises();

    expect(wrapper.text()).toContain("Profile");
    expect(wrapper.text()).toContain("Integrations");
    expect(wrapper.text()).toContain("Sent invitations");
    expect(wrapper.text()).not.toContain("API keys");
    expect(wrapper.text()).not.toContain("Save roles");
    expect(listKeys).not.toHaveBeenCalled();
  });

  it("offers Invite on the roster and has no Import button", async () => {
    currentUser.value = coach;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve(coach),
      } as Response)
    );
    vi.spyOn(api, "getCoachTpCredentials").mockResolvedValue({
      connected: true,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
      needs_reconnect: false,
    });
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([
      {
        tp_athlete_id: 41,
        first_name: "Léa",
        last_name: "Martin",
        email: "lea@example.com",
        workspace_id: null,
        coached_by_me: false,
      },
    ]);
    vi.spyOn(api, "listInvitations")
      .mockResolvedValueOnce([])
      .mockResolvedValue([
        {
          id: "invite-1",
          kind: "coach_invites_athlete",
          athlete_id: null,
          invitee_email: "lea@example.com",
          expires_at: "2099-01-01T00:00:00Z",
          accepted_at: null,
          declined_at: null,
          can_manage_integrations: false,
        },
      ]);
    const createInvitation = vi.spyOn(api, "createInvitation").mockResolvedValue({
      invitation_id: "invite-1",
      accept_url: "/invite/abc123",
      raw_token: "abc123",
      expires_at: "2099-01-01T00:00:00Z",
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/coach/profile", name: "coach-profile", component: CoachProfileView },
        { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      ],
    });
    await router.push("/coach/profile");
    await router.isReady();
    const wrapper = mount(CoachProfileView, { global: { plugins: [router] } });
    await flushPromises();

    expect(wrapper.text()).not.toContain("Import");
    const invite = wrapper.findAll("button").find((b) => b.text() === "Invite");
    expect(invite).toBeTruthy();
    await invite!.trigger("click");
    await flushPromises();
    expect(createInvitation).toHaveBeenCalledWith({
      kind: "coach_invites_athlete",
      invitee_email: "lea@example.com",
    });
    expect(wrapper.text()).toContain("Invited");
  });

  it("shows E1 with Reconnect when the coach's own cookie was rejected", async () => {
    currentUser.value = coach;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve(coach),
      } as Response)
    );
    vi.spyOn(api, "getCoachTpCredentials").mockResolvedValue({
      connected: true,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
      needs_reconnect: true,
    });
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([]);
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/coach/profile", name: "coach-profile", component: CoachProfileView },
        { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      ],
    });
    await router.push("/coach/profile");
    await router.isReady();
    const wrapper = mount(CoachProfileView, { global: { plugins: [router] } });
    await flushPromises();

    expect(wrapper.text()).toContain("TrainingPeaks needs a new cookie");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Reconnect")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Production_tpAuth cookie");
    expect(wrapper.text()).not.toContain("TrainingPeaks needs a new cookie");
  });
});
