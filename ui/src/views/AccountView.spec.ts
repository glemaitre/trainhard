import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import { clearCrumb, useBreadcrumb } from "../composables/useBreadcrumb";
import AccountView from "./AccountView.vue";

const athlete: UserSummary = {
  id: "user-1",
  email: "lea@example.com",
  first_name: "Léa",
  last_name: "Martin",
  email_verified: true,
  is_coach: false,
  is_athlete: true,
  owned_athlete_id: "ws-1",
  coach_athlete_ids: [],
};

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
  clearCrumb();
  vi.restoreAllMocks();
});

describe("AccountView", () => {
  it.each([
    ["athlete", athlete],
    ["coach", coach],
  ])("shows the roles card and the API keys card for a %s", async (_label, user) => {
    const listKeys = vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    currentUser.value = user;

    const wrapper = mount(AccountView);
    await flushPromises();

    expect(listKeys).toHaveBeenCalled();
    expect(wrapper.text()).toContain("Roles");
    expect(wrapper.text()).toContain("Save roles");
    expect(wrapper.text()).toContain("API keys");
    expect(wrapper.text()).toContain("Create key");
    const checkboxes = wrapper.findAll('input[type="checkbox"]');
    expect((checkboxes[0].element as HTMLInputElement).checked).toBe(user.is_coach);
    expect((checkboxes[1].element as HTMLInputElement).checked).toBe(user.is_athlete);
  });

  it("sets the Account breadcrumb while mounted and clears it on unmount", async () => {
    vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    currentUser.value = athlete;
    const { crumb } = useBreadcrumb();

    const wrapper = mount(AccountView);
    await flushPromises();

    expect(crumb.value).toEqual({ current: "Account" });
    wrapper.unmount();
    expect(crumb.value).toBeNull();
  });

  it("shows an empty state when the account has no API keys", async () => {
    vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    currentUser.value = athlete;

    const wrapper = mount(AccountView);
    await flushPromises();

    expect(wrapper.text()).toContain("No API keys yet.");
    expect(wrapper.find(".api-key-list").exists()).toBe(false);
  });

  it("creates and revokes API keys on the account page", async () => {
    vi.spyOn(api, "listApiKeys")
      .mockResolvedValueOnce([])
      .mockResolvedValue([
        {
          id: 7,
          name: "notebook",
          created_at: "2026-12-01T00:00:00Z",
          last_used_at: null,
          expires_at: null,
        },
      ]);
    const create = vi.spyOn(api, "createApiKey").mockResolvedValue({
      id: 7,
      name: "notebook",
      created_at: "2026-12-01T00:00:00Z",
      last_used_at: null,
      expires_at: null,
      api_key: "secret-key",
    });
    const revoke = vi.spyOn(api, "revokeApiKey").mockResolvedValue(undefined);
    currentUser.value = athlete;

    const wrapper = mount(AccountView);
    await flushPromises();
    await wrapper.get(".api-key-form input").setValue("notebook");
    await wrapper.get(".api-key-form").trigger("submit");
    await flushPromises();

    expect(create).toHaveBeenCalledWith({ name: "notebook" });
    expect(wrapper.text()).toContain("secret-key");
    expect(wrapper.text()).toContain("notebook");
    const revokeButton = wrapper.findAll("button").find((b) => b.text() === "Revoke");
    await revokeButton!.trigger("click");
    await flushPromises();
    expect(revoke).toHaveBeenCalledWith(7);
  });
});
