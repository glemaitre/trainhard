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
function stubOverlayWidth(wrapper: ReturnType<typeof mount>, width = 200) {
  const overlay = wrapper.get(".x-cursors").element as HTMLDivElement;
  overlay.getBoundingClientRect = () =>
    ({
      left: 0,
      right: width,
      top: 0,
      bottom: 140,
      width,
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
      scales: {
        y: { width: 30 },
        x: {
          ticks: [{ value: 0 }, { value: 1800 }, { value: 3600 }],
          getPixelForValue: (value: number) => 30 + (value / 3600) * 430,
        },
      },
    });
    await wrapper.vm.$nextTick();

    // 17px of card chrome plus the 30px y-axis gutter; 17px plus 6px on the right.
    expect(wrapper.emitted("plot-area")?.at(-1)).toEqual([{ left: 47, right: 23 }]);
    expect(wrapper.emitted("x-axis-ticks")).toEqual([
      [
        [
          { label: "0m", position: 0 },
          { label: "30m", position: 50 },
          { label: "1:00", position: 100 },
        ],
      ],
    ]);
    await wrapper.setProps({ plotArea: { left: 47, right: 23 } });
    expect(wrapper.get(".x-cursors").attributes("style")).toContain("left: 30px");
    expect(wrapper.get(".x-cursors").attributes("style")).toContain("right: 6px");
  });

  it("re-emits identical ticks after zoom and domain changes", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    const root = wrapper.element as HTMLElement;
    const rect = (left: number, right: number) =>
      ({ left, right, width: right - left, toJSON: () => ({}) }) as DOMRect;
    root.getBoundingClientRect = () => rect(0, 500);
    const canvas = document.createElement("canvas");
    canvas.getBoundingClientRect = () => rect(17, 483);
    const chart = {
      canvas,
      width: 466,
      height: 140,
      chartArea: { left: 30, right: 460, top: 10, bottom: 120 },
      scales: {
        y: { width: 30 },
        x: {
          ticks: [{ value: 0 }, { value: 1800 }, { value: 3600 }],
          getPixelForValue: (value: number) => 30 + (value / 3600) * 430,
        },
      },
    };
    const plugin = wrapper.findComponent({ name: "Line" }).props("plugins")[0];

    plugin.afterLayout(chart);
    plugin.afterLayout(chart);
    expect(wrapper.emitted("x-axis-ticks")).toHaveLength(1);

    await wrapper.setProps({ zoomRange: { start: 0, end: 1800 } });
    plugin.afterLayout(chart);
    expect(wrapper.emitted("x-axis-ticks")).toHaveLength(2);
  });

  it("re-emits identical ticks after an x-domain change", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        distanceXs: [0, 1000, 2000, 3000, 4000],
        xDomain: "distance",
      },
    });
    const root = wrapper.element as HTMLElement;
    const rect = (left: number, right: number) =>
      ({ left, right, width: right - left, toJSON: () => ({}) }) as DOMRect;
    root.getBoundingClientRect = () => rect(0, 500);
    const canvas = document.createElement("canvas");
    canvas.getBoundingClientRect = () => rect(17, 483);
    const chart = {
      canvas,
      width: 466,
      height: 140,
      chartArea: { left: 30, right: 460, top: 10, bottom: 120 },
      scales: {
        y: { width: 30 },
        x: {
          ticks: [{ value: 0 }, { value: 1800 }, { value: 3600 }],
          getPixelForValue: (value: number) => 30 + (value / 3600) * 430,
        },
      },
    };
    const plugin = wrapper.findComponent({ name: "Line" }).props("plugins")[0];

    plugin.afterLayout(chart);
    expect(wrapper.emitted("x-axis-ticks")).toHaveLength(1);
    await wrapper.setProps({ xDomain: "time" });
    plugin.afterLayout(chart);
    expect(wrapper.emitted("x-axis-ticks")).toHaveLength(2);
  });

  it("does not emit range events for a click without dragging", async () => {
    const wrapper = mount(MetricChart, { props: { ...baseProps, compact: true } });

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mouseup"));

    expect(wrapper.emitted("update:range")).toBeUndefined();
    expect(wrapper.emitted("commit:range")).toBeUndefined();
  });

  it("updates a boundary while dragging its x-axis cursor", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));

    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 3600 }]);
    expect(wrapper.emitted("commit:range")).toBeUndefined();
    window.dispatchEvent(new MouseEvent("mouseup"));
    expect(wrapper.emitted("commit:range")).toBeUndefined();
  });

  it("commits a compact handle drag only on drop", async () => {
    const wrapper = mount(MetricChart, { props: { ...baseProps, compact: true } });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));
    expect(wrapper.emitted("commit:range")).toBeUndefined();
    window.dispatchEvent(new MouseEvent("mouseup"));

    expect(wrapper.emitted("commit:range")).toEqual([[{ start: 900, end: 3600 }]]);
  });

  it("commits a compact cursor drag when it is interrupted", async () => {
    const wrapper = mount(MetricChart, { props: { ...baseProps, compact: true } });
    stubOverlayWidth(wrapper);

    await wrapper.findAll(".x-cursor")[0].trigger("pointerdown", { pointerId: 1 });
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 50, pointerId: 1 }));
    expect(wrapper.emitted("commit:range")).toBeUndefined();

    window.dispatchEvent(new Event("blur"));
    expect(wrapper.emitted("commit:range")).toEqual([[{ start: 900, end: 3600 }]]);
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 100, pointerId: 1 }));
    expect(wrapper.emitted("update:range")).toHaveLength(1);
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

  it("keeps options stable and renders the compact hover cursor as a DOM overlay", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, compact: true, showXAxis: false, hoverTime: 1800 },
    });
    const line = wrapper.findComponent({ name: "Line" });
    const options = line.props("options");

    expect(wrapper.find("[data-dropdown-trigger]").exists()).toBe(false);
    expect(options.layout.padding.top).toBe(0);
    expect(options.plugins.tooltip.enabled).toBe(false);
    expect(options.scales.x.ticks.display).toBe(false);
    expect(wrapper.get(".hover-cursor").attributes("style")).toContain("left: 50%");
    expect(
      line.props("plugins").some((item: { id: string }) => item.id === "metric-hover-cursor")
    ).toBe(false);

    options.onHover(null, [{ index: 0, datasetIndex: 0 }]);
    expect(wrapper.emitted("hover")).toBeUndefined();
    options.onHover(null, [
      { index: 0, datasetIndex: 0 },
      { index: 2, datasetIndex: 1 },
    ]);
    expect(wrapper.emitted("hover")).toEqual([[1800]]);

    await wrapper.setProps({ hoverTime: 900 });
    expect(line.props("options")).toBe(options);
    expect(wrapper.get(".hover-cursor").attributes("style")).toContain("left: 25%");
  });

  it("emits natural y-axis width before applying only a larger shared width", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, compact: true, yAxisWidth: 72 },
    });
    const line = wrapper.findComponent({ name: "Line" });
    const scale = { width: 30 };
    line.props("options").scales.y.afterFit(scale);
    expect(scale.width).toBe(72);
    expect(wrapper.emitted("axis-width")?.at(-1)).toEqual([30]);

    await wrapper.setProps({ yAxisWidth: 90 });
    const resized = { width: 30 };
    line.props("options").scales.y.afterFit(resized);
    expect(resized.width).toBe(90);

    const wider = { width: 120 };
    line.props("options").scales.y.afterFit(wider);
    expect(wider.width).toBe(120);
    expect(wrapper.emitted("axis-width")?.at(-1)).toEqual([120]);

    const fractional = { width: 80.2 };
    line.props("options").scales.y.afterFit(fractional);
    expect(fractional.width).toBe(90);
    expect(wrapper.emitted("axis-width")?.at(-1)).toEqual([81]);
  });
});

