import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import PlannedRouteElevationChart from "./PlannedRouteElevationChart.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options"],
    template: '<div class="line-chart-stub" />',
  },
}));

const points = [
  { lat: 46, lng: 7, distance_m: 0, elevation_m: 500 },
  { lat: 46.1, lng: 7.1, distance_m: 1500, elevation_m: 550 },
  { lat: 46.2, lng: 7.2, distance_m: 3000, elevation_m: 525 },
];

describe("PlannedRouteElevationChart", () => {
  it("plots elevation against distance with the standard legend", () => {
    const wrapper = mount(PlannedRouteElevationChart, { props: { points } });
    const chart = wrapper.findComponent({ name: "Line" });

    expect(wrapper.text()).toContain("Elevation");
    expect(chart.props("data").datasets[0].data).toEqual([
      { x: 0, y: 500 },
      { x: 1500, y: 550 },
      { x: 3000, y: 525 },
    ]);
    expect(chart.props("options").scales.x.title.text).toBe("Distance");
    expect(chart.props("options").scales.x.ticks.callback(1500)).toBe("1.5 km");
  });

  it("emits the hovered route point and clears it on leave", async () => {
    const wrapper = mount(PlannedRouteElevationChart, { props: { points } });
    const options = wrapper.findComponent({ name: "Line" }).props("options");

    options.onHover({}, [{ index: 1 }]);
    await wrapper.trigger("mouseleave");

    expect(wrapper.emitted("hover")).toEqual([[points[1]], [null]]);
  });
});
