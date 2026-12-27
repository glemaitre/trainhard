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
});
