import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { RidePowerCurve } from "../lib/api";
import WorkoutMeanMaxChart from "./WorkoutMeanMaxChart.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import EffortSlider from "./EffortSlider.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

const ride: RidePowerCurve = {
  workout_id: 7,
  athlete_id: "a1",
  points: [{ duration_s: 60, max_power: 400, samples_count: 60 }],
};

describe("WorkoutMeanMaxChart", () => {
  it("keeps the ride first and exposes editable comparison windows", async () => {
    const wrapper = mount(WorkoutMeanMaxChart, {
      props: {
        title: "Mean Max Power",
        unit: "W",
        ride,
        rideRange: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        windows: [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-sky", afterWork: 0 }],
        series: [{ id: "pcw-1", color: "--data-sky", points: [], rideCount: 4 }],
        allowComparisons: true,
      },
    });

    const legendRows = wrapper.findAll("[data-dropdown-trigger] .series");
    expect(legendRows).toHaveLength(2);
    expect(legendRows[0].text()).toContain("Aug 19, 2026");

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.findAll(".curve")[0].text()).toContain("This ride");
    expect(wrapper.findAll(".curve")[0].text()).toContain("Aug 19, 2026");
    await wrapper.get('[aria-label^="Remove curve"]').trigger("click");
    expect(wrapper.emitted("update:windows")?.[0]).toEqual([[]]);
  });

  it("keeps the legend visible with a message while the ride curve is missing", async () => {
    const wrapper = mount(WorkoutMeanMaxChart, {
      props: {
        title: "Mean Max Power",
        ride: null,
        rideRange: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        windows: [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-sky", afterWork: 0 }],
        series: [{ id: "pcw-1", color: "--data-sky", points: [], rideCount: 4 }],
        placeholder: "Loading power curves…",
      },
    });

    expect(wrapper.text()).toContain("Loading power curves…");
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.findAll(".curve")).toHaveLength(2);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });

  it("divides only this ride by the ride-day weight", () => {
    const wrapper = mount(WorkoutMeanMaxChart, {
      props: {
        title: "Mean Max Power",
        unit: "W/kg",
        perKg: true,
        weightKg: 50,
        ride,
        rideRange: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        windows: [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-sky", afterWork: 0 }],
        series: [
          {
            id: "pcw-1",
            color: "--data-sky",
            points: [
              {
                duration_s: 60,
                max_power: 5.5,
                p50: null,
                p90: null,
                p95: null,
                p99: null,
                best_day: "2026-08-19",
                samples_count: 1,
                ride_count: 1,
              },
            ],
            rideCount: 4,
          },
        ],
      },
    });

    const chart = wrapper.getComponent(PowerCurveCompare);
    expect(chart.props("unit")).toBe("W/kg");
    expect(chart.props("ride")!.points[0]!.max_power).toBe(8);
    expect(chart.props("windows")![0]!.points[0]!.max_power).toBe(5.5);
  });

  it("shows effort chips, ride total work and a disabled hint on the ride slider", async () => {
    const wrapper = mount(WorkoutMeanMaxChart, {
      props: {
        title: "Mean Max Power",
        unit: "W",
        perKg: false,
        weightKg: 50,
        ride,
        rideRange: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        rideAfterWork: 1000,
        rideTotalWork: 1200,
        effortMaxWork: 2300,
        rideEffortDisabled: true,
        rideEffortHint: "Clear the selected range to set an effort level",
        windows: [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-sky", afterWork: 1000 }],
        series: [{ id: "pcw-1", color: "--data-sky", points: [], rideCount: 4, maxWork: 1500 }],
        allowComparisons: true,
      },
    });

    const legendRows = wrapper.findAll("[data-dropdown-trigger] .series");
    expect(legendRows[0].text()).toContain("This ride");
    expect(legendRows[0].text()).not.toContain("kJ");
    expect(legendRows[1].text()).toContain("≥1,000 kJ");

    await wrapper.setProps({ rideEffortDisabled: false });
    expect(wrapper.findAll("[data-dropdown-trigger] .series")[0].text()).toContain("≥1,000 kJ");
    await wrapper.setProps({ rideEffortDisabled: true });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const fixed = wrapper.get(".curve.fixed");
    expect(fixed.get(".section-note").text()).toBe("Ride reached 1,200 kJ");
    expect(fixed.get(".curve-title").text()).not.toContain("kJ");
    const fixedSlider = wrapper.getComponent(EffortSlider);
    expect(fixedSlider.props("disabled")).toBe(true);
    expect(fixedSlider.props("hint")).toContain("Clear the selected range");
    expect(fixedSlider.props("maxValue")).toBe(1200);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);

    fixedSlider.vm.$emit("update:modelValue", 500);
    expect(wrapper.emitted("update:rideAfterWork")?.[0]).toEqual([500]);
    // Moving the slider leaves the fixed curve's settings open.
    expect(wrapper.find(".dropdown-panel .curve.fixed .editor").exists()).toBe(true);

    await wrapper.get(".curve:not(.fixed) .curve-title").trigger("click");
    const sliders = wrapper.findAllComponents(EffortSlider);
    expect(sliders).toHaveLength(1);
    expect(sliders[0].props("maxValue")).toBe(1500);
    expect(wrapper.find(".dropdown-panel .curve:not(.fixed) .editor").exists()).toBe(true);
  });
});
