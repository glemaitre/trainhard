import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import CombinedChart from "./CombinedChart.vue";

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
    d: null,
    lat: null,
    lng: null,
    alt: 100,
    speed: null,
    power: 150,
    hr: 120,
    cadence: 80,
    temp: null,
  },
  {
    t: 100,
    d: null,
    lat: null,
    lng: null,
    alt: 120,
    speed: null,
    power: 250,
    hr: 140,
    cadence: 90,
    temp: null,
  },
];

describe("CombinedChart", () => {
  it("can default to power and elevation while retaining every metric option", async () => {
    const wrapper = mount(CombinedChart, {
      props: {
        points,
        availableMetrics: ["power", "hr", "cadence", "alt"],
        defaultSelectedMetrics: ["power", "alt"],
      },
    });

    expect(
      wrapper
        .findComponent({ name: "Line" })
        .props("data")
        .datasets.map((dataset: { label: string }) => dataset.label)
    ).toEqual(["Power (W)", "Elevation (m)"]);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const seriesOptions = wrapper
      .findAll(".option")
      .filter((option) => option.find(".swatch").exists());
    expect(seriesOptions.map((option) => option.text())).toEqual([
      "Power (W)",
      "Heart rate (bpm)",
      "Cadence (rpm)",
      "Elevation (m)",
    ]);
  });

  it("emits elapsed time on hover while the x-axis is distance", async () => {
    const withDistance = [
      { ...points[0], d: 0 },
      { ...points[1], d: 5000 },
    ];
    const wrapper = mount(CombinedChart, {
      props: {
        points: withDistance,
        availableMetrics: ["power", "alt"],
      },
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.findAll(".option")[1].trigger("click");

    expect(wrapper.findComponent({ name: "Line" }).props("data").datasets[0].data[1].x).toBe(5000);
    wrapper
      .findComponent({ name: "Line" })
      .props("options")
      .onHover({}, [{ index: 1 }]);
    expect(wrapper.emitted("hover")?.[0]).toEqual([100]);
  });

  it("plots each sample at its own distance without interpolating at sample times", () => {
    const withDistance = [
      { ...points[0], d: 0 },
      { ...points[1], d: 5000 },
    ];
    const wrapper = mount(CombinedChart, {
      props: {
        points: withDistance,
        availableMetrics: ["power"],
        defaultSelectedMetrics: ["power"],
      },
    });

    expect(wrapper.findComponent({ name: "Line" }).props("data").datasets[0].data).toEqual([
      { x: 0, y: 150 },
      { x: 5000, y: 250 },
    ]);
  });

  it("drags with pointer events and cancels cleanly", async () => {
    const wrapper = mount(CombinedChart, {
      props: {
        points,
        availableMetrics: ["power"],
        defaultSelectedMetrics: ["power"],
        selectable: true,
        totalDuration: 100,
        range: { start: 20, end: 80 },
      },
    });
    const overlay = wrapper.get(".x-cursors").element as HTMLDivElement;
    overlay.getBoundingClientRect = () =>
      ({ left: 0, right: 200, top: 0, bottom: 140, width: 200, toJSON: () => ({}) }) as DOMRect;

    await wrapper.findAll(".x-cursor")[0].trigger("pointerdown", { pointerId: 1 });
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 100, pointerId: 1 }));
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 50, end: 80 }]);
    expect(wrapper.find(".selection.brushing").exists()).toBe(false);

    window.dispatchEvent(new PointerEvent("pointercancel", { pointerId: 1 }));
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: 150, pointerId: 1 }));
    expect(wrapper.emitted("update:range")).toHaveLength(1);
  });

  it("renders a controlled interval and updates it from the keyboard", async () => {
    const wrapper = mount(CombinedChart, {
      props: {
        points,
        availableMetrics: ["power", "alt"],
        selectable: true,
        totalDuration: 100,
        range: { start: 20, end: 80 },
      },
    });

    const cursors = wrapper.findAll(".x-cursor");
    expect(cursors[0].attributes("style")).toContain("left: 20%");
    expect(cursors[1].attributes("style")).toContain("left: 80%");

    await cursors[0].trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:range")?.[0]).toEqual([{ start: 21, end: 80 }]);
  });
});

