import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import MetricChart from "./MetricChart.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

const baseProps = {
  title: "Power",
  colorToken: "--data-brand" as const,
  fillColorToken: "--data-brand-fill-soft" as const,
  unit: "W",
  xs: [0, 900, 1800, 2700, 3600],
  ys: [100, 150, 200, 175, 125],
  totalDuration: 3600,
  range: null,
};

describe("MetricChart", () => {
  it("fills the area under the selected interval and keeps the whole curve coloured", () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 1350, end: 2700 } },
    });
    const datasets = wrapper.findComponent({ name: "Line" }).props("data").datasets;

    expect(datasets[0].fill).toBe("origin");
    expect(datasets[0].data).toEqual([
      { x: 1350, y: 175 },
      { x: 1800, y: 200 },
      { x: 2700, y: 175 },
    ]);
    expect(datasets[1].data.map((point: { y: number | null }) => point.y)).toEqual(baseProps.ys);
  });

  it("leaves the area unfilled while the whole ride is shown", () => {
    const wrapper = mount(MetricChart, { props: baseProps });

    expect(wrapper.findComponent({ name: "Line" }).props("data").datasets[0].data).toEqual([]);
  });

  it("updates a boundary while dragging its x-axis cursor", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    const overlay = wrapper.get(".x-cursors").element as HTMLDivElement;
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

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));

    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 3600 }]);
    window.dispatchEvent(new MouseEvent("mouseup"));
  });

  it("supports keyboard changes and clears a full-extent selection", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 3600 } },
    });
    const start = wrapper.findAll(".x-cursor")[0];

    await start.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 918, end: 3600 }]);

    await start.trigger("keydown", { key: "Home" });
    expect(wrapper.emitted("update:range")?.[1]).toEqual([null]);
  });
});
