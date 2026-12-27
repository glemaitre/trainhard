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
    expect(wrapper.text()).toContain("2 of 5 workouts. You can leave this page.");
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
