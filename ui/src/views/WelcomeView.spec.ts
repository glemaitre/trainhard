import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CoachTpAthlete, InvitationCreated, InvitationSummary } from "../lib/api";
import { api, ApiError } from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import WelcomeView from "./WelcomeView.vue";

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

const roleless: UserSummary = {
  ...athlete,
  is_athlete: false,
  owned_athlete_id: null,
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

const roster: CoachTpAthlete[] = [
  {
    tp_athlete_id: 41,
    first_name: "Léa",
    last_name: "Martin",
    email: "lea@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 42,
    first_name: "Tom",
    last_name: "Berg",
    email: "tom@example.com",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 43,
    first_name: "Lines",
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

const leaPending: InvitationSummary = {
  id: "invite-1",
  kind: "coach_invites_athlete",
  athlete_id: null,
  invitee_email: "lea@example.com",
  expires_at: "2099-01-01T00:00:00Z",
  accepted_at: null,
  declined_at: null,
  can_manage_integrations: false,
};

async function mountView(user: UserSummary) {
  currentUser.value = user;
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/welcome", name: "welcome", component: WelcomeView },
      { path: "/athletes", name: "athletes", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
    ],
  });
  await router.push("/welcome");
  await router.isReady();
  const wrapper = mount(WelcomeView, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

function button(wrapper: ReturnType<typeof mount>, text: string) {
  const match = wrapper.findAll("button").find((candidate) => candidate.text() === text);
  if (!match) throw new Error(`No button with text: ${text}`);
  return match;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  currentUser.value = null;
  vi.spyOn(api, "getCoachTpCredentials").mockResolvedValue({
    connected: true,
    set_at: null,
    last_used_at: null,
    tp_user_id: null,
    tp_user_email: null,
  });
});

afterEach(() => {
  currentUser.value = null;
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function stubRolesPatch(
  bodyFor: (body: { is_coach: boolean; is_athlete: boolean }) => UserSummary
) {
  const mock = vi.fn((url: string, init?: RequestInit) => {
    void url;
    const body = JSON.parse(String(init?.body ?? "{}")) as {
      is_coach: boolean;
      is_athlete: boolean;
    };
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(bodyFor(body)),
    } as Response);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

describe("WelcomeView role and name steps", () => {
  it("saves the athlete role and shows the prefilled name step", async () => {
    const fetchMock = stubRolesPatch((body) => ({
      ...roleless,
      is_coach: body.is_coach,
      is_athlete: body.is_athlete,
      owned_athlete_id: body.is_athlete ? "ws-1" : null,
    }));
    const { wrapper } = await mountView(roleless);

    expect(wrapper.text()).toContain("How will you use Trainhard?");
    await wrapper
      .findAll("button")
      .find((candidate) => candidate.text().includes("I am an athlete"))!
      .trigger("click");
    await button(wrapper, "Continue").trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/users/me/roles",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ is_coach: false, is_athlete: true }),
      })
    );
    expect(wrapper.text()).toContain("Check your name");
    const inputs = wrapper.findAll("input");
    expect((inputs[0].element as HTMLInputElement).value).toBe("Léa");
    expect((inputs[1].element as HTMLInputElement).value).toBe("Martin");
  });

  it("saves the coach role and shows the coach TrainingPeaks question", async () => {
    const fetchMock = stubRolesPatch((body) => ({
      ...roleless,
      is_coach: body.is_coach,
      is_athlete: body.is_athlete,
    }));
    const { wrapper } = await mountView(roleless);

    await wrapper
      .findAll("button")
      .find((candidate) => candidate.text().includes("I am a coach"))!
      .trigger("click");
    await button(wrapper, "Continue").trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/users/me/roles",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ is_coach: true, is_athlete: false }),
      })
    );
    expect(wrapper.text()).toContain("Do your athletes use TrainingPeaks?");
  });

  it("saves an edited name to the athlete workspace", async () => {
    const editAthlete = vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    const { wrapper } = await mountView(athlete);

    const inputs = wrapper.findAll("input");
    await inputs[0].setValue("Léa-Anne");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(editAthlete).toHaveBeenCalledWith("ws-1", {
      first_name: "Léa-Anne",
      last_name: "Martin",
    });
    expect(wrapper.text()).toContain("Where are your rides?");
    expect(wrapper.text()).not.toContain("Wahoo");
  });
});

describe("WelcomeView rides step", () => {
  it("reaches the TrainingPeaks cookie step and comes back", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    const { wrapper } = await mountView(athlete);

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    await button(wrapper, "Connect").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Connect TrainingPeaks");
    expect(wrapper.text()).toContain("Production_tpAuth cookie");

    await button(wrapper, "Back").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Where are your rides?");
  });
});

