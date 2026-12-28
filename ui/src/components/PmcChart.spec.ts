import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

vi.mock("vue-chartjs", () => ({
  Chart: {
    name: "Chart",
    props: ["data", "options", "type"],
    template: '<div class="chart-stub" />',
  },
}));

import PmcChart from "./PmcChart.vue";

const points = [{ day: "2026-08-23", tss: 80, ctl: 50, atl: 60, tsb: -10 }];

describe("PmcChart", () => {
  it("draws every curve by default", () => {
    const wrapper = mount(PmcChart, { props: { points, forecastStart: null } });

    expect(
      wrapper
        .getComponent({ name: "Chart" })
        .props("data")
        .datasets.map((d: any) => d.label)
    ).toEqual(["TSS", "Fitness (CTL)", "Fatigue (ATL)", "Form (TSB)"]);
  });

  it("draws only the curves the parent legend keeps", () => {
    const wrapper = mount(PmcChart, {
      props: { points, forecastStart: null, series: ["TSS", "Form (TSB)"] },
    });

    expect(
      wrapper
        .getComponent({ name: "Chart" })
        .props("data")
        .datasets.map((d: any) => d.label)
    ).toEqual(["TSS", "Form (TSB)"]);
    expect(wrapper.findAll(".pmc-legend-item").map((el) => el.text())).toEqual([
      "TSS",
      "Form (TSB)",
    ]);
  });
});
