import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SyncProgressLog from "./SyncProgressLog.vue";

describe("SyncProgressLog", () => {
  it("shows integration and workout progress", () => {
    const wrapper = mount(SyncProgressLog, {
      props: {
        open: true,
        running: true,
        integration: "TrainingPeaks",
        current: 2,
        total: 5,
      },
    });

    expect(wrapper.text()).toContain("TrainingPeaks");
    expect(wrapper.text()).toContain("2 / 5 workouts");
    expect(wrapper.find(".fill").attributes("style")).toContain("40%");
  });

  it("waits for a total before showing the bar", () => {
    const wrapper = mount(SyncProgressLog, {
      props: {
        open: true,
        running: true,
        integration: "TrainingPeaks",
        current: 0,
        total: 0,
      },
    });

    expect(wrapper.text()).toContain("Listing workouts…");
    expect(wrapper.find(".track").exists()).toBe(false);
  });

  it("shows an interrupted sync as incomplete", () => {
    const wrapper = mount(SyncProgressLog, {
      props: {
        open: true,
        running: false,
        integration: "TrainingPeaks",
        current: 0,
        total: 0,
        message: "Sync stopped when the API restarted; start it again to resume.",
      },
    });

    expect(wrapper.text()).toContain("Sync stopped when the API restarted");
    expect(wrapper.text()).toContain("start it again to resume");
    expect(wrapper.text()).not.toContain("No workouts");
  });

  it("is hidden when open is false", () => {
    const wrapper = mount(SyncProgressLog, {
      props: {
        open: false,
        running: false,
        integration: "TrainingPeaks",
        current: 0,
        total: 0,
      },
    });

    expect(wrapper.find(".sync-log").exists()).toBe(false);
  });
});
