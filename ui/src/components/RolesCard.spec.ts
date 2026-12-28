import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import RolesCard from "./RolesCard.vue";
import type { UserSummary } from "../lib/auth";

const user: UserSummary = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "coach@example.com",
  first_name: null,
  last_name: null,
  email_verified: false,
  is_coach: true,
  is_athlete: true,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

describe("RolesCard", () => {
  it("disables Save roles until a role changes, then saves the change", async () => {
    const saveRoles = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(RolesCard, {
      props: { user, saveRoles },
    });
    const save = wrapper.get("button.primary");
    expect(save.attributes("disabled")).toBeDefined();

    const checkboxes = wrapper.findAll('input[type="checkbox"]');
    await checkboxes[1].setValue(false);
    expect(save.attributes("disabled")).toBeUndefined();

    await save.trigger("click");
    await flushPromises();
    expect(saveRoles).toHaveBeenCalledWith({ is_coach: true, is_athlete: false });
    expect(wrapper.text()).toContain("Roles updated.");
  });

  it("disables Save roles again when the selection matches the saved user", async () => {
    const wrapper = mount(RolesCard, {
      props: { user, saveRoles: vi.fn() },
    });
    const save = wrapper.get("button.primary");
    const checkboxes = wrapper.findAll('input[type="checkbox"]');

    await checkboxes[0].setValue(false);
    expect(save.attributes("disabled")).toBeUndefined();
    await checkboxes[0].setValue(true);
    expect(save.attributes("disabled")).toBeDefined();
  });
});
