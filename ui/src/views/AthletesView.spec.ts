import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  api,
  type Athlete,
  type CoachTeam,
  type InvitationSummary,
  type ReceivedInvitation,
} from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import AthletesView from "./AthletesView.vue";

vi.mock("../lib/theme", () => ({
  readThemeToken: (token: string) =>
    (
      ({
        "--team-color-orange": "#f97316",
        "--team-color-sky": "#0ea5e9",
        "--team-color-emerald": "#10b981",
        "--team-color-violet": "#8b5cf6",
        "--team-color-pink": "#ec4899",
      }) as Record<string, string>
    )[token] ?? "",
}));

type Wrapper = ReturnType<typeof mount>;
type Card = ReturnType<Wrapper["find"]>;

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

const teams: CoachTeam[] = [
  { id: "road", name: "Road Squad", color: "#0ea5e9", created_at: "2026-01-01" },
  { id: "gravel", name: "Gravel & Ultra", color: "#10b981", created_at: "2026-01-01" },
];

const lea: Athlete = {
  athlete_id: "lea",
  tp_athlete_id: 42,
  first_name: "Léa",
  last_name: "Martin",
  email: "lea@example.com",
  workout_count: 12,
  has_owner: true,
  can_sync: true,
  team_id: "road",
  last_ride_day: "2026-08-23",
  ftp_watts: 285,
  ctl: 52.4,
  tsb: 14.3,
};

const marc: Athlete = {
  athlete_id: "marc",
  tp_athlete_id: null,
  first_name: "Marc",
  last_name: "Dubois",
  email: null,
  workout_count: 8,
  has_owner: false,
  can_sync: false,
  team_id: null,
  last_ride_day: "2026-08-20",
  ftp_watts: 230,
  ctl: 40,
  tsb: -2,
};

const pia: Athlete = {
  ...marc,
  athlete_id: "pia",
  first_name: "Pia",
  last_name: "Vide",
  has_owner: true,
  team_id: "gravel",
  workout_count: 0,
  last_ride_day: null,
  ftp_watts: null,
  ctl: null,
  tsb: null,
};

const futureExpiry = new Date(Date.now() + 6 * 86_400_000).toISOString();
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
const declined: InvitationSummary = {
  ...pending,
  id: "invite-declined",
  invitee_email: "tom@example.com",
  declined_at: pastExpiry,
};
const expired: InvitationSummary = {
  ...pending,
  id: "invite-expired",
  invitee_email: "old@example.com",
  expires_at: pastExpiry,
};
const importedClaim: InvitationSummary = {
  ...pending,
  id: "claim-imported",
  athlete_id: "marc",
  athlete_display: "Marc Dubois",
  invitee_email: null,
};
const request: ReceivedInvitation = {
  id: "request-1",
  kind: "athlete_invites_coach",
  inviter_name: "Léa",
  inviter_email: "lea@example.com",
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
  const wrapper = mount(AthletesView, {
    attachTo: document.body,
    global: { plugins: [router] },
  });
  await flushPromises();
  return wrapper;
}

function button(wrapper: Wrapper, text: string) {
  const match = wrapper.findAll("button").find((candidate) => candidate.text() === text);
  if (!match) throw new Error(`No button with text: ${text}`);
  return match;
}

function card(wrapper: Wrapper, name: string): Card {
  const match = wrapper.findAll(".athlete-card").find((row) => row.text().includes(name));
  if (!match) throw new Error(`No card for ${name}`);
  return match;
}

async function openMenu(wrapper: Wrapper, name: string) {
  await card(wrapper, name).get(".menu-trigger").trigger("click");
  await flushPromises();
}

function cardNames(wrapper: Wrapper): string[] {
  return wrapper.findAll(".card-link").map((link) => link.text());
}