describe("WelcomeView TrainingPeaks steps", () => {
  async function reachTpConnect(wrapper: ReturnType<typeof mount>) {
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    await button(wrapper, "Connect").trigger("click");
    await flushPromises();
  }

  it("saves the cookie, connects the only roster entry, and starts the first sync", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    const setCookie = vi.spyOn(api, "setCoachTpCredentials").mockResolvedValue({} as never);
    const listTp = vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([roster[0]]);
    const connectTp = vi.spyOn(api, "connectAthleteTrainingPeaks").mockResolvedValue({} as never);
    const sync = vi.spyOn(api, "syncAthlete").mockResolvedValue({});
    const { wrapper } = await mountView(athlete);

    await reachTpConnect(wrapper);
    expect(wrapper.text()).toContain("Connect TrainingPeaks");
    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();

    expect(setCookie).toHaveBeenCalledWith("abcdefghijkl");
    expect(listTp).toHaveBeenCalled();
    expect(connectTp).toHaveBeenCalledWith("ws-1", 41);
    expect(sync).toHaveBeenCalledWith("ws-1");
    expect(wrapper.text()).toContain("Do you have a coach?");
  });

  it("asks which listed athlete is the user when TrainingPeaks returns several", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    vi.spyOn(api, "setCoachTpCredentials").mockResolvedValue({} as never);
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue(roster.slice(0, 2));
    const connectTp = vi.spyOn(api, "connectAthleteTrainingPeaks").mockResolvedValue({} as never);
    const sync = vi.spyOn(api, "syncAthlete").mockResolvedValue({});
    const { wrapper } = await mountView(athlete);

    await reachTpConnect(wrapper);
    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Which of these is you?");
    expect(wrapper.text()).toContain("Léa Martin");
    expect(wrapper.text()).toContain("Tom Berg");
    await wrapper.findAll('input[type="radio"]')[1].setValue(true);
    await button(wrapper, "Connect").trigger("click");
    await flushPromises();

    expect(connectTp).toHaveBeenCalledWith("ws-1", 42);
    expect(sync).toHaveBeenCalledWith("ws-1");
    expect(wrapper.text()).toContain("Do you have a coach?");
  });

  it("shows E2 when a coach already keeps the TrainingPeaks history", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    vi.spyOn(api, "setCoachTpCredentials").mockResolvedValue({} as never);
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([roster[0]]);
    vi.spyOn(api, "connectAthleteTrainingPeaks").mockRejectedValue(
      new ApiError("That TrainingPeaks athlete is already linked to another workspace.", 409)
    );
    const sync = vi.spyOn(api, "syncAthlete").mockResolvedValue({});
    const { wrapper } = await mountView(athlete);

    await reachTpConnect(wrapper);
    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("A coach already keeps this TrainingPeaks history");
    expect(wrapper.text()).toContain("Ask your coach for a claim link.");
    expect(sync).not.toHaveBeenCalled();

    await button(wrapper, "Back").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Connect TrainingPeaks");

    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();
    await button(wrapper, "Continue without rides").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Do you have a coach?");
  });

  it("shows an error on A6 when starting the first sync fails", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    vi.spyOn(api, "setCoachTpCredentials").mockResolvedValue({} as never);
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([roster[0]]);
    vi.spyOn(api, "connectAthleteTrainingPeaks").mockResolvedValue({} as never);
    vi.spyOn(api, "syncAthlete").mockRejectedValue(
      new ApiError("No integrations linked to this workspace.", 400)
    );
    const { wrapper } = await mountView(athlete);

    await reachTpConnect(wrapper);
    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Do you have a coach?");
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("No integrations linked to this workspace.")
    );
  });
});