describe("MetricChart controlled compact ranges", () => {
  it("uses a controlled zoom for slicing and hover", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        compact: true,
        range: { start: 900, end: 2700 },
        zoomRange: { start: 900, end: 2700 },
      },
    });
    const line = wrapper.findComponent({ name: "Line" });

    expect(line.props("options").scales.x.min).toBe(900);
    expect(line.props("options").scales.x.max).toBe(2700);
    expect(line.props("data").datasets[1].data).toEqual([
      { x: 900, y: 150 },
      { x: 1800, y: 200 },
      { x: 2700, y: 175 },
    ]);
    line.props("options").onHover(null, [{ datasetIndex: 1, index: 0 }]);
    line.props("options").onHover(null, [{ datasetIndex: 1, index: 2 }]);
    expect(wrapper.emitted("hover")).toEqual([[900], [2700]]);

    await wrapper.setProps({ zoomRange: null });
    expect(line.props("options").scales.x.min).toBeUndefined();
    expect(line.props("data").datasets[1].data).toHaveLength(baseProps.xs.length);
  });

  it("uses a controlled brush preview for the band, readout, and cursors", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, compact: true, brushRange: { start: 900, end: 1800 } },
    });

    expect(wrapper.get(".brush-band").attributes("style")).toContain("left: 25%");
    expect(wrapper.get(".brush-band").attributes("style")).toContain("width: 25%");
    expect(wrapper.get(".brush-readout").text()).toBe("15m – 30m");
    const cursors = wrapper.findAll(".x-cursor");
    expect(cursors[0].attributes("style")).toContain("left: 25%");
    expect(cursors[1].attributes("style")).toContain("left: 50%");
    const line = wrapper.findComponent({ name: "Line" });
    line.props("options").onHover(null, [{ datasetIndex: 1, index: 0 }]);
    expect(wrapper.emitted("hover")).toBeUndefined();

    await wrapper.setProps({ brushRange: null });
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.find(".brush-readout").exists()).toBe(false);
    line.props("options").onHover(null, [{ datasetIndex: 1, index: 0 }]);
    expect(wrapper.emitted("hover")).toEqual([[0]]);
  });
});

