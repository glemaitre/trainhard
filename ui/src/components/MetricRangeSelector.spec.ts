import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MetricRangeSelector from "./MetricRangeSelector.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

const baseProps = {
  colorToken: "--data-slate" as const,
  fillColorToken: "--data-slate-fill-soft" as const,
  times: [0, 1800, 3600],
  distancesM: [0, 15000, 30000],
  elevation: [100, 150, 100],
  totalDuration: 3600,
  axis: "time" as const,
  range: null,
};

beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    callback(0);
    return 1;
  });
  vi.stubGlobal("cancelAnimationFrame", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("MetricRangeSelector", () => {
  it("labels elevation and shows the selected bounds in the legend", () => {
    const wrapper = mount(MetricRangeSelector, {
      props: { ...baseProps, range: { start: 1800, end: 3600 } },
    });

    expect(wrapper.find(".lap-seg").exists()).toBe(false);
    expect(wrapper.find(".reset-btn").exists()).toBe(false);
    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.text()).toContain("Data selectorfrom30mto1:00");
    expect(trigger.findAll(".date").map((value) => value.text())).toEqual(["30m", "1:00"]);
    expect(wrapper.get(".legend-tooltip").text()).toBe(
      "Drag the handles to analyse a portion of this activity."
    );
    expect(wrapper.findComponent({ name: "Line" }).props("options").scales.y.title.text).toBe(
      "Elevation (m)"
    );
  });

  it("lets the legend pick km as the brush axis", async () => {
    const wrapper = mount(MetricRangeSelector, { props: baseProps });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.findAll(".axis-option").map((option) => option.text())).toEqual([
      "Elapsed time",
      "Distance",
    ]);
    await wrapper.get(".axis-option:nth-child(2)").trigger("click");

    expect(wrapper.emitted("update:axis")?.[0]).toEqual(["distance"]);
  });

  it("updates the selected boundary while dragging", async () => {
    const wrapper = mount(MetricRangeSelector, { props: baseProps });
    const overlay = wrapper.get(".brush-overlay").element as HTMLDivElement;
    overlay.getBoundingClientRect = () =>
      ({
        left: 0,
        right: 200,
        top: 0,
        bottom: 140,
        width: 200,
        height: 140,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      }) as DOMRect;

    await wrapper.findAll(".handle")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));

    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 3600 }]);
    window.dispatchEvent(new MouseEvent("mouseup"));
  });
});
