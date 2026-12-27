import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { InvitationCreated } from "../lib/api";
import AthleteHomeEmpty from "./AthleteHomeEmpty.vue";
import InvitationForm from "./InvitationForm.vue";

const created: InvitationCreated = {
  invitation_id: "invite-1",
  accept_url: "/invite/abc123",
  raw_token: "abc123",
  expires_at: "2099-01-01T00:00:00Z",
};

describe("AthleteHomeEmpty", () => {
  it("shows the empty home text and emits each action", async () => {
    const wrapper = mount(AthleteHomeEmpty);

    expect(wrapper.text()).toContain("No rides yet");
    expect(wrapper.text()).toContain(
      "Connect a source to fill your calendar. You can already plan workouts."
    );
    expect(wrapper.text()).toContain("Working with a coach?");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect rides")!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Plan a workout")!
      .trigger("click");

    expect(wrapper.emitted("connect-rides")).toBeTruthy();
    expect(wrapper.emitted("plan-workout")).toBeTruthy();
  });

  it("opens the invitation form and emits the created invitation", async () => {
    const wrapper = mount(AthleteHomeEmpty);

    expect(wrapper.findComponent(InvitationForm).exists()).toBe(false);
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Invite a coach")!
      .trigger("click");
    expect(wrapper.findComponent(InvitationForm).exists()).toBe(true);

    await wrapper.get('input[type="email"]').setValue("coach@example.com");
    await wrapper.get('input[type="checkbox"]').setValue(true);
    await wrapper.get("form").trigger("submit");

    expect(wrapper.emitted("submit-invitation")).toEqual([
      [{ email: "coach@example.com", canManageIntegrations: true }],
    ]);
  });

  it("shows the link to copy after the invitation is created", async () => {
    const wrapper = mount(AthleteHomeEmpty, { props: { invitationResult: created } });
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Invite a coach")!
      .trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
  });
});