beforeEach(() => {
  localStorage.clear();
  currentUser.value = coach;
  vi.spyOn(api, "athletes").mockResolvedValue([lea, marc, pia]);
  vi.spyOn(api, "listTeams").mockResolvedValue(teams);
  vi.spyOn(api, "listInvitations").mockResolvedValue([pending, declined]);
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
    user: { ...coach, is_athlete: true, coach_athlete_ids: [lea.athlete_id] },
  } as never);
  vi.spyOn(api, "declineInvitationById").mockResolvedValue(undefined);
  vi.spyOn(api, "createTeam").mockImplementation((body) =>
    Promise.resolve({
      id: "new-team",
      name: body.name,
      color: body.color ?? "#f97316",
      created_at: "2026-01-01",
    })
  );
  vi.spyOn(api, "updateTeam").mockImplementation((id, body) =>
    Promise.resolve({
      id,
      name: body.name ?? "Road Squad",
      color: body.color ?? "#0ea5e9",
      created_at: "2026-01-01",
    })
  );
  vi.spyOn(api, "deleteTeam").mockResolvedValue(undefined);
  vi.spyOn(api, "setAthleteTeam").mockImplementation((athleteId, teamId) =>
    Promise.resolve({
      athlete_id: athleteId,
      team_id: teamId,
    })
  );
  vi.spyOn(api, "syncAthleteStream").mockImplementation((_id, emit) => {
    emit({ kind: "done", message: "Done" });
    return Promise.resolve();
  });
});

afterEach(() => {
  currentUser.value = null;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
});