describe("MetricChart interval zoom", () => {
  function chartLine(wrapper: ReturnType<typeof mount>) {
    return wrapper.findComponent({ name: "Line" });
  }

  async function zoomIn(wrapper: ReturnType<typeof mount>) {
    await wrapper.get('button[aria-label="Zoom interval"]').trigger("click");
  }

  it("shows controls only for selectable sub-ranges and allows a deeper zoom", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 2700 } },
    });
    const zoom = wrapper.get('button[aria-label="Zoom interval"]');
    expect(zoom.attributes("type")).toBe("button");
    expect(zoom.attributes("title")).toBe("Zoom interval");
    expect(zoom.get("i").classes()).toContain("fa-magnifying-glass-plus");
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(false);

    await zoom.trigger("click");
    const reset = wrapper.get('button[aria-label="Reset zoom"]');
    expect(reset.get("i").classes()).toContain("fa-magnifying-glass-minus");
    expect(wrapper.find('button[aria-label="Zoom interval"]').exists()).toBe(false);

    await wrapper.setProps({ range: { start: 1350, end: 1800 } });
    expect(wrapper.find('button[aria-label="Zoom interval"]').exists()).toBe(true);
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(true);
    expect(chartLine(wrapper).props("options").scales.x.min).toBe(900);
    expect(chartLine(wrapper).props("options").scales.x.max).toBe(2700);

    for (const props of [
      baseProps,
      { ...baseProps, range: { start: 0, end: 3600 } },
      { ...baseProps, range: { start: 900, end: 2700 }, selectable: false },
    ]) {
      const chart = mount(MetricChart, { props });
      expect(chart.find(".zoom-controls").exists()).toBe(false);
    }
  });

  it("slices measured and overlay series at interpolated bounds and preserves hover", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 600, 1200, 1800, 2400],
        ys: [0, 100, 200, 300, 400],
        totalDuration: 2400,
        range: { start: 300, end: 1500 },
        overlayXs: [0, 600, 1200, 1800, 2400],
        overlayYs: [400, 300, 200, 100, 0],
      },
    });
    await zoomIn(wrapper);

    const line = chartLine(wrapper);
    const options = line.props("options");
    expect(options.interaction).toEqual({ mode: "nearest", axis: "x", intersect: false });
    expect(options.scales.x.min).toBe(300);
    expect(options.scales.x.max).toBe(1500);
    expect(line.props("data").datasets[1].data).toEqual([
      { x: 300, y: 50 },
      { x: 600, y: 100 },
      { x: 1200, y: 200 },
      { x: 1500, y: 250 },
    ]);
    expect(line.props("data").datasets[2].data).toEqual([
      { x: 300, y: 350 },
      { x: 600, y: 300 },
      { x: 1200, y: 200 },
      { x: 1500, y: 150 },
    ]);

    options.onHover(null, [{ datasetIndex: 1, index: 0 }]);
    options.onHover(null, [{ datasetIndex: 1, index: 3 }]);
    expect(wrapper.emitted("hover")).toEqual([[300], [1500]]);
    expect(options.plugins.tooltip.callbacks.title([{ parsed: { x: 1500 } }])).toBe("25m");
    expect(options.plugins.tooltip.callbacks.label({ datasetIndex: 2, parsed: { y: 150 } })).toBe(
      "Block layout: 150.0 W"
    );
  });

  it("drags and moves cursors by keyboard within the zoomed viewport", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 2700 } },
    });
    await zoomIn(wrapper);
    stubOverlayWidth(wrapper);

    let cursors = wrapper.findAll(".x-cursor");
    expect(cursors[0].attributes("style")).toContain("left: 0%");
    expect(cursors[1].attributes("style")).toContain("left: 100%");
    expect(cursors[0].classes()).toContain("at-start");
    expect(cursors[1].classes()).toContain("at-end");
    expect(cursors[0].attributes("aria-valuemin")).toBe("900");
    expect(cursors[0].attributes("aria-valuemax")).toBe("2700");

    await cursors[0].trigger("mousedown");
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50 }));
    window.dispatchEvent(new MouseEvent("mouseup"));
    await wrapper.setProps({ range: { start: 1350, end: 2700 } });

    cursors = wrapper.findAll(".x-cursor");
    await cursors[0].trigger("keydown", { key: "ArrowRight" });
    await wrapper.setProps({ range: { start: 1359, end: 2700 } });
    await cursors[0].trigger("keydown", { key: "Home" });
    await wrapper.setProps({ range: { start: 900, end: 2700 } });
    await cursors[1].trigger("keydown", { key: "End" });

    expect(wrapper.emitted("update:range")).toEqual([
      [{ start: 1350, end: 2700 }],
      [{ start: 1359, end: 2700 }],
      [{ start: 900, end: 2700 }],
      [{ start: 900, end: 2700 }],
    ]);
  });

  it("resets without clearing range and follows external range changes", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 2700 } },
    });
    await zoomIn(wrapper);
    await wrapper.get('button[aria-label="Reset zoom"]').trigger("click");

    expect(wrapper.props("range")).toEqual({ start: 900, end: 2700 });
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();
    expect(chartLine(wrapper).props("data").datasets[1].data).toHaveLength(baseProps.xs.length);

    await zoomIn(wrapper);
    await wrapper.setProps({ range: null });
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(false);
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();

    await wrapper.setProps({ range: { start: 900, end: 1800 } });
    await zoomIn(wrapper);
    expect(chartLine(wrapper).props("options").scales.x.max).toBe(1800);
    await wrapper.setProps({ range: { start: 1800, end: 2700 } });
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(false);
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("resets when the ride duration or sample track changes", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 2700 } },
    });
    await zoomIn(wrapper);
    await wrapper.setProps({ totalDuration: 7200 });
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();

    await wrapper.setProps({ totalDuration: 3600 });
    await zoomIn(wrapper);
    await wrapper.setProps({ xs: [...baseProps.xs] });
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();
  });

  it("keeps the zoom in seconds when toggling time and distance", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 10, 20, 30, 40],
        ys: [0, 100, 200, 300, 400],
        distanceXs: [0, 100, 250, 450, 700],
        totalDuration: 40,
        range: { start: 5, end: 25 },
      },
    });
    await zoomIn(wrapper);

    let line = chartLine(wrapper);
    expect(line.props("options").scales.x.min).toBe(50);
    expect(line.props("options").scales.x.max).toBe(350);
    expect(line.props("data").datasets[1].data).toEqual([
      { x: 50, y: 50 },
      { x: 100, y: 100 },
      { x: 250, y: 200 },
      { x: 350, y: 250 },
    ]);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const domainButton = (label: string) =>
      wrapper.findAll('[aria-label="X-axis"] button').find((button) => button.text() === label)!;
    await domainButton("Time").trigger("click");
    line = chartLine(wrapper);
    expect(line.props("options").scales.x.min).toBe(5);
    expect(line.props("options").scales.x.max).toBe(25);
    expect(line.props("data").datasets[1].data[0]).toEqual({ x: 5, y: 50 });

    await domainButton("Distance").trigger("click");
    line = chartLine(wrapper);
    const options = line.props("options");
    expect(options.scales.x.min).toBe(50);
    expect(options.scales.x.max).toBe(350);
    options.onHover(null, [{ datasetIndex: 1, index: 0 }]);
    expect(wrapper.emitted("hover")?.at(-1)).toEqual([5]);
    expect(options.plugins.tooltip.callbacks.title([{ parsed: { x: 100 } }])).toBe("0.1 km");
  });

  it("uses interior values at duplicated stepped-overlay boundaries", async () => {
    const cases = [
      { overlayYs: [150, 150, 300, 300, 150, 150], expected: 300 },
      { overlayYs: [null, null, 90, 90, null, null], expected: 90 },
    ];
    for (const { overlayYs, expected } of cases) {
      const wrapper = mount(MetricChart, {
        props: {
          ...baseProps,
          xs: [0, 600, 1200, 1800],
          ys: [100, 100, 100, 100],
          totalDuration: 1800,
          range: { start: 600, end: 1200 },
          overlayXs: [0, 600, 600, 1200, 1200, 1800],
          overlayYs,
        },
      });
      await zoomIn(wrapper);

      expect(chartLine(wrapper).props("data").datasets[2].data).toEqual([
        { x: 600, y: expected },
        { x: 1200, y: expected },
      ]);
    }
  });

  it("keeps an empty measured series empty when zoomed", async () => {
    const wrapper = mount(MetricChart, {
      props: { ...baseProps, xs: [], ys: [], range: { start: 900, end: 1800 } },
    });
    await zoomIn(wrapper);

    expect(chartLine(wrapper).props("data").datasets[1].data).toEqual([]);
  });

  it("emits exact timestamps for stationary distance samples and selection fallback", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 10, 20, 30, 40],
        ys: [0, 100, 200, 300, 400],
        distanceXs: [0, 100, 100, 100, 200],
        totalDuration: 40,
        range: { start: 10, end: 30 },
      },
    });
    let options = chartLine(wrapper).props("options");
    for (const index of [1, 2, 3]) {
      options.onHover(null, [{ datasetIndex: 1, index }]);
    }
    options.onHover(null, [{ datasetIndex: 0, index: 1 }]);
    expect(wrapper.emitted("hover")).toEqual([[10], [20], [30], [20]]);

    const filter = options.plugins.tooltip.filter;
    expect(filter({ datasetIndex: 0 }, 0, [{ datasetIndex: 0 }])).toBe(true);
    expect(filter({ datasetIndex: 0 }, 0, [{ datasetIndex: 0 }, { datasetIndex: 1 }])).toBe(false);

    await zoomIn(wrapper);
    options = chartLine(wrapper).props("options");
    options.onHover(null, [{ datasetIndex: 1, index: 1 }]);
    options.onHover(null, [{ datasetIndex: 1, index: 2 }]);
    expect(wrapper.emitted("hover")?.slice(-2)).toEqual([[20], [30]]);
  });

  it("rejects near-edge and degenerate zooms and resets when selection is disabled", async () => {
    for (const range of [
      { start: 0.2, end: 3600 },
      { start: 0, end: 3599.8 },
      { start: 100, end: 100 },
    ]) {
      const wrapper = mount(MetricChart, { props: { ...baseProps, range } });
      expect(wrapper.find('button[aria-label="Zoom interval"]').exists()).toBe(false);
    }

    const wrapper = mount(MetricChart, {
      props: { ...baseProps, range: { start: 900, end: 2700 } },
    });
    await zoomIn(wrapper);
    await wrapper.setProps({ range: { start: 900.2, end: 2700 } });
    expect(wrapper.find('button[aria-label="Zoom interval"]').exists()).toBe(false);
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(true);
    expect(chartLine(wrapper).props("options").scales.x.min).toBe(900);

    await wrapper.setProps({ selectable: false });
    expect(wrapper.find('button[aria-label="Reset zoom"]').exists()).toBe(false);
    expect(chartLine(wrapper).props("options").scales.x.min).toBeUndefined();
    expect(chartLine(wrapper).props("data").datasets[1].data).toHaveLength(baseProps.xs.length);
  });
});

