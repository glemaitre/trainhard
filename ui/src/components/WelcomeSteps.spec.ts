import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { CoachTpAthlete, InvitationCreated, InvitationSummary } from "../lib/api";
import WelcomeRoleStep from "./WelcomeRoleStep.vue";
import WelcomeNameStep from "./WelcomeNameStep.vue";
import WelcomeRidesStep from "./WelcomeRidesStep.vue";
import WelcomeCoachTpStep from "./WelcomeCoachTpStep.vue";
import WelcomeTpConnectStep from "./WelcomeTpConnectStep.vue";
import WelcomeTpChoiceStep from "./WelcomeTpChoiceStep.vue";
import WelcomeTpConflictStep from "./WelcomeTpConflictStep.vue";
import WelcomeInviteCoachStep from "./WelcomeInviteCoachStep.vue";
import WelcomeInviteAthletesStep from "./WelcomeInviteAthletesStep.vue";

const roster: CoachTpAthlete[] = [
  {
    tp_athlete_id: 1,
    first_name: "Léa",
    last_name: "Martin",
    email: "lea@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 2,
    first_name: "Tom",
    last_name: "Berg",
    email: "tom@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 3,
    first_name: "Ines",
    last_name: "Roy",
    email: null,
    workspace_id: null,
    coached_by_me: false,
  },
];

const created: InvitationCreated = {
  invitation_id: "invite-1",
  accept_url: "/invite/abc123",
  raw_token: "abc123",
  expires_at: "2099-01-01T00:00:00Z",
};

const tomPending: InvitationSummary = {
  id: "invite-2",
  kind: "coach_invites_athlete",
  athlete_id: null,
  invitee_email: "tom@example.com",
  expires_at: "2099-01-01T00:00:00Z",
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

describe("WelcomeRoleStep", () => {
  it("emits the chosen role and shows the other-role note", async () => {
    const wrapper = mount(WelcomeRoleStep, {
      props: { greetingName: "Léa", initialRole: null },
    });

    expect(wrapper.text()).toContain("Welcome, Léa. How will you use Trainhard?");
    expect(wrapper.text()).toContain("You can add the other role later.");
    const continueButton = wrapper.findAll("button").find((b) => b.text() === "Continue");
    expect(continueButton!.attributes("disabled")).toBeDefined();

    await wrapper
      .findAll("button")
      .find((b) => b.text().includes("I am an athlete"))!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Continue")!
      .trigger("click");

    expect(wrapper.emitted("choose")).toEqual([["athlete"]]);
  });
});

describe("WelcomeNameStep", () => {
  it("prefills the sign-up name and emits an edited name", async () => {
    const wrapper = mount(WelcomeNameStep, {
      props: { firstName: "Léa", lastName: "Martin" },
    });
    const inputs = wrapper.findAll("input");
    expect((inputs[0].element as HTMLInputElement).value).toBe("Léa");
    expect((inputs[1].element as HTMLInputElement).value).toBe("Martin");
    expect(wrapper.text()).toContain("Your coach will see this name.");

    await inputs[0].setValue("Léa-Anne");
    await wrapper.get("form").trigger("submit");

    expect(wrapper.emitted("save")).toEqual([[{ first_name: "Léa-Anne", last_name: "Martin" }]]);
  });
});

describe("WelcomeRidesStep", () => {
  it("offers TrainingPeaks and skip without a Wahoo tile", async () => {
    const wrapper = mount(WelcomeRidesStep);

    expect(wrapper.text()).toContain("Where are your rides?");
    expect(wrapper.text()).toContain("TrainingPeaks");
    expect(wrapper.text()).not.toContain("Wahoo");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect")!
      .trigger("click");
    expect(wrapper.emitted("connect")).toBeTruthy();
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Skip for now")!
      .trigger("click");
    expect(wrapper.emitted("skip")).toBeTruthy();
  });
});

describe("WelcomeCoachTpStep", () => {
  it("emits skip or connect", async () => {
    const wrapper = mount(WelcomeCoachTpStep);

    expect(wrapper.text()).toContain("Do your athletes use TrainingPeaks?");
    expect(wrapper.text()).toContain("Nothing is imported.");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Skip for now")!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect TrainingPeaks")!
      .trigger("click");

    expect(wrapper.emitted("skip")).toBeTruthy();
    expect(wrapper.emitted("connect")).toBeTruthy();
  });
});