describe("AthletesView", () => {
  it("renders cards, team groups, waiting invitations, and requests", async () => {
    const wrapper = await mountView();

    expect(wrapper.get(".count-pill").text()).toBe("3");
    expect(wrapper.text()).toContain("Road Squad");
    expect(wrapper.text()).toContain("Gravel & Ultra");
    expect(wrapper.text()).toContain("Unassigned");
    expect(card(wrapper, "Léa Martin").text()).toContain("12 workouts synced");
    expect(card(wrapper, "Léa Martin").text()).toContain("285 W");
    expect(card(wrapper, "Marc Dubois").text()).toContain("No account");
    expect(card(wrapper, "Marc Dubois").text()).toContain("8 workouts synced");
    expect(card(wrapper, "Marc Dubois").text()).not.toContain("Imported, no account yet");
    expect(card(wrapper, "Pia Vide").text()).toContain("0 workouts synced");
    expect(card(wrapper, "Pia Vide").text()).toContain("No rides synced yet");
    expect(card(wrapper, "Léa Martin").get(".card-link").attributes("href")).toBe("/athletes/lea");
    expect(wrapper.text()).toContain("Waiting for an answer");
    expect(wrapper.text()).toContain("lea@example.com");
    expect(wrapper.text()).toContain("tom@example.com");
    expect(wrapper.text()).toContain("Léa Martin wants you as a coach");
  });

  it("disables Sync all with an explanation when nobody can sync", async () => {
    vi.mocked(api.athletes).mockResolvedValue([
      { ...lea, can_sync: false },
      marc,
      { ...pia, can_sync: false },
    ]);
    const wrapper = await mountView();
    const sync = button(wrapper, "Sync all");

    expect(sync.attributes("disabled")).toBeDefined();
    expect(sync.attributes("title")).toContain("No athlete");
    expect(api.syncAthleteStream).not.toHaveBeenCalled();
  });

  it("runs Sync all, shows the summary, refreshes, and dismisses the banner", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Sync all").trigger("click");
    await flushPromises();

    expect(api.syncAthleteStream).toHaveBeenCalledWith(
      "lea",
      expect.any(Function),
      expect.any(AbortSignal)
    );
    expect(api.syncAthleteStream).toHaveBeenCalledTimes(1);
    expect(api.athletes).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("Synced 1 athlete · Failed 0 · Skipped 2");
    expect(card(wrapper, "Léa Martin").text()).toContain("Synced");
    await button(wrapper, "Dismiss").trigger("click");
    expect(wrapper.find(".sync-banner").exists()).toBe(false);
  });

  it("pluralizes the completed banner from synced count, not total count", async () => {
    vi.mocked(api.athletes).mockResolvedValue([lea, { ...pia, can_sync: true }, marc]);
    const completions: Record<string, () => void> = {};
    vi.mocked(api.syncAthleteStream).mockImplementation(
      (id, emit) =>
        new Promise<void>((resolve) => {
          completions[id] = () => {
            emit(
              id === "lea"
                ? { kind: "done", message: "Done" }
                : { kind: "error", message: "Failed rider" }
            );
            resolve();
          };
        })
    );
    const wrapper = await mountView();

    const triggering = button(wrapper, "Sync all").trigger("click");
    await vi.waitFor(() => expect(api.syncAthleteStream).toHaveBeenCalledTimes(2));
    expect(wrapper.text()).toContain("Syncing 0 of 2 athletes…");
    completions.lea!();
    completions.pia!();
    await triggering;
    await flushPromises();

    expect(wrapper.text()).toContain("Synced 1 athlete · Failed 1 · Skipped 1");
    expect(wrapper.text()).not.toContain("Synced 1 athletes");
  });

  it("sends a claim link from a card menu and reveals CopyLink", async () => {
    const wrapper = await mountView();
    await openMenu(wrapper, "Marc Dubois");
    const send = card(wrapper, "Marc Dubois")
      .findAll("button")
      .find((row) => row.text() === "Send claim link")!;
    await send.trigger("click");
    await flushPromises();

    expect(api.createInvitation).toHaveBeenCalledWith({
      kind: "coach_invites_athlete",
      athlete_id: "marc",
    });
    expect(card(wrapper, "Marc Dubois").text()).toContain(
      `${window.location.origin}/invite/abc123`
    );
    expect(card(wrapper, "Marc Dubois").text()).toContain("Copy");
  });

  it("assigns and unassigns an athlete from the card menu", async () => {
    const wrapper = await mountView();
    await openMenu(wrapper, "Léa Martin");
    const gravel = card(wrapper, "Léa Martin")
      .findAll("button")
      .find((row) => row.text().includes("Gravel & Ultra"))!;
    await gravel.trigger("click");
    await flushPromises();
    expect(api.setAthleteTeam).toHaveBeenCalledWith("lea", "gravel");
    expect(card(wrapper, "Léa Martin").text()).toContain("Gravel & Ultra");

    await openMenu(wrapper, "Léa Martin");
    const unassigned = card(wrapper, "Léa Martin")
      .findAll("button")
      .find((row) => row.text().includes("Unassigned"))!;
    await unassigned.trigger("click");
    await flushPromises();
    expect(api.setAthleteTeam).toHaveBeenCalledWith("lea", null);
  });

  it("creates a team with a curated color", async () => {
    const wrapper = await mountView();
    const created: CoachTeam = {
      id: "new-team",
      name: "Endurance",
      color: "#8b5cf6",
      created_at: "2026-01-01",
    };
    vi.mocked(api.listTeams).mockResolvedValue([...teams, created]);
    await button(wrapper, "Manage teams").trigger("click");
    await wrapper.get('input[aria-label="New team name"]').setValue("Endurance");
    await wrapper.get('button[aria-label="Use Violet"]').trigger("click");
    await wrapper.get(".team-create").trigger("submit");
    await flushPromises();

    expect(api.createTeam).toHaveBeenCalledWith({ name: "Endurance", color: "#8b5cf6" });
    expect(wrapper.text()).toContain("Endurance");
  });

  it("renames and deletes teams, moving deleted-team riders to Unassigned", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Manage teams").trigger("click");
    vi.mocked(api.listTeams).mockResolvedValue([{ ...teams[0]!, name: "Road Renamed" }, teams[1]!]);
    const road = wrapper
      .findAll(".team-manage-row")
      .find((row) => row.text().includes("Road Squad"))!;
    await road
      .findAll("button")
      .find((row) => row.text() === "Rename")!
      .trigger("click");
    await road.get("input").setValue("Road Renamed");
    await road
      .findAll("button")
      .find((row) => row.text() === "Save")!
      .trigger("click");
    await flushPromises();
    expect(api.updateTeam).toHaveBeenCalledWith("road", {
      name: "Road Renamed",
      color: "#0ea5e9",
    });

    vi.mocked(api.listTeams).mockResolvedValue([{ ...teams[0]!, name: "Road Renamed" }]);
    const gravel = wrapper
      .findAll(".team-manage-row")
      .find((row) => row.text().includes("Gravel & Ultra"))!;
    await gravel
      .findAll("button")
      .find((row) => row.text() === "Delete")!
      .trigger("click");
    await flushPromises();
    expect(api.deleteTeam).toHaveBeenCalledWith("gravel");
    expect(card(wrapper, "Pia Vide").text()).toContain("Unassigned");
  });

  it("collapses groups, switches to None, sorts every metric, and persists preferences", async () => {
    const wrapper = await mountView();
    const roadToggle = wrapper
      .findAll(".group-toggle")
      .find((row) => row.text().includes("Road Squad"))!;
    await roadToggle.trigger("click");
    expect(roadToggle.attributes("aria-expanded")).toBe("false");
    expect(card(wrapper, "Léa Martin").isVisible()).toBe(false);

    await button(wrapper, "None").trigger("click");
    expect(wrapper.findAll(".group-toggle")).toHaveLength(0);
    expect(card(wrapper, "Léa Martin").isVisible()).toBe(true);
    const expectations: Array<{ label: string; dir: "↑" | "↓"; expected: string[] }> = [
      { label: "Name", dir: "↑", expected: ["Léa Martin", "Marc Dubois", "Pia Vide"] },
      { label: "Last ride", dir: "↓", expected: ["Léa Martin", "Marc Dubois", "Pia Vide"] },
      { label: "Form (TSB)", dir: "↓", expected: ["Léa Martin", "Marc Dubois", "Pia Vide"] },
      { label: "Fitness (CTL)", dir: "↓", expected: ["Léa Martin", "Marc Dubois", "Pia Vide"] },
      { label: "FTP", dir: "↓", expected: ["Léa Martin", "Marc Dubois", "Pia Vide"] },
    ];
    for (const { label, dir, expected } of expectations) {
      await wrapper.get('.menu-select button[aria-haspopup="menu"]').trigger("click");
      const option = wrapper
        .findAll('.menu-select [role="menuitem"]')
        .find((row) => row.text() === label)!;
      await option.trigger("click");
      expect(cardNames(wrapper)).toEqual(expected);
      expect(wrapper.get(".direction-button").text()).toBe(dir);
    }
    await wrapper.get(".direction-button").trigger("click");
    expect(cardNames(wrapper)).toEqual(["Marc Dubois", "Léa Martin", "Pia Vide"]);
    expect(JSON.parse(localStorage.getItem("trainhard-athletes-roster")!)).toEqual({
      groupBy: "none",
      sortBy: "ftp",
      direction: "asc",
    });
  });

  it("syncs a single card and clears stale batch pills", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Sync all").trigger("click");
    await flushPromises();
    await openMenu(wrapper, "Léa Martin");
    const sync = card(wrapper, "Léa Martin")
      .findAll("button")
      .find((row) => row.text() === "Sync athlete")!;
    await sync.trigger("click");
    await flushPromises();

    expect(api.syncAthleteStream).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("Synced 1 athlete · Failed 0 · Skipped 0");
    expect(card(wrapper, "Marc Dubois").text()).not.toContain("Skipped");
    expect(card(wrapper, "Pia Vide").text()).not.toContain("Skipped");
  });

  it("shows sync error details on the card and in the banner", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, emit) => {
      emit({ kind: "error", message: "Cookie expired" });
      return Promise.resolve();
    });
    const wrapper = await mountView();
    await openMenu(wrapper, "Léa Martin");
    const sync = card(wrapper, "Léa Martin")
      .findAll("button")
      .find((row) => row.text() === "Sync athlete")!;
    await sync.trigger("click");
    await flushPromises();

    expect(card(wrapper, "Léa Martin").get(".status-failed").attributes("title")).toBe(
      "Cookie expired"
    );
    expect(wrapper.get(".sync-banner").text()).toContain("Cookie expired");
  });

  it("shows team conflict feedback", async () => {
    vi.mocked(api.createTeam).mockRejectedValue(
      new ApiError("A team with this name already exists", 409)
    );
    const wrapper = await mountView();
    await button(wrapper, "Manage teams").trigger("click");
    await wrapper.get('input[aria-label="New team name"]').setValue("Road Squad");
    await wrapper.get(".team-create").trigger("submit");
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe("A team with this name already exists");
  });

  it("supports rename Enter, Escape, and an empty-name guard", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Manage teams").trigger("click");
    const road = wrapper
      .findAll(".team-manage-row")
      .find((row) => row.text().includes("Road Squad"))!;
    await road
      .findAll("button")
      .find((row) => row.text() === "Rename")!
      .trigger("click");
    const input = road.get("input");
    await input.setValue("");
    expect(
      road
        .findAll("button")
        .find((row) => row.text() === "Save")!
        .attributes("disabled")
    ).toBeDefined();
    await input.setValue("Road Keyboard");
    await input.trigger("keydown", { key: "Enter" });
    await flushPromises();
    expect(api.updateTeam).toHaveBeenCalledWith("road", {
      name: "Road Keyboard",
      color: "#0ea5e9",
    });

    const renamable = wrapper
      .findAll(".team-manage-row")
      .find((row) => row.text().includes("Road Squad"))!;
    await renamable
      .findAll("button")
      .find((row) => row.text() === "Rename")!
      .trigger("click");
    await renamable.get("input").trigger("keydown", { key: "Escape" });
    expect(wrapper.find('input[aria-label="Rename Road Squad"]').exists()).toBe(false);
  });

  it("replaces, cancels, and removes waiting invitations", async () => {
    const wrapper = await mountView();
    const pendingRow = wrapper
      .findAll(".waiting-row")
      .find((row) => row.text().includes("lea@example.com"))!;
    await pendingRow
      .findAll("button")
      .find((row) => row.text() === "New link")!
      .trigger("click");
    await flushPromises();
    expect(api.replaceInvitationLink).toHaveBeenCalledWith(pending.id);
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/newlink`);

    await pendingRow
      .findAll("button")
      .find((row) => row.text() === "Cancel")!
      .trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(pending.id);
    expect(wrapper.text()).not.toContain("lea@example.com");

    await button(wrapper, "Remove").trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(declined.id);
    expect(wrapper.text()).not.toContain("tom@example.com");
  });

  it("accepts a received coach request", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Accept").trigger("click");
    await flushPromises();

    expect(api.acceptInvitationById).toHaveBeenCalledWith(request.id, false);
    expect(wrapper.text()).not.toContain("Léa Martin wants you as a coach");
  });

  it("replaces a pending claim instead of creating another invitation", async () => {
    vi.mocked(api.listInvitations).mockResolvedValue([importedClaim]);
    const wrapper = await mountView();
    await openMenu(wrapper, "Marc Dubois");
    const newClaim = card(wrapper, "Marc Dubois")
      .findAll("button")
      .find((row) => row.text() === "New claim link")!;
    await newClaim.trigger("click");
    await flushPromises();

    expect(api.replaceInvitationLink).toHaveBeenCalledWith(importedClaim.id);
    expect(api.createInvitation).not.toHaveBeenCalled();
    expect(card(wrapper, "Marc Dubois").text()).toContain(
      `${window.location.origin}/invite/newlink`
    );
  });

  it("replaces and cancels an expired invitation", async () => {
    vi.mocked(api.listInvitations).mockResolvedValue([expired]);
    const wrapper = await mountView();
    const row = wrapper
      .findAll(".waiting-row")
      .find((candidate) => candidate.text().includes("old@example.com"))!;
    expect(row.text()).toContain("Expired");
    await row
      .findAll("button")
      .find((candidate) => candidate.text() === "New link")!
      .trigger("click");
    await flushPromises();
    expect(api.replaceInvitationLink).toHaveBeenCalledWith(expired.id);
    await row
      .findAll("button")
      .find((candidate) => candidate.text() === "Cancel")!
      .trigger("click");
    await flushPromises();
    expect(api.deleteInvitation).toHaveBeenCalledWith(expired.id);
  });

  it("shows the TrainingPeaks not-connected profile link", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Invite athlete").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("TrainingPeaks is not connected.");
    expect(wrapper.get('a[href="/coach/profile"]').text()).toBe("Connect it on your coach profile");
  });

  it("preserves invitation creation and request actions", async () => {
    const wrapper = await mountView();
    await button(wrapper, "Invite athlete").trigger("click");
    await flushPromises();
    await wrapper.get('input[type="email"]').setValue("new@example.com");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Invitation for new@example.com");
    await button(wrapper, "Done").trigger("click");

    await button(wrapper, "Decline").trigger("click");
    await flushPromises();
    expect(api.declineInvitationById).toHaveBeenCalledWith(request.id);
    expect(wrapper.text()).not.toContain("Léa Martin wants you as a coach");
  });
});