describe("MetricChart brushing", () => {
  async function startBrush(wrapper: ReturnType<typeof mount>, clientX: number) {
    await wrapper.get(".plot").trigger("pointerdown", {
      button: 0,
      clientX,
      clientY: 50,
      pointerId: 1,
    });
  }

  async function moveBrush(wrapper: ReturnType<typeof mount>, clientX: number) {
    window.dispatchEvent(new PointerEvent("pointermove", { clientX, clientY: 50, pointerId: 1 }));
    await wrapper.vm.$nextTick();
  }

  async function endBrush(wrapper: ReturnType<typeof mount>, clientX: number) {
    window.dispatchEvent(new PointerEvent("pointerup", { clientX, clientY: 50, pointerId: 1 }));
    await wrapper.vm.$nextTick();
  }

  it("previews a left-to-right brush and commits only on drop", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    const onHover = wrapper.findComponent({ name: "Line" }).props("options").onHover;
    const tooltipEnabled = () =>
      wrapper.findComponent({ name: "Line" }).props("options").plugins.tooltip.enabled;
    expect(tooltipEnabled()).toBe(true);
    await startBrush(wrapper, 50);
    await wrapper.get(".plot").trigger("mousedown", { button: 0, clientX: 50, clientY: 50 });
    await moveBrush(wrapper, 150);

    expect(wrapper.find(".brush-band").attributes("style")).toContain("left: 25%");
    expect(wrapper.find(".brush-band").attributes("style")).toContain("width: 50%");
    expect(wrapper.get(".brush-readout").text()).toBe("15m – 45m");
    expect(wrapper.get(".brush-readout").attributes("style")).toContain("left: 50%");
    const cursors = wrapper.findAll(".x-cursor");
    expect(cursors[0].attributes("style")).toContain("left: 25%");
    expect(cursors[1].attributes("style")).toContain("left: 75%");
    expect(cursors[0].classes()).toContain("active");
    expect(cursors[1].classes()).toContain("active");
    expect(wrapper.emitted("update:range")).toBeUndefined();
    expect(tooltipEnabled()).toBe(false);
    onHover(null, [{ datasetIndex: 1, index: 1 }]);
    expect(wrapper.emitted("hover")).toEqual([[null]]);

    await endBrush(wrapper, 150);
    window.dispatchEvent(new PointerEvent("lostpointercapture", { pointerId: 1 }));
    expect(wrapper.emitted("update:range")).toEqual([[{ start: 900, end: 2700 }]]);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.find(".brush-readout").exists()).toBe(false);
    expect(tooltipEnabled()).toBe(true);
    onHover(null, [{ datasetIndex: 1, index: 1 }]);
    expect(wrapper.emitted("hover")).toEqual([[null], [900]]);
  });

  it("normalizes a right-to-left mouse brush", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await wrapper.get(".plot").trigger("mousedown", { button: 0, clientX: 150, clientY: 50 });
    window.dispatchEvent(new MouseEvent("mousemove", { clientX: 50, clientY: 50 }));
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:range")).toBeUndefined();

    window.dispatchEvent(new MouseEvent("mouseup", { clientX: 50, clientY: 50 }));
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:range")).toEqual([[{ start: 900, end: 2700 }]]);
  });

  it("treats a movement below four pixels as a click no-op", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await startBrush(wrapper, 50);
    await moveBrush(wrapper, 53);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    await endBrush(wrapper, 53);

    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("enforces the minimum span in the pointer direction at the four-pixel threshold", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        xs: [0, 250, 500, 750, 1000],
        ys: [100, 150, 200, 175, 125],
        totalDuration: 1000,
      },
    });
    stubOverlayWidth(wrapper, 1000);
    await startBrush(wrapper, 500);
    await moveBrush(wrapper, 504);
    await endBrush(wrapper, 504);
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 500, end: 505 }]);

    await startBrush(wrapper, 504);
    await moveBrush(wrapper, 500);
    await endBrush(wrapper, 500);
    expect(wrapper.emitted("update:range")?.[1]).toEqual([{ start: 499, end: 504 }]);
  });

  it("ignores presses outside the chart area", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    for (const [clientX, clientY] of [
      [250, 50],
      [50, 150],
    ]) {
      await wrapper.get(".plot").trigger("pointerdown", {
        button: 0,
        clientX,
        clientY,
        pointerId: 1,
      });
      await moveBrush(wrapper, 150);
      await endBrush(wrapper, 150);
    }

    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("cancels an active brush with Escape", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await startBrush(wrapper, 50);
    await moveBrush(wrapper, 150);
    expect(wrapper.find(".brush-band").exists()).toBe(true);

    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await wrapper.vm.$nextTick();
    await endBrush(wrapper, 150);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("brushes zoomed viewport edges in distance and time without emitting null", async () => {
    const wrapper = mount(MetricChart, {
      props: {
        ...baseProps,
        distanceXs: [0, 1000, 2000, 3000, 4000],
        range: { start: 900, end: 2700 },
      },
    });
    stubOverlayWidth(wrapper);
    await wrapper.get('button[aria-label="Zoom interval"]').trigger("click");
    await startBrush(wrapper, 0);
    await moveBrush(wrapper, 200);
    await endBrush(wrapper, 200);
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 900, end: 2700 }]);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper
      .findAll('[aria-label="X-axis"] button')
      .find((button) => button.text() === "Time")!
      .trigger("click");
    await startBrush(wrapper, 0);
    await moveBrush(wrapper, 200);
    await endBrush(wrapper, 200);
    expect(wrapper.emitted("update:range")?.[1]).toEqual([{ start: 900, end: 2700 }]);
  });

  it("keeps cursor handle dragging independent from brushing", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await wrapper.findAll(".x-cursor")[0].trigger("pointerdown", {
      button: 0,
      clientX: 0,
      clientY: 70,
      pointerId: 1,
    });
    await moveBrush(wrapper, 50);

    expect(wrapper.emitted("update:range")).toEqual([[{ start: 900, end: 3600 }]]);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    await endBrush(wrapper, 50);
    expect(wrapper.emitted("update:range")).toHaveLength(1);
  });

  it("emits null for an unzoomed full-ride brush", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await startBrush(wrapper, 0);
    await moveBrush(wrapper, 200);
    await endBrush(wrapper, 200);

    expect(wrapper.emitted("update:range")).toEqual([[null]]);
  });

  it("cancels without committing when track bounds change mid-brush", async () => {
    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await startBrush(wrapper, 50);
    await moveBrush(wrapper, 150);
    expect(wrapper.find(".brush-band").exists()).toBe(true);

    await wrapper.setProps({ totalDuration: 7200 });
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.findComponent({ name: "Line" }).props("options").plugins.tooltip.enabled).toBe(
      true
    );
    await endBrush(wrapper, 150);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("disables brushing and cancels an active brush when selectable becomes false", async () => {
    const disabled = mount(MetricChart, { props: { ...baseProps, selectable: false } });
    await disabled.get(".plot").trigger("pointerdown", {
      button: 0,
      clientX: 50,
      clientY: 50,
      pointerId: 1,
    });
    await moveBrush(disabled, 150);
    await endBrush(disabled, 150);
    expect(disabled.emitted("update:range")).toBeUndefined();

    const wrapper = mount(MetricChart, { props: baseProps });
    stubOverlayWidth(wrapper);
    await startBrush(wrapper, 50);
    await moveBrush(wrapper, 150);
    expect(wrapper.find(".brush-band").exists()).toBe(true);
    await wrapper.setProps({ selectable: false });
    await endBrush(wrapper, 150);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });
});