describe("CombinedChart brushing", () => {
  const selectableProps = {
    points,
    availableMetrics: ["power"],
    defaultSelectedMetrics: ["power"],
    selectable: true,
    totalDuration: 100,
    range: { start: 20, end: 80 },
  };

  function stubOverlay(wrapper: ReturnType<typeof mount>) {
    const overlay = wrapper.get(".x-cursors").element as HTMLDivElement;
    overlay.getBoundingClientRect = () =>
      ({
        left: 0,
        right: 200,
        top: 0,
        bottom: 140,
        width: 200,
        height: 140,
        toJSON: () => ({}),
      }) as DOMRect;
  }

  async function startBrush(wrapper: ReturnType<typeof mount>, clientX: number) {
    await wrapper.get(".chart-wrap").trigger("pointerdown", {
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

  it("previews and commits a left-to-right brush in time", async () => {
    const wrapper = mount(CombinedChart, { props: selectableProps });
    stubOverlay(wrapper);
    const tooltipEnabled = () =>
      wrapper.findComponent({ name: "Line" }).props("options").plugins.tooltip.enabled;
    expect(tooltipEnabled()).toBe(true);
    await startBrush(wrapper, 20);
    await moveBrush(wrapper, 120);

    expect(wrapper.get(".selection").classes()).toContain("brushing");
    expect(wrapper.get(".selection").attributes("style")).toContain("left: 10%");
    expect(wrapper.get(".selection").attributes("style")).toContain("width: 50%");
    expect(wrapper.find(".brush-readout").exists()).toBe(true);
    expect(wrapper.find(".brush-band").exists()).toBe(false);
    expect(wrapper.emitted("update:range")).toBeUndefined();
    expect(tooltipEnabled()).toBe(false);

    await endBrush(wrapper, 120);
    expect(wrapper.emitted("update:range")).toEqual([[{ start: 10, end: 60 }]]);
    expect(wrapper.get(".selection").classes()).not.toContain("brushing");
    expect(tooltipEnabled()).toBe(true);
  });

  it("normalizes a right-to-left brush in distance", async () => {
    const wrapper = mount(CombinedChart, {
      props: {
        ...selectableProps,
        points: [
          { ...points[0], d: 0 },
          { ...points[1], d: 5000 },
        ],
      },
    });
    stubOverlay(wrapper);
    await startBrush(wrapper, 160);
    await moveBrush(wrapper, 40);
    expect(wrapper.emitted("update:range")).toBeUndefined();

    await endBrush(wrapper, 40);
    expect(wrapper.emitted("update:range")).toEqual([[{ start: 20, end: 80 }]]);
  });

  it("emits nothing for a short click or Escape", async () => {
    const wrapper = mount(CombinedChart, { props: selectableProps });
    stubOverlay(wrapper);
    await startBrush(wrapper, 20);
    await moveBrush(wrapper, 23);
    await endBrush(wrapper, 23);
    expect(wrapper.emitted("update:range")).toBeUndefined();

    await startBrush(wrapper, 20);
    await moveBrush(wrapper, 120);
    expect(wrapper.get(".selection").classes()).toContain("brushing");
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await wrapper.vm.$nextTick();
    await endBrush(wrapper, 120);
    expect(wrapper.get(".selection").classes()).not.toContain("brushing");
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("cancels without committing when track bounds change mid-brush", async () => {
    const wrapper = mount(CombinedChart, { props: selectableProps });
    stubOverlay(wrapper);
    await startBrush(wrapper, 20);
    await moveBrush(wrapper, 120);
    expect(wrapper.get(".selection").classes()).toContain("brushing");

    await wrapper.setProps({ totalDuration: 200 });
    expect(wrapper.get(".selection").classes()).not.toContain("brushing");
    expect(wrapper.find(".brush-readout").exists()).toBe(false);
    await endBrush(wrapper, 120);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });

  it("disables brushing and cancels when selectable becomes false", async () => {
    const disabled = mount(CombinedChart, {
      props: { ...selectableProps, selectable: false },
    });
    await disabled.get(".chart-wrap").trigger("pointerdown", {
      button: 0,
      clientX: 20,
      clientY: 50,
      pointerId: 1,
    });
    await moveBrush(disabled, 120);
    await endBrush(disabled, 120);
    expect(disabled.emitted("update:range")).toBeUndefined();

    const wrapper = mount(CombinedChart, { props: selectableProps });
    stubOverlay(wrapper);
    await startBrush(wrapper, 20);
    await moveBrush(wrapper, 120);
    await wrapper.setProps({ selectable: false });
    await endBrush(wrapper, 120);
    expect(wrapper.emitted("update:range")).toBeUndefined();
  });
});
