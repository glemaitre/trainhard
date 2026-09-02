import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SleepHypnogram from "./SleepHypnogram.vue";

describe("SleepHypnogram", () => {
  it("sizes stages by duration and labels whole hours", () => {
    const wrapper = mount(SleepHypnogram, {
      props: {
        entries: { "23:00": 3, "00:00": 4, "01:00": 2 },
        sleepStart: "2026-08-19T23:00:00+02:00",
        sleepEnd: "2026-08-20T03:00:00+02:00",
      },
    });

    const stages = wrapper.findAll(".stage");
    expect(stages).toHaveLength(3);
    expect(stages[0].attributes("style")).toContain("width: 25%");
    expect(stages[2].attributes("style")).toContain("width: 50%");
    expect(wrapper.findAll(".tick-label").map((tick) => tick.text())).toEqual([
      "00:00",
      "01:00",
      "02:00",
    ]);
    expect(wrapper.get(".axis").text()).toContain("23:00");
    expect(wrapper.get(".axis").text()).toContain("03:00");
  });

  it("drops hour labels that would collide with the onset and wake labels", () => {
    const wrapper = mount(SleepHypnogram, {
      props: {
        entries: { "23:50": 3 },
        sleepStart: "2026-08-19T23:50:00+02:00",
        sleepEnd: "2026-08-20T07:10:00+02:00",
      },
    });

    const labels = wrapper.findAll(".tick-label").map((tick) => tick.text());
    expect(labels).not.toContain("00:00");
    expect(labels).not.toContain("07:00");
    expect(labels).toContain("01:00");
    expect(wrapper.findAll(".tick")).toHaveLength(8);
  });

  it("renders nothing without a hypnogram", () => {
    const wrapper = mount(SleepHypnogram, {
      props: { entries: null, sleepStart: null, sleepEnd: null },
    });

    expect(wrapper.find(".hypnogram").exists()).toBe(false);
  });
});
