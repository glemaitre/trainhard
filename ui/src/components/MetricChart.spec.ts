import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import ChartAxisToggle from "./ChartAxisToggle.vue";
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

/** jsdom lays nothing out, so the cursor track needs a width to drag over. */
function stubOverlayWidth(wrapper: ReturnType<typeof mount>) {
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
}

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

  it("scales the ride, selection, overlay, axis, and tooltip by the ride-day weight", () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        range: { start: 1350, end: 2700 },
        perKg: true,
        weightKg: 50,
        overlayXs: [30, 90],
        overlayYs: [200, 200],
      },
    });
    const line = wrapper.findComponent({ name: "Line" });
    const datasets = line.props("data").datasets;

    expect(datasets[0].data.map((point: { y: number }) => point.y)).toEqual([3.5, 4, 3.5]);
    expect(datasets[1].data.map((point: { y: number }) => point.y)).toEqual([2, 3, 4, 3.5, 2.5]);
    expect(datasets[2].data.map((point: { y: number }) => point.y)).toEqual([4, 4]);
    expect(line.props("options").scales.y.title.text).toBe("W/kg");
    expect(
      line.props("options").plugins.tooltip.callbacks.label({
        datasetIndex: 1,
        parsed: { y: 3.456 },
      })
    ).toBe("Power: 3.46 W/kg");
  });

  it("leaves the area unfilled while the whole ride is shown", () => {
    const wrapper = mount(MetricChart, { props: baseProps });

    expect(wrapper.findComponent({ name: "Line" }).props("data").datasets[0].data).toEqual([]);
  });

  it("hides interval cursors when selection is disabled", () => {
    const wrapper = mount(MetricChart, { props: { ...baseProps, selectable: false } });

    expect(wrapper.find(".x-cursors").exists()).toBe(false);
  });

  it("offers the x-axis domain only when distance samples exist", async () => {
    const timeOnly = mount(MetricChart, { props: baseProps });
    expect(timeOnly.find("[data-dropdown-trigger]").exists()).toBe(false);
    expect(timeOnly.get(".static-title").text()).toBe("Power");
    expect(timeOnly.findComponent(ChartAxisToggle).exists()).toBe(false);

    const withDistance = mount(MetricChart, {
      props: { ...baseProps, distanceXs: [0, 1000, 2000, 3000, 4000] },
    });
    await withDistance.get("[data-dropdown-trigger]").trigger("click");
    expect(withDistance.findComponent(ChartAxisToggle).exists()).toBe(true);
    expect(withDistance.text()).not.toContain("Curves");
  });

  it("emits the smoothing choice from the plot legend", async () => {
    const wrapper = mount(MetricChart, { props: { ...baseProps, smoothing: 1 } });
    await wrapper.get("[data-dropdown-trigger]").trigger("click");

    const smoothing = wrapper.get('[aria-label="Power smoothing"]');
    const buttons = smoothing.findAll("button");
    expect(buttons.map((button) => button.text())).toEqual(["1s", "5s", "30s"]);
    expect(buttons[0].attributes("aria-pressed")).toBe("true");

    await buttons[1].trigger("click");
    expect(wrapper.emitted("update:smoothing")).toEqual([[5]]);
  });

  it("lists measured and planned series with distinct colours and toggles them", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        overlayXs: [30, 90],
        overlayYs: [200, 200],
        overlayLabel: "Planned block layout",
        overlayScore: 0.92,
      },
    });
    const trigger = wrapper.get("[data-dropdown-trigger]");

    expect(trigger.get("i").classes()).toContain("fa-chevron-down");
    await trigger.trigger("click");

    const options = wrapper.findAll(".option");
    expect(options.map((option) => option.text())).toEqual([
      "Measured power",
      "Planned block layout (r = 0.92)",
    ]);
    expect(options[0].attributes("aria-pressed")).toBe("true");
    expect(options[0].get(".swatch").attributes("style")).toContain("var(--data-brand)");
    expect(options[1].get(".swatch").attributes("style")).toContain("var(--content-primary)");
    expect(options[1].get(".swatch").classes()).toContain("dashed");
    expect(trigger.get("i").classes()).toContain("fa-chevron-up");

    await options[1].trigger("click");
    const datasets = wrapper.findComponent({ name: "Line" }).props("data").datasets;
    expect(datasets[1].hidden).toBe(false);
    expect(datasets[2].hidden).toBe(true);
  });

  it("keeps the measured curve visible when its planned overlay disappears", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        overlayXs: [30, 90],
        overlayYs: [200, 200],
      },
    });
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const measured = wrapper
      .findAll(".option")
      .find((option) => option.text() === "Measured power")!;
    await measured.trigger("click");

    let datasets = wrapper.findComponent({ name: "Line" }).props("data").datasets;
    expect(datasets[0].hidden).toBe(true);
    expect(datasets[1].hidden).toBe(true);

    await wrapper.setProps({ overlayXs: undefined, overlayYs: undefined });
    datasets = wrapper.findComponent({ name: "Line" }).props("data").datasets;
    expect(datasets[0].hidden).toBe(false);
    expect(datasets[1].hidden).toBe(false);
  });

  it("draws the planned targets over the measured curve", () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, overlayXs: [30, 90], overlayYs: [200, 200] },
    });
    const datasets = wrapper.findComponent({ name: "Line" }).props("data").datasets;

    expect(datasets[2].order).toBeLessThan(datasets[1].order ?? 0);
  });

  it("keeps the whole ride on the x-axis and the cursors on the selected bounds", () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 1800 } },
    });
    const x = wrapper.findComponent({ name: "Line" }).props("options").scales.x;

    expect(x.min).toBeUndefined();
    expect(x.max).toBeUndefined();
    const cursors = wrapper.findAll(".x-cursor");
    expect(cursors[0].attributes("style")).toContain("left: 25%");
    expect(cursors[1].attributes("style")).toContain("left: 50%");
  });

  it("plots the planned overlay at the distance covered at each prescribed time", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 10, 20],
        ys: [100, 150, 120],
        distanceXs: [0, 100, 400],
        totalDuration: 20,
        overlayXs: [5, 15],
        overlayYs: [200, 200],
      },
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distance")!
      .trigger("click");

    const overlay = wrapper.findComponent({ name: "Line" }).props("data").datasets[2].data;
    expect(overlay).toEqual([
      { x: 50, y: 200 },
      { x: 250, y: 200 },
    ]);
    expect(
      wrapper.findComponent({ name: "Line" }).props("options").scales.x.ticks.callback(1000)
    ).toBe("1.0 km");
    expect(wrapper.findComponent({ name: "Line" }).props("data").datasets[1].data).toEqual([
      { x: 0, y: 100 },
      { x: 100, y: 150 },
      { x: 400, y: 120 },
    ]);
  });

  it("keeps range updates in seconds while the plot is distance", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 1800, 3600],
        ys: [100, 150, 120],
        distanceXs: [0, 10000, 40000],
        totalDuration: 3600,
      },
    });
    stubOverlayWidth(wrapper);
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distance")!
      .trigger("click");

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));

    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 1800, end: 3600 }]);
    window.dispatchEvent(new MouseEvent("mouseup"));
  });

  it("reports the plot area so a lap strip can line up with the x-axis", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    const root = wrapper.element as HTMLElement;
    const rect = (left: number, right: number) =>
      ({ left, right, width: right - left, toJSON: () => ({}) }) as DOMRect;
    root.getBoundingClientRect = () => rect(0, 500);
    const canvas = document.createElement("canvas");
    canvas.getBoundingClientRect = () => rect(17, 483);

    const plugin = wrapper.findComponent({ name: "Line" }).props("plugins")[0];
    plugin.afterLayout({
      canvas,
      width: 466,
      height: 140,
      chartArea: { left: 30, right: 460, top: 10, bottom: 120 },
    });
    await wrapper.vm.$nextTick();

    // 17px of card chrome plus the 30px y-axis gutter; 17px plus 6px on the right.
    expect(wrapper.emitted("plot-area")?.at(-1)).toEqual([{ left: 47, right: 23 }]);
  });

  it("updates a boundary while dragging its x-axis cursor", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));

    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 3600 }]);
    window.dispatchEvent(new MouseEvent("mouseup"));
  });

  it("keeps following the pointer once the range it emitted comes back in", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));
    await wrapper.setProps({ range: { start: 900, end: 3600 } });
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 100 }));

    expect(wrapper.emitted("update:range")?.[1]).toEqual([{ start: 1800, end: 3600 }]);
    window.dispatchEvent(new MouseEvent("mouseup"));
  });

  it("drags with pointer events and ends the drag on blur", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("pointerdown", { pointerId: 1 });
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 50, pointerId: 1 }));
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 3600 }]);

    window.dispatchEvent(new Event("blur"));
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 100, pointerId: 1 }));
    expect(wrapper.emitted("update:range")).toHaveLength(1);
  });

  it("supports keyboard changes and clears a full-extent selection", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    const start = wrapper.findAll(".x-cursor")[0];

    await start.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 18, end: 3600 }]);

    await start.trigger("keydown", { key: "Home" });
    expect(wrapper.emitted("update:range")?.[1]).toEqual([null]);
  });
});
