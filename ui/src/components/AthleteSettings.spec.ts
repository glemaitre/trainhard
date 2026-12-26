import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import AthleteSettings from "./AthleteSettings.vue";
import type { AthleteDetail } from "../lib/api";

const athlete: AthleteDetail = {
  athlete_id: "00000000-0000-0000-0000-000000000001",
  tp_athlete_id: null,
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
  polar_configured: true,
  polar_user_id: null,
  polar_connected_at: null,
  polar_last_synced_at: null,
};

function mountSettings(editAthlete = vi.fn().mockResolvedValue(undefined)) {
  const wrapper = mount(AthleteSettings, {
    props: {
      athlete,
      editAthlete,
      syncActivitiesFn: vi.fn().mockResolvedValue(undefined),
    },
  });
  return { wrapper, editAthlete };
}

describe("AthleteSettings TrainingPeaks connect", () => {
  it("links the workspace to the entered TrainingPeaks athlete id", async () => {
    const { wrapper, editAthlete } = mountSettings();

    const open = wrapper.findAll("button").find((b) => b.text() === "Connect to TrainingPeaks");
    await open!.trigger("click");

    await wrapper.get(".connect-form input").setValue("5783250");
    await wrapper.get(".connect-form").trigger("submit");
    await flushPromises();

    expect(editAthlete).toHaveBeenCalledWith({ tp_athlete_id: 5783250 });
    expect(wrapper.emitted("updated")).toBeTruthy();
  });

  it("reports an invalid id instead of calling the API", async () => {
    const { wrapper, editAthlete } = mountSettings();

    const open = wrapper.findAll("button").find((b) => b.text() === "Connect to TrainingPeaks");
    await open!.trigger("click");

    await wrapper.get(".connect-form").trigger("submit");
    await flushPromises();

    expect(editAthlete).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("Enter a valid TrainingPeaks athlete id.");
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
