import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import RouteMap from "./RouteMap.vue";
import WorkoutMetricDetails from "./WorkoutMetricDetails.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

const points = [
  {
    t: 0,
    d: 0,
    lat: 45,
    lng: 6,
    alt: 100,
    speed: null,
    power: 180,
    hr: 120,
    cadence: 80,
    temp: null,
  },
  {
    t: 1800,
    d: 15000,
    lat: 45.1,
    lng: 6.1,
    alt: 150,
    speed: null,
    power: 220,
    hr: 145,
    cadence: 88,
    temp: null,
  },
  {
    t: 3600,
    d: 30000,
    lat: 45.2,
    lng: 6.2,
    alt: 100,
    speed: null,
    power: 200,
    hr: 135,
    cadence: 84,
    temp: null,
  },
];

describe("WorkoutMetricDetails", () => {
  it("summarizes the selection and sends it to the map", () => {
    const range = { start: 0, end: 1800 };
    const wrapper = mount(WorkoutMetricDetails, {
      props: {
        points,
        bounds: { min_lat: 45, max_lat: 45.2, min_lng: 6, max_lng: 6.2 },
        hasGps: true,
        loading: false,
        totalDuration: 3600,
        elevation: [100, 150, 100],
        metricUnit: "W",
        metricValues: [180, 220, 200],
        colorToken: "--data-slate",
        fillColorToken: "--data-slate-fill-soft",
        range,
        axis: "time",
      },
      global: {
        stubs: {
          RouteMap: {
            name: "RouteMap",
            props: ["points", "bounds", "cursorPoint", "selectedRange"],
            template: '<div class="route-map-stub" />',
          },
        },
      },
    });

    expect(wrapper.get("h2").text()).toBe("Range selection");
    expect(wrapper.get(".selection-stats").text()).not.toContain("Selected");
    expect(wrapper.get(".selection-stats").text()).toContain("200.0 W");
    expect(wrapper.get(".selection-stats").text()).toContain("180.0 W");
    expect(wrapper.get(".selection-stats").text()).toContain("220.0 W");
    expect(wrapper.findComponent(RouteMap).props("selectedRange")).toEqual(range);
  });
});
