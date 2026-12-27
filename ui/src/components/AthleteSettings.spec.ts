import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import AthleteSettings from "./AthleteSettings.vue";
import type { AthleteDetail, CoachTpAthlete } from "../lib/api";

const athlete: AthleteDetail = {
  athlete_id: "00000000-0000-0000-0000-000000000001",
  tp_athlete_id: null,
  tp_connected_by: null,
  first_name: "Julian",
  last_name: "Lemaitre",
  email: null,
  workout_count: 0,
  settings: null,
  settings_synced_at: null,
  last_workout_synced_at: null,
  ftp_watts: null,
  map_watts: null,
  ftp_source: null,
  map_source: null,
  hr_max_bpm: null,
  hr_source: null,
  weight_kg: null,
  weight_source: null,
  thresholds_updated_at: null,
  can_manage_integrations: true,
  integrations_requested_at: null,
  polar_configured: true,
  polar_user_id: null,
  polar_connected_at: null,
  polar_last_synced_at: null,
};

const roster: CoachTpAthlete[] = [
  {
    tp_athlete_id: 4242,
    first_name: "Pat",
    last_name: "Peak",
    email: "pat@tp.test",
    workspace_id: null,
    coached_by_me: false,
  },
  {
    tp_athlete_id: 5151,
    first_name: "Sam",
    last_name: "Spin",
    email: "sam@tp.test",
    workspace_id: null,
    coached_by_me: false,
  },
];

function mountSettings(
  options: {
    athlete?: AthleteDetail;
    listTpAthletesFn?: () => Promise<CoachTpAthlete[]>;
    connectTpFn?: (tpAthleteId: number) => Promise<void>;
    disconnectTpFn?: () => Promise<void>;
  } = {}
) {
  const editAthlete = vi.fn().mockResolvedValue(undefined);
  const wrapper = mount(AthleteSettings, {
    props: {
      athlete: options.athlete ?? athlete,
      editAthlete,
      syncActivitiesFn: vi.fn().mockResolvedValue(undefined),
      listTpAthletesFn: options.listTpAthletesFn,
      connectTpFn: options.connectTpFn,
      disconnectTpFn: options.disconnectTpFn,
    },
  });
  return { wrapper, editAthlete };
}

describe("AthleteSettings TrainingPeaks connect", () => {
  it("connects the workspace to an athlete chosen from the TrainingPeaks roster", async () => {
    const listTpAthletesFn = vi.fn<() => Promise<CoachTpAthlete[]>>().mockResolvedValue(roster);
    const connectTpFn = vi
      .fn<(tpAthleteId: number) => Promise<void>>()
      .mockResolvedValue(undefined);
    const { wrapper, editAthlete } = mountSettings({ listTpAthletesFn, connectTpFn });

    const open = wrapper.findAll("button").find((b) => b.text() === "Connect to TrainingPeaks");
    await open!.trigger("click");
    await flushPromises();

    expect(listTpAthletesFn).toHaveBeenCalled();
    expect(wrapper.text()).toContain("Pat Peak");
    expect(wrapper.text()).toContain("Sam Spin");

    const radios = wrapper.findAll('input[type="radio"]');
    await radios[1].setValue(true);
    await wrapper.get(".connect-form").trigger("submit");
    await flushPromises();

    expect(editAthlete).not.toHaveBeenCalled();
    expect(connectTpFn).toHaveBeenCalledWith(5151);
    expect(wrapper.emitted("updated")).toBeTruthy();

    await wrapper.setProps({
      athlete: {
        ...athlete,
        tp_athlete_id: 5151,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true },
      },
    });
    expect(wrapper.text()).toContain("Connected");
    expect(wrapper.findAll("button").some((b) => b.text() === "Disconnect")).toBe(true);
  });

  it("disconnects TrainingPeaks and shows the disconnected state after the update", async () => {
    const disconnectTpFn = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
    const { wrapper } = mountSettings({
      athlete: {
        ...athlete,
        tp_athlete_id: 4242,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true },
      },
      disconnectTpFn,
    });

    const disconnect = wrapper.findAll("button").find((b) => b.text() === "Disconnect");
    await disconnect!.trigger("click");
    await flushPromises();

    expect(disconnectTpFn).toHaveBeenCalled();
    expect(wrapper.emitted("updated")).toBeTruthy();

    await wrapper.setProps({ athlete: { ...athlete, tp_athlete_id: null, tp_connected_by: null } });
    expect(wrapper.text()).toContain("Not connected");
    expect(wrapper.text()).toContain("Connect to TrainingPeaks");
  });
});

