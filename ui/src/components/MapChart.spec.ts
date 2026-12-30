import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { Line } from "vue-chartjs";
import type { AthleteMap } from "../lib/api";
import MapChart from "./MapChart.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-stub" />',
  },
}));

const sampleMap: AthleteMap = {
  athlete_id: "a1",
  start: "2026-01-01",
  end: "2026-04-01",
  period: "3m",
  ride_count: 24,
  slope: -29.5,
  intercept: 392,
  r_squared: 0.984,
  residual_sd: 8.5,
  fit_points: [
    { duration_s: 600, max_power: 326 },
    { duration_s: 1200, max_power: 305 },
    { duration_s: 3600, max_power: 271 },
  ],
  candidates: [
    { duration_s: 180, max_power: 390, status: "above" },
    { duration_s: 360, max_power: 339, status: "in_band" },
  ],
  map_power: 339,
  map_duration_s: 360,
  fit_min_s: 600,
  fit_max_s: 14400,
  candidate_min_s: 180,
  candidate_max_s: 480,
};

describe("MapChart", () => {
  it("renders the Pinot & Grappe model brief, formula, and parameter chips", () => {
    const wrapper = mount(MapChart, { props: { data: sampleMap } });

    const brief = wrapper.get(".brief-strip").text();
    expect(brief).toContain("Pinot & Grappe (2014)");
    expect(brief).toContain("P(t) = -29.5 · ln(t) + 392");
    expect(brief).toContain("339 W");
    expect(brief).toContain("6m");
    expect(brief).toContain("0.984");
    expect(brief).toContain("8.5 W");
    expect(wrapper.getComponent(Line).props("plugins")).toHaveLength(1);
  });

  it("formats W/kg values and shows a hint when no deflection is found", () => {
    const wrapper = mount(MapChart, {
      props: {
        data: { ...sampleMap, map_power: null, map_duration_s: null, residual_sd: 0.12 },
        perKg: true,
      },
    });

    expect(wrapper.text()).toContain("0.12 W/kg");
    expect(wrapper.text()).toContain("No deflection found");
  });
});
