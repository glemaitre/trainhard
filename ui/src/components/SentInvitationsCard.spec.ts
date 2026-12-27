import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SentInvitationsCard from "./SentInvitationsCard.vue";

function invite(
  id: string,
  overrides: Partial<{ accepted_at: string | null; declined_at: string | null }> = {}
) {
  return {
    id,
    kind: "athlete_invites_coach",
    athlete_id: null,
    invitee_email: `${id}@example.com`,
    expires_at: "2099-01-01T00:00:00Z",
    accepted_at: null,
    declined_at: null,
    ...overrides,
  };
}

describe("SentInvitationsCard", () => {
  it("labels accepted, declined and pending invitations", () => {
    const wrapper = mount(SentInvitationsCard, {
      props: {
        invites: [
          invite("accepted", { accepted_at: "2026-01-01T00:00:00Z" }),
          invite("declined", { declined_at: "2026-01-01T00:00:00Z" }),
          invite("pending"),
        ],
        loading: false,
        error: null,
      },
    });

    const items = wrapper.findAll(".invite-list li");
    expect(items[0].text()).toContain("(accepted)");
    expect(items[1].text()).toContain("(declined)");
    expect(items[2].text()).toContain("(pending)");
    expect(items[1].text()).not.toContain("pending");
  });
});