describe("WelcomeTpConnectStep", () => {
  it("reveals the cookie instructions and submits a trimmed cookie", async () => {
    const wrapper = mount(WelcomeTpConnectStep, { props: { error: "Bad cookie" } });

    expect(wrapper.text()).toContain("Connect TrainingPeaks");
    expect(wrapper.text()).toContain("Bad cookie");
    expect(wrapper.text()).not.toContain("Easiest path");
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes("Show me how to find it"))!
      .trigger("click");
    expect(wrapper.text()).toContain("Easiest path");
    expect(wrapper.text()).toContain("Production_tpAuth");

    await wrapper.get('input[type="text"]').setValue("  abcdefghijkl  ");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("submit")).toEqual([["abcdefghijkl"]]);

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Back")!
      .trigger("click");
    expect(wrapper.emitted("back")).toBeTruthy();
  });
});

describe("WelcomeTpChoiceStep", () => {
  it("asks which listed athlete is the user and emits the chosen one", async () => {
    const wrapper = mount(WelcomeTpChoiceStep, { props: { athletes: roster.slice(0, 2) } });

    expect(wrapper.text()).toContain("Which of these is you?");
    expect(wrapper.text()).toContain("Léa Martin");
    expect(wrapper.text()).toContain("Tom Berg");
    await wrapper.findAll('input[type="radio"]')[1].setValue(true);
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect")!
      .trigger("click");

    expect(wrapper.emitted("choose")).toEqual([[2]]);
  });
});

describe("WelcomeTpConflictStep", () => {
  it("shows E2 and emits back or continue without rides", async () => {
    const wrapper = mount(WelcomeTpConflictStep);

    expect(wrapper.text()).toContain("A coach already keeps this TrainingPeaks history");
    expect(wrapper.text()).toContain("Ask your coach for a claim link.");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Back")!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Continue without rides")!
      .trigger("click");

    expect(wrapper.emitted("back")).toBeTruthy();
    expect(wrapper.emitted("continue")).toBeTruthy();
  });
});

describe("WelcomeInviteCoachStep", () => {
  it("emits the invitation, or skip before inviting", async () => {
    const wrapper = mount(WelcomeInviteCoachStep);

    expect(wrapper.text()).toContain("Do you have a coach?");
    await wrapper.get('input[type="email"]').setValue("coach@example.com");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("submit")).toEqual([
      [{ email: "coach@example.com", canManageIntegrations: false }],
    ]);
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Skip for now")!
      .trigger("click");
    expect(wrapper.emitted("skip")).toBeTruthy();
  });

  it("shows the copyable link and a Done button after inviting", async () => {
    const wrapper = mount(WelcomeInviteCoachStep, { props: { result: created } });

    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    expect(wrapper.findAll("button").some((b) => b.text() === "Skip for now")).toBe(false);
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Done")!
      .trigger("click");
    expect(wrapper.emitted("done")).toBeTruthy();
  });
});

describe("WelcomeInviteAthletesStep", () => {
  it("shows invited roster entries and invites the others", async () => {
    const wrapper = mount(WelcomeInviteAthletesStep, {
      props: {
        roster,
        sentInvites: [tomPending],
        invitedTpIds: [3],
      },
    });

    expect(wrapper.text()).toContain("Invite your athletes");
    expect(wrapper.text()).toContain("No email in TrainingPeaks");
    expect(wrapper.findAll(".invited-badge").map((badge) => badge.text())).toEqual([
      "Invited",
      "Invited",
    ]);
    const leaRow = wrapper.findAll(".roster-row")[0];
    await leaRow.get("button").trigger("click");
    expect(wrapper.emitted("invite")).toEqual([[roster[0]]]);
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Skip for now")!
      .trigger("click");
    expect(wrapper.emitted("skip")).toBeTruthy();
  });

  it("shows a copyable link for each created invitation and Done", async () => {
    const wrapper = mount(WelcomeInviteAthletesStep, {
      props: {
        roster,
        sentInvites: [],
        links: [{ ...created, recipient: "lea@example.com" }],
      },
    });

    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    expect(wrapper.text()).toContain("lea@example.com");
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Done")!
      .trigger("click");
    expect(wrapper.emitted("done")).toBeTruthy();
  });
});
