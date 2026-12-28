import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type InvitationSummary, type ReceivedInvitation } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import AthletesView from "./AthletesView.vue";

const coach: UserSummary = {
  id: "coach-1",
  email: "anna@example.com",
  first_name: "Anna",
  last_name: "Costa",
  email_verified: true,
  is_coach: true,
  is_athlete: false,
  owned_athlete_id: null,
  coach_athlete_ids: [],
};

const athlete = {
  athlete_id: "athlete-1",
  tp_athlete_id: 4242,
  first_name: "Léa",
  last_name: "Martin",
  email: "lea@example.com",
  workout_count: 12,
  has_owner: true,
};

const importedAthlete = {
  athlete_id: "athlete-imported",
  tp_athlete_id: null,
  first_name: "Marc",
  last_name: "Dubois",
  email: null,
  workout_count: 1204,
  has_owner: false,
};

const futureExpiry = new Date(Date.now() + 6 * 86_400_000 - 60_000).toISOString();
const pastExpiry = new Date(Date.now() - 86_400_000).toISOString();

const pending: InvitationSummary = {
  id: "invite-pending",
  kind: "coach_invites_athlete",
  athlete_id: null,
  invitee_email: "lea@example.com",
  expires_at: futureExpiry,
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

const expired: InvitationSummary = {
  ...pending,
  id: "invite-expired",
  invitee_email: "old@example.com",
  expires_at: pastExpiry,
};

const declined: InvitationSummary = {
  ...pending,
  id: "invite-declined",
  invitee_email: "tom@example.com",
  declined_at: pastExpiry,
};

const claim: InvitationSummary = {
  ...pending,
  id: "invite-claim",
  athlete_id: "athlete-1",
  athlete_display: "Léa Martin",
  invitee_email: "claim@example.com",
};

const importedClaim: InvitationSummary = {
  ...pending,
  id: "claim-imported",
  athlete_id: "athlete-imported",
  athlete_display: "Marc Dubois",
  invitee_email: null,
};

const accepted: InvitationSummary = {
  ...pending,
  id: "invite-accepted",
  accepted_at: pastExpiry,
};

const request: ReceivedInvitation = {
  id: "request-1",
  kind: "athlete_invites_coach",
  inviter_name: "Léa",
  inviter_email: "coach@example.com",
  athlete_display: "Léa Martin",
  is_claim: false,
  expires_at: futureExpiry,
  can_manage_integrations: true,
};

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/athletes", name: "athletes", component: AthletesView },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      { path: "/coach/profile", name: "coach-profile", component: { template: "<div />" } },
    ],
  });
  await router.push("/athletes");
  await router.isReady();
  const wrapper = mount(AthletesView, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

function button(wrapper: ReturnType<typeof mount>, text: string) {
  const match = wrapper.findAll("button").find((candidate) => candidate.text() === text);
  if (!match) throw new Error(`No button with text: ${text}`);
  return match;
}

beforeEach(() => {
  currentUser.value = coach;
  vi.spyOn(api, "athletes").mockResolvedValue([athlete, importedAthlete]);
  vi.spyOn(api, "listInvitations").mockResolvedValue([pending, expired, declined, claim, accepted]);
  vi.spyOn(api, "listReceivedInvitations").mockResolvedValue([request]);
  vi.spyOn(api, "createInvitation").mockResolvedValue({
    invitation_id: "invite-created",
    accept_url: "/invite/abc123",
    raw_token: "abc123",
    expires_at: futureExpiry,
  });
  vi.spyOn(api, "replaceInvitationLink").mockResolvedValue({
    invitation_id: pending.id,
    accept_url: "/invite/newlink",
    raw_token: "newlink",
    expires_at: futureExpiry,
  });
  vi.spyOn(api, "deleteInvitation").mockResolvedValue(undefined);
  vi.spyOn(api, "getCoachTpCredentials").mockResolvedValue({
    connected: false,
    set_at: null,
    last_used_at: null,
    tp_user_id: null,
    tp_user_email: null,
    needs_reconnect: false,
  });
  vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([]);
  vi.spyOn(api, "acceptInvitationById").mockResolvedValue({
    user: { ...coach, is_athlete: true, coach_athlete_ids: [athlete.athlete_id] },
  } as never);
  vi.spyOn(api, "declineInvitationById").mockResolvedValue(undefined);
});

afterEach(() => {
  currentUser.value = null;
  vi.restoreAllMocks();
});

describe("AthletesView", () => {
  it("lists athletes, waiting invitations, and received requests", async () => {
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("Your athletes");
    expect(wrapper.text()).toContain("Léa Martin");
    expect(wrapper.text()).toContain("12 workouts synced");
    expect(wrapper.text()).toContain("Open");
    expect(wrapper.text()).toContain("Marc Dubois");
    expect(wrapper.text()).toContain("Imported, no account yet");
    expect(wrapper.text()).toContain("Send claim link");

    expect(wrapper.text()).toContain("Waiting for an answer");
    expect(wrapper.text()).toContain("lea@example.com");
    expect(wrapper.text()).toContain("Expires in 6 days");
    expect(wrapper.text()).toContain("old@example.com");
    expect(wrapper.text()).toContain("Expired");
    expect(wrapper.text()).toContain("tom@example.com");
    expect(wrapper.text()).toContain("Declined");
    expect(wrapper.text()).toContain("Claim link for Léa Martin · Expires in 6 days");
    expect(wrapper.text()).not.toContain("invite-accepted");

    expect(wrapper.text()).toContain("Léa Martin wants you as a coach");
    expect(wrapper.text()).toContain("Manage integrations");
    expect(button(wrapper, "Accept").exists()).toBe(true);
    expect(button(wrapper, "Decline").exists()).toBe(true);
  });

  it("creates a new link and removes cancelled and declined invitations", async () => {
    const wrapper = await mountView();

    const newLink = wrapper.findAll("button").filter((b) => b.text() === "New link")[0];
    await newLink.trigger("click");
    await flushPromises();
    expect(api.replaceInvitationLink).toHaveBeenCalledWith(pending.id);
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/newlink`);

    const cancel = wrapper.findAll("button").filter((b) => b.text() === "Cancel")[0];
    await cancel.trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(pending.id);
    expect(
      wrapper.findAll(".waiting-row").some((row) => row.text().includes("lea@example.com"))
    ).toBe(false);

    await button(wrapper, "Remove").trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(declined.id);
    expect(wrapper.text()).not.toContain("tom@example.com");
  });

  it("declines and accepts received coach requests", async () => {
    const wrapper = await mountView();

    await button(wrapper, "Decline").trigger("click");
    await flushPromises();
    expect(api.declineInvitationById).toHaveBeenCalledWith(request.id);
    expect(wrapper.text()).not.toContain("Léa Martin wants you as a coach");

    vi.mocked(api.listReceivedInvitations).mockResolvedValue([request]);
    const again = await mountView();
    const accept = again.findAll("button").find((b) => b.text() === "Accept")!;
    await accept.trigger("click");
    await flushPromises();
    expect(api.acceptInvitationById).toHaveBeenCalledWith(request.id, false);
    expect(again.text()).not.toContain("Léa Martin wants you as a coach");
  });

  it("shows Open and Send claim link on an imported row", async () => {
    const wrapper = await mountView();

    const importedRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Marc Dubois"))!;
    expect(importedRow.text()).toContain("Imported, no account yet");
    expect(importedRow.find("a").text()).toBe("Open");
    expect(importedRow.findAll("button").map((b) => b.text())).toEqual(["Send claim link"]);
  });

  it("sends a claim link for an imported row and shows the copyable link", async () => {
    const wrapper = await mountView();

    const send = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Marc Dubois"))!
      .findAll("button")
      .find((candidate) => candidate.text() === "Send claim link")!;
    await send.trigger("click");
    await flushPromises();

    expect(api.createInvitation).toHaveBeenCalledWith({
      kind: "coach_invites_athlete",
      athlete_id: "athlete-imported",
    });
    const importedRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Marc Dubois"))!;
    expect(importedRow.text()).toContain("Imported, no account yet");
    expect(importedRow.text()).toContain(`${window.location.origin}/invite/abc123`);
    expect(importedRow.text()).toContain("Copy");
  });

  it("offers New link instead of a second pending claim for an imported athlete", async () => {
    vi.spyOn(api, "listInvitations").mockResolvedValue([importedClaim]);
    const wrapper = await mountView();

    const importedRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Marc Dubois"))!;
    expect(importedRow.find("a").text()).toBe("Open");
    expect(importedRow.text()).not.toContain("Send claim link");
    const newLink = importedRow.findAll("button").find((b) => b.text() === "New link")!;
    await newLink.trigger("click");
    await flushPromises();

    expect(api.createInvitation).not.toHaveBeenCalled();
    expect(api.replaceInvitationLink).toHaveBeenCalledWith("claim-imported");
    expect(importedRow.text()).toContain(`${window.location.origin}/invite/newlink`);
    expect(wrapper.text()).toContain("Claim link for Marc Dubois · Expires in 6 days");
  });

  it("shows C3 after inviting an athlete and clears it with Done", async () => {
    const wrapper = await mountView();

    await button(wrapper, "Invite athlete").trigger("click");
    await flushPromises();
    await wrapper.get('input[type="email"]').setValue("new@example.com");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(api.createInvitation).toHaveBeenCalledWith({
      kind: "coach_invites_athlete",
      invitee_email: "new@example.com",
    });
    expect(wrapper.text()).toContain("Invitation for new@example.com");
    expect(wrapper.text()).toContain(
      "They will see it in Trainhard if they have an account. Otherwise, send them this link."
    );
    expect(wrapper.text()).toContain("Link, valid for 7 days");
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);

    await button(wrapper, "Done").trigger("click");
    await flushPromises();
    expect(wrapper.text()).not.toContain("Invitation for new@example.com");
  });

  it("replaces and cancels an expired invitation", async () => {
    const wrapper = await mountView();

    const expiredRow = wrapper
      .findAll(".waiting-row")
      .find((row) => row.text().includes("old@example.com"))!;
    const newLink = expiredRow.findAll("button").find((b) => b.text() === "New link")!;
    await newLink.trigger("click");
    await flushPromises();
    expect(api.replaceInvitationLink).toHaveBeenCalledWith(expired.id);

    const cancel = expiredRow.findAll("button").find((b) => b.text() === "Cancel")!;
    await cancel.trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(expired.id);
    expect(wrapper.text()).not.toContain("old@example.com");
  });

  it("shows a connect link when TrainingPeaks is not connected", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Invite athlete").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("TrainingPeaks is not connected.");
    expect(wrapper.find('a[href="/coach/profile"]').exists()).toBe(true);
  });

  it("renders triage metrics with TSB polarity and omits the strip when empty", async () => {
    const year = new Date().getFullYear();
    const expectedDay = new Date(year, 7, 23).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
    const triaged = {
      ...athlete,
      athlete_id: "athlete-triaged",
      first_name: "Nora",
      last_name: "Rey",
      last_ride_day: `${year}-08-23`,
      ftp_watts: 285,
      ctl: 52.4,
      atl: 38.1,
      tsb: 14.3,
    };
    const fatigued = {
      ...athlete,
      athlete_id: "athlete-fatigued",
      first_name: "Owen",
      last_name: "Blanc",
      last_ride_day: null,
      ftp_watts: null,
      ctl: 40,
      atl: 55.2,
      tsb: -15.2,
    };
    const empty = {
      ...athlete,
      athlete_id: "athlete-empty",
      first_name: "Pia",
      last_name: "Vide",
      last_ride_day: null,
      ftp_watts: null,
      ctl: null,
      atl: null,
      tsb: null,
    };
    vi.mocked(api.athletes).mockResolvedValue([triaged, fatigued, empty]);

    const wrapper = await mountView();

    const triagedRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Nora Rey"))!;
    expect(triagedRow.text()).toContain("FTP");
    expect(triagedRow.text()).toContain("285 W");
    expect(triagedRow.text()).toContain("52.4");
    expect(triagedRow.find(".triage-value.positive").text()).toBe("+14.3");
    expect(triagedRow.text()).toContain(expectedDay);

    const fatiguedRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Owen Blanc"))!;
    expect(fatiguedRow.find(".triage-value.negative").text()).toBe("-15.2");
    expect(fatiguedRow.findAll(".triage-value").map((item) => item.text())).toEqual([
      "—",
      "40.0",
      "-15.2",
      "—",
    ]);

    const emptyRow = wrapper
      .findAll(".athlete-row")
      .find((row) => row.text().includes("Pia Vide"))!;
    expect(emptyRow.find(".triage").exists()).toBe(false);
  });
});
