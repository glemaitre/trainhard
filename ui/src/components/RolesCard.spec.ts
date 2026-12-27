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
  it("saves the checked roles through the loader prop", async () => {
    const saveRoles = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(RolesCard, {
      props: { user, saveRoles },
    });
    await wrapper.get("button.primary").trigger("click");
    await flushPromises();
    expect(saveRoles).toHaveBeenCalledWith({ is_coach: true, is_athlete: true });
    expect(wrapper.text()).toContain("Roles updated.");
  });
});