describe("AthleteSettings Polar connect", () => {
  it("starts Polar OAuth when Polar is configured", async () => {
    const connectPolarFn = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(AthleteSettings, {
      props: {
        athlete,
        editAthlete: vi.fn(),
        syncActivitiesFn: vi.fn(),
        connectPolarFn,
        disconnectPolarFn: vi.fn(),
      },
    });
    const connect = wrapper.findAll("button").find((b) => b.text() === "Connect Polar");
    await connect!.trigger("click");
    await flushPromises();
    expect(connectPolarFn).toHaveBeenCalled();
  });

  it("hides Connect Polar when AccessLink is not configured", () => {
    const wrapper = mount(AthleteSettings, {
      props: {
        athlete: { ...athlete, polar_configured: false },
        editAthlete: vi.fn(),
        syncActivitiesFn: vi.fn(),
      },
    });
    expect(wrapper.text()).toContain("Polar AccessLink is not configured on this server.");
    expect(wrapper.findAll("button").some((b) => b.text() === "Connect Polar")).toBe(false);
  });
});

describe("AthleteSettings personal info", () => {
  it("sends the edited age as a number", async () => {
    const { wrapper, editAthlete } = mountSettings();

    const edit = wrapper.findAll("button").find((b) => b.text() === "Edit");
    await edit!.trigger("click");

    const age = wrapper.get('[aria-label="Age"]');
    await age.setValue("34");
    await wrapper.get(".edit-form").trigger("submit");
    await flushPromises();

    expect(editAthlete).toHaveBeenCalledWith(
      expect.objectContaining({
        settings_patch: expect.objectContaining({ age: 34 }),
      })
    );
  });
});

describe("AthleteSettings connector and coach wording", () => {
  it("shows who connected the workspace", () => {
    const { wrapper } = mountSettings({
      athlete: {
        ...athlete,
        tp_athlete_id: 4242,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true, needs_reconnect: false },
      },
    });
    expect(wrapper.text()).toContain("Connected by you");

    const other = mountSettings({
      athlete: {
        ...athlete,
        tp_athlete_id: 4242,
        tp_connected_by: { display_name: "Anna Costa", is_caller: false, needs_reconnect: false },
      },
    });
    expect(other.wrapper.text()).toContain("Connected by Anna Costa");
  });

  it("uses the coach wording in the S6 roster picker", async () => {
    const listTpAthletesFn = vi.fn<() => Promise<CoachTpAthlete[]>>().mockResolvedValue(roster);
    const wrapper = mount(AthleteSettings, {
      props: {
        athlete: { ...athlete, first_name: "Léa", last_name: "Martin" },
        editAthlete: vi.fn(),
        syncActivitiesFn: vi.fn(),
        listTpAthletesFn,
        connectTpFn: vi.fn(),
        isOwner: false,
      },
    });

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect to TrainingPeaks")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain(
      "Choose Léa in your own TrainingPeaks roster. Syncs will use your account."
    );
    expect(wrapper.findAll("button").some((b) => b.text() === "Connect")).toBe(true);
    expect(wrapper.findAll("button").some((b) => b.text() === "Cancel")).toBe(true);
  });

  it("does not show the coach wording to the owner", async () => {
    const listTpAthletesFn = vi.fn<() => Promise<CoachTpAthlete[]>>().mockResolvedValue(roster);
    const wrapper = mount(AthleteSettings, {
      props: {
        athlete: { ...athlete, first_name: "Léa", last_name: "Martin" },
        editAthlete: vi.fn(),
        syncActivitiesFn: vi.fn(),
        listTpAthletesFn,
        connectTpFn: vi.fn(),
        isOwner: true,
      },
    });
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect to TrainingPeaks")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.text()).not.toContain("Choose Léa in your own TrainingPeaks roster");
  });
});

describe("AthleteSettings permission request date", () => {
  it("shows Ask again on a later day after the request", async () => {
    const askedAt = new Date(Date.now() - 86_400_000).toISOString();
    const requestIntegrationAccessFn = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(AthleteSettings, {
      props: {
        athlete: {
          ...athlete,
          can_manage_integrations: false,
          integrations_requested_at: askedAt,
        },
        editAthlete: vi.fn(),
        syncActivitiesFn: vi.fn(),
        requestIntegrationAccessFn,
      },
    });
    expect(wrapper.text()).toContain("Asked on");
    const again = wrapper.findAll("button").find((b) => b.text() === "Ask again");
    expect(again).toBeTruthy();
    expect(again!.attributes("disabled")).toBeUndefined();
    await again!.trigger("click");
    await flushPromises();
    expect(requestIntegrationAccessFn).toHaveBeenCalled();
  });
});
