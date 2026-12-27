import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { InvitationCreated } from "../lib/api";
import InvitationForm from "./InvitationForm.vue";

const created: InvitationCreated = {
  invitation_id: "invite-1",
  accept_url: "/invite/abc123",
  raw_token: "abc123",
  expires_at: "2099-01-01T00:00:00Z",
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("InvitationForm", () => {
  it("submits an athlete inviting a coach with the integration toggle", async () => {
    const wrapper = mount(InvitationForm, { props: { kind: "athlete_invites_coach" } });

    expect(wrapper.text()).toContain("Coach email");
    expect(wrapper.text()).toContain("Let my coach manage my integrations");
    await wrapper.get('input[type="email"]').setValue("coach@example.com");
    await wrapper.get('input[type="checkbox"]').setValue(true);
    await wrapper.get("form").trigger("submit");

    expect(wrapper.emitted("submit")).toEqual([
      [{ email: "coach@example.com", canManageIntegrations: true }],
    ]);
  });

  it("hides the integration toggle for a coach inviting an athlete", async () => {
    const wrapper = mount(InvitationForm, { props: { kind: "coach_invites_athlete" } });

    expect(wrapper.text()).toContain("Athlete email");
    expect(wrapper.find('input[type="checkbox"]').exists()).toBe(false);
    await wrapper.get('input[type="email"]').setValue("athlete@example.com");
    await wrapper.get("form").trigger("submit");

    expect(wrapper.emitted("submit")).toEqual([
      [{ email: "athlete@example.com", canManageIntegrations: false }],
    ]);
  });

  it("requires an email before submitting", async () => {
    const wrapper = mount(InvitationForm, { props: { kind: "athlete_invites_coach" } });

    await wrapper.get("form").trigger("submit");

    expect(wrapper.emitted("submit")).toBeUndefined();
    expect(wrapper.text()).toContain("Enter an email address.");
  });

  it("shows the copyable link result", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    const wrapper = mount(InvitationForm, {
      props: { kind: "athlete_invites_coach", result: created },
    });

    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    const copy = wrapper.findAll("button").find((button) => button.text() === "Copy");
    await copy!.trigger("click");
    await flushPromises();

    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/invite/abc123`);
    expect(wrapper.text()).toContain("Copied");
  });
});