describe("WelcomeView coach step and invitations", () => {
  it("skips the optional athlete steps and lands on the athlete home", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    const create = vi.spyOn(api, "createInvitation");
    const { wrapper, router } = await mountView(athlete);

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Where are your rides?");
    expect(wrapper.text()).toContain("TrainingPeaks");
    expect(wrapper.text()).not.toContain("Wahoo");
    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Do you have a coach?");
    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();

    expect(create).not.toHaveBeenCalled();
    expect(router.currentRoute.value.path).toBe("/athletes/ws-1");
  });

  it("creates the coach invitation, shows its link, and goes to the home on Done", async () => {
    vi.spyOn(api, "editAthlete").mockResolvedValue({} as never);
    const create = vi.spyOn(api, "createInvitation").mockResolvedValue(created);
    const { wrapper, router } = await mountView(athlete);

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Do you have a coach?");
    expect(wrapper.text()).toContain("Optional. The permission starts off.");
    const toggle = wrapper.get('input[type="checkbox"]');
    expect((toggle.element as HTMLInputElement).checked).toBe(false);
    await wrapper.get('input[type="email"]').setValue("coach@example.com");
    await toggle.setValue(true);
    await wrapper.get(".invitation-form").trigger("submit");
    await flushPromises();

    expect(create).toHaveBeenCalledWith({
      kind: "athlete_invites_coach",
      invitee_email: "coach@example.com",
      can_manage_integrations: true,
    });
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    expect(wrapper.findAll("button").some((b) => b.text() === "Skip for now")).toBe(false);
    await button(wrapper, "Done").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/athletes/ws-1");
  });

  it("skips the coach TrainingPeaks question and lands on /athletes", async () => {
    vi.mocked(api.getCoachTpCredentials).mockResolvedValue({
      connected: false,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    });
    const listRoster = vi.spyOn(api, "getCoachTpAthletes");
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const { wrapper, router } = await mountView(coach);

    expect(wrapper.text()).toContain("Do your athletes use TrainingPeaks?");
    expect(wrapper.text()).toContain("Nothing is imported.");
    expect(wrapper.text()).toContain("Optional. A coach can work without TrainingPeaks.");
    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Invite your athletes");
    expect(wrapper.find(".form-error").exists()).toBe(false);
    expect(listRoster).not.toHaveBeenCalled();
    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.path).toBe("/athletes");
  });

  it("shows errors when loading the coach roster", async () => {
    vi.spyOn(api, "getCoachTpAthletes").mockRejectedValue(
      new ApiError("TRAINHARD__ENCRYPTION__KEY is not configured.", 503)
    );
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const { wrapper } = await mountView(coach);

    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Invite your athletes");
    expect(wrapper.text()).toContain("TRAINHARD__ENCRYPTION__KEY is not configured.");
  });

  it("saves a coach cookie before asking athletes to join", async () => {
    const setCookie = vi.spyOn(api, "setCoachTpCredentials").mockResolvedValue({} as never);
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([]);
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const { wrapper } = await mountView(coach);

    await button(wrapper, "Connect TrainingPeaks").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Connect TrainingPeaks");
    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();

    expect(setCookie).toHaveBeenCalledWith("abcdefghijkl");
    expect(wrapper.text()).toContain("Invite your athletes");
  });

  it("invites an athlete by email from C2 and shows the link", async () => {
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue([]);
    vi.spyOn(api, "listInvitations").mockResolvedValue([]);
    const create = vi.spyOn(api, "createInvitation").mockResolvedValue(created);
    const { wrapper } = await mountView(coach);

    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();
    await wrapper.get('input[type="email"]').setValue("athlete@example.com");
    await wrapper.get(".invitation-form").trigger("submit");
    await flushPromises();

    expect(create).toHaveBeenCalledWith({
      kind: "coach_invites_athlete",
      invitee_email: "athlete@example.com",
    });
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    expect((wrapper.get('input[type="email"]').element as HTMLInputElement).value).toBe("");
  });

  it("invites from the TrainingPeaks roster and shows Invited", async () => {
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue(roster);
    vi.spyOn(api, "listInvitations")
      .mockResolvedValueOnce([tomPending])
      .mockResolvedValue([tomPending, leaPending]);
    const create = vi
      .spyOn(api, "createInvitation")
      .mockResolvedValueOnce(created)
      .mockResolvedValueOnce({
        ...created,
        invitation_id: "invite-3",
        accept_url: "/invite/xyz789",
      });
    const { wrapper, router } = await mountView(coach);

    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();

    const rows = wrapper.findAll(".roster-row");
    expect(rows[0].text()).toContain("Léa Martin");
    expect(rows[0].text()).toContain("Invite");
    expect(rows[1].text()).toContain("Tom Berg");
    expect(rows[1].text()).toContain("Invited");
    expect(rows[2].text()).toContain("Lines Roy");
    expect(rows[2].text()).toContain("No email in TrainingPeaks");

    await rows[0].get("button").trigger("click");
    await flushPromises();
    expect(create).toHaveBeenNthCalledWith(1, {
      kind: "coach_invites_athlete",
      invitee_email: "lea@example.com",
    });
    expect(wrapper.findAll(".roster-row")[0].text()).toContain("Invited");
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);

    await wrapper.findAll(".roster-row")[2].get("button").trigger("click");
    await flushPromises();
    expect(create).toHaveBeenNthCalledWith(2, { kind: "coach_invites_athlete" });
    expect(wrapper.findAll(".roster-row")[2].text()).toContain("Invited");
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/xyz789`);

    await button(wrapper, "Done").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/athletes");
  });

  it("creates one invitation on a double click of a roster Invite button", async () => {
    vi.spyOn(api, "getCoachTpAthletes").mockResolvedValue(roster);
    vi.spyOn(api, "listInvitations").mockResolvedValueOnce([]).mockResolvedValue([leaPending]);
    const pending = deferred<InvitationCreated>();
    const create = vi.spyOn(api, "createInvitation").mockReturnValue(pending.promise);
    const { wrapper } = await mountView(coach);

    await button(wrapper, "Skip for now").trigger("click");
    await flushPromises();
    const buttonEl = wrapper.findAll(".roster-row")[0].get("button");
    await buttonEl.trigger("click");
    await buttonEl.trigger("click");
    await flushPromises();

    expect(create).toHaveBeenCalledTimes(1);
    expect(wrapper.findAll(".roster-row")[0].get("button").attributes("disabled")).toBeDefined();

    pending.resolve(created);
    await flushPromises();
    expect(wrapper.findAll(".roster-row")[0].text()).toContain("Invited");
  });
});
