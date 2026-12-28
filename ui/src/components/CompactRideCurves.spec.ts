import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { rollingMean } from "../lib/track";
import ChartAxisToggle from "./ChartAxisToggle.vue";
import CompactRideCurves, { type CompactCurve } from "./CompactRideCurves.vue";
import LapAnalysisBar from "./LapAnalysisBar.vue";
import MetricChart from "./MetricChart.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

const xs = [0, 10, 20, 30, 40];
const curves: CompactCurve[] = [
  {
    key: "alt",
    title: "Elevation",
    unit: "m",
    icon: "fa-solid fa-mountain",
    colorToken: "--data-slate",
    fillColorToken: "--data-slate-fill-soft",
    ys: [100, 110, 120, 130, 140],
  },
  {
    key: "power",
    title: "Power",
    unit: "W",
    icon: "fa-solid fa-bolt",
    colorToken: "--data-brand",
    fillColorToken: "--data-brand-fill-soft",
    ys: [100, 200, 150, 250, 200],
  },
  {
    key: "hr",
    title: "Heart rate",
    unit: "bpm",
    icon: "fa-solid fa-heart-pulse",
    colorToken: "--data-negative",
    fillColorToken: "--data-negative-fill-soft",
    ys: [120, 130, 140, 150, 160],
  },
  {
    key: "cadence",
    title: "Cadence",
    unit: "rpm",
    icon: "fa-solid fa-gauge-high",
    colorToken: "--data-violet",
    fillColorToken: "--data-violet-fill-soft",
    ys: [80, 82, 84, 86, 88],
  },
];

const deviceLaps = [
  { start: 0, end: 20, group: 0, normalizedPower: 220 },
  { start: 20, end: 40, group: 1, normalizedPower: 260 },
];
const detectedLaps = [
  { start: 0, end: 10, group: 0, normalizedPower: 200 },
  { start: 10, end: 40, group: 1, normalizedPower: 240 },
];

function mountCurves(overrides: Record<string, unknown> = {}) {
  return mount(CompactRideCurves, {
    props: {
      workoutId: 7,
      curves,
      hiddenCurves: [],
      xs,
      distanceXs: [0, 1000, 2000, 3000, 4000],
      totalDuration: 40,
      deviceLaps,
      detectedLaps,
      fullNormalizedPower: 210,
      weightKg: 50,
      initiallyExpanded: true,
      ...overrides,
    },
  });
}

function chartKeys(wrapper: ReturnType<typeof mount>) {
  return wrapper.findAll(".curve").map((curve) => curve.attributes("data-curve"));
}

describe("CompactRideCurves", () => {
  it("shares axis, smoothing, power unit, and window selection across all curves", async () => {
    const wrapper = mountCurves();
    let charts = wrapper.findAllComponents(MetricChart);
    expect(chartKeys(wrapper)).toEqual(["alt", "power", "hr", "cadence"]);
    expect(charts.map((chart) => chart.props("xDomain"))).toEqual([
      "distance",
      "distance",
      "distance",
      "distance",
    ]);
    expect(charts.every((chart) => chart.props("showXAxis") === false)).toBe(true);
    const ticks = [
      { label: "0 km", position: 0 },
      { label: "10 km", position: 23.5 },
      { label: "20 km", position: 51.25 },
      { label: "30 km", position: 78.75 },
      { label: "40 km", position: 100 },
    ];
    charts[0].vm.$emit("x-axis-ticks", ticks);
    await wrapper.vm.$nextTick();
    const labels = wrapper.findAll(".shared-axis span");
    expect(labels.map((label) => label.text())).toEqual(ticks.map((tick) => tick.label));
    const transforms = [
      "translateX(0)",
      "translateX(-50%)",
      "translateX(-50%)",
      "translateX(-50%)",
      "translateX(-100%)",
    ];
    labels.forEach((label, index) => {
      expect(label.attributes("style")).toContain(`left: ${ticks[index].position}%;`);
      expect(label.attributes("style")).toContain(`transform: ${transforms[index]};`);
    });

    await wrapper
      .findComponent(ChartAxisToggle)
      .findAll("button")
      .find((button) => button.text() === "Time")!
      .trigger("click");
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("xDomain"))).toEqual(["time", "time", "time", "time"]);
    expect(wrapper.findAll(".shared-axis span")).toHaveLength(0);

    await wrapper.get('[aria-label="Ride curves smoothing"]').findAll("button")[1].trigger("click");
    charts = wrapper.findAllComponents(MetricChart);
    curves.forEach((curve, index) => {
      expect(charts[index].props("ys")).toEqual(rollingMean(xs, curve.ys, 5));
    });

    await wrapper.findComponent({ name: "PowerUnitToggle" }).findAll("button")[1].trigger("click");
    expect(wrapper.emitted("update:perKg")).toEqual([[true]]);
    await wrapper.setProps({ perKg: true });
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("perKg"))).toEqual([false, true, false, false]);

    const stableYs = charts.map((chart) => chart.props("ys"));
    charts[0].vm.$emit("update:range", { start: 10, end: 30 });
    await wrapper.vm.$nextTick();
    charts = wrapper.findAllComponents(MetricChart);
    charts.forEach((chart, index) => expect(chart.props("ys")).toBe(stableYs[index]));
    expect(charts.map((chart) => chart.props("range"))).toEqual([
      { start: 10, end: 30 },
      { start: 10, end: 30 },
      { start: 10, end: 30 },
      { start: 10, end: 30 },
    ]);
    expect(wrapper.emitted("update:range")?.at(-1)).toEqual([{ start: 10, end: 30 }]);
    expect(wrapper.emitted("commit:range")).toBeUndefined();
    charts[0].vm.$emit("commit:range", { start: 10, end: 30 });
    expect(wrapper.emitted("commit:range")?.at(-1)).toEqual([{ start: 10, end: 30 }]);
  });

  it("uses the widest measured axis and shares hover and plot insets", async () => {
    const wrapper = mountCurves();
    let charts = wrapper.findAllComponents(MetricChart);
    [40, 65, 50, 45].forEach((width, index) => charts[index].vm.$emit("axis-width", width));
    await wrapper.vm.$nextTick();
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("yAxisWidth"))).toEqual([65, 65, 65, 65]);

    charts[1].vm.$emit("axis-width", 80);
    await wrapper.vm.$nextTick();
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("yAxisWidth"))).toEqual([80, 80, 80, 80]);

    await wrapper.setProps({ hiddenCurves: ["power"] });
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("yAxisWidth"))).toEqual([50, 50, 50]);
    await wrapper.setProps({ hiddenCurves: [] });
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("yAxisWidth"))).toEqual([80, 80, 80, 80]);

    charts.forEach((chart, index) => {
      chart.vm.$emit("plot-area", { left: 40 + index, right: 10 + index });
    });
    await wrapper.vm.$nextTick();
    expect(wrapper.findComponent(LapAnalysisBar).props("axisInset")).toEqual({
      left: 43,
      right: 13,
    });
    expect(charts.every((chart) => chart.props("plotArea")?.left === 43)).toBe(true);
    expect(charts.every((chart) => chart.props("plotArea")?.right === 13)).toBe(true);
    expect(wrapper.get(".shared-axis").attributes("style")).toContain("margin-left: 43px");
    expect(wrapper.get(".shared-axis").attributes("style")).toContain("margin-right: 13px");

    charts[1].vm.$emit("hover", 20);
    await wrapper.vm.$nextTick();
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("hoverTime"))).toEqual([20, 20, 20, 20]);
    expect(wrapper.emitted("hover")?.at(-1)).toEqual([20]);
    expect(wrapper.find('[data-curve="power"] .curve-value').text()).toBe("150 W");
    expect(wrapper.find('[data-curve="hr"] .curve-value').text()).toBe("140 bpm");
  });

  it("removes hidden curves from charts and the summary and shows the all-hidden state", async () => {
    const wrapper = mountCurves({ hiddenCurves: ["power", "hr"] });
    expect(chartKeys(wrapper)).toEqual(["alt", "cadence"]);
    expect(
      wrapper.findAll("[data-summary-curve]").map((row) => row.attributes("data-summary-curve"))
    ).toEqual(["alt", "cadence"]);

    await wrapper.setProps({ hiddenCurves: ["alt", "power", "hr", "cadence"] });
    expect(wrapper.findAllComponents(MetricChart)).toHaveLength(0);
    expect(wrapper.findAll("[data-summary-curve]")).toHaveLength(0);
    expect(wrapper.text()).toContain("All curves are hidden. Turn one on in the left menu.");
    expect(wrapper.findComponent(LapAnalysisBar).exists()).toBe(true);
    expect(wrapper.findComponent(LapAnalysisBar).props("ys")).toEqual([]);
    expect(wrapper.findComponent(LapAnalysisBar).props("unit")).toBe("");
    expect(wrapper.find(".summary").exists()).toBe(false);
  });

  it("distinguishes a ride with no supported curves from all curves hidden", () => {
    const wrapper = mountCurves({ curves: [] });

    expect(wrapper.text()).toContain("No curve data for this activity.");
    expect(wrapper.text()).not.toContain("All curves are hidden");
    expect(wrapper.findComponent(LapAnalysisBar).exists()).toBe(false);
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("formats Power Std with one decimal in W and two in W/kg", async () => {
    const wrapper = mountCurves();
    const cells = () => wrapper.get('[data-summary-curve="power"]').findAll("td");

    expect(cells()[4].text()).toBe("51.0 W");
    await wrapper.setProps({ perKg: true });
    expect(cells()[4].text()).toBe("1.02 W/kg");
  });

  it("selects and clears a lap on every curve and in the combined summary", async () => {
    const wrapper = mountCurves();
    const analysis = wrapper.findComponent(LapAnalysisBar);
    expect(analysis.props("showStats")).toBe(false);
    expect(wrapper.findAll(".summary thead th").map((cell) => cell.text())).toEqual([
      "Curve",
      "Min",
      "Max",
      "Mean",
      "Median",
      "Std",
      "NP",
    ]);
    expect(wrapper.find(".summary caption").text()).toBe("Full ride · 0:40");
    expect(wrapper.get('[data-summary-curve="power"]').findAll("td").at(-1)?.text()).toBe("210 W");
    expect(wrapper.get('[data-summary-curve="hr"]').findAll("td").at(-1)?.text()).toBe("—");

    await analysis.findAll(".seg")[1].trigger("click");
    await wrapper.vm.$nextTick();
    let charts = wrapper.findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("range"))).toEqual([
      { start: 10, end: 40 },
      { start: 10, end: 40 },
      { start: 10, end: 40 },
      { start: 10, end: 40 },
    ]);
    expect(wrapper.find(".summary caption").text()).toBe("Lap 2 · 0:30");
    expect(wrapper.emitted("commit:range")?.at(-1)).toEqual([{ start: 10, end: 40 }]);
    expect(wrapper.get('[data-summary-curve="power"]').findAll("td").at(-1)?.text()).toBe("240 W");
    expect(wrapper.find(".range-badge").text()).toContain("Lap 2");

    await analysis.findAll(".seg")[1].trigger("click");
    await wrapper.vm.$nextTick();
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.every((chart) => chart.props("range") === null)).toBe(true);
    expect(wrapper.emitted("commit:range")?.at(-1)).toEqual([null]);

    await analysis.findAll(".seg")[0].trigger("click");
    await wrapper.get('[aria-label="Clear lap selection"]').trigger("click");
    charts = wrapper.findAllComponents(MetricChart);
    expect(charts.every((chart) => chart.props("range") === null)).toBe(true);
    expect(wrapper.emitted("commit:range")?.at(-1)).toEqual([null]);
    expect(wrapper.find(".summary caption").text()).toBe("Full ride · 0:40");
  });

  it("switches lap source and clears the previous selection", async () => {
    const wrapper = mountCurves();
    const analysis = wrapper.findComponent(LapAnalysisBar);
    await analysis.findAll(".seg")[0].trigger("click");
    await analysis
      .findAll('[role="tab"]')
      .find((tab) => tab.text() === "Manual")!
      .trigger("click");
    await wrapper.vm.$nextTick();

    expect(
      wrapper.findAllComponents(MetricChart).every((chart) => chart.props("range") === null)
    ).toBe(true);
    expect(analysis.findAll(".seg")).toHaveLength(2);
    await analysis.findAll(".seg")[1].trigger("click");
    await wrapper.vm.$nextTick();
    expect(wrapper.findComponent(MetricChart).props("range")).toEqual({ start: 20, end: 40 });
    expect(wrapper.get('[data-summary-curve="power"]').findAll("td").at(-1)?.text()).toBe("260 W");
  });

  it("uses full-ride captions when the selected lap disappears", async () => {
    const wrapper = mountCurves();
    await wrapper.findComponent(LapAnalysisBar).findAll(".seg")[0].trigger("click");
    await wrapper.setProps({ detectedLaps: [], deviceLaps: [] });

    expect(wrapper.find(".summary caption").text()).toBe("Full ride · 0:40");
    expect(wrapper.find(".range-badge").exists()).toBe(false);
  });

  it("resets lap, smoothing, axis, and range state for another workout", async () => {
    const wrapper = mountCurves();
    await wrapper.get('[aria-label="Ride curves smoothing"]').findAll("button")[1].trigger("click");
    await wrapper
      .findComponent(ChartAxisToggle)
      .findAll("button")
      .find((button) => button.text() === "Time")!
      .trigger("click");
    const analysis = wrapper.findComponent(LapAnalysisBar);
    await analysis
      .findAll('[role="tab"]')
      .find((tab) => tab.text() === "Manual")!
      .trigger("click");
    await analysis.findAll(".seg")[0].trigger("click");
    const updateCount = wrapper.emitted("update:range")?.length ?? 0;

    await wrapper.setProps({ workoutId: 8 });
    const charts = wrapper.findAllComponents(MetricChart);
    expect(charts.every((chart) => chart.props("xDomain") === "distance")).toBe(true);
    expect(charts.every((chart) => chart.props("range") === null)).toBe(true);
    curves.forEach((curve, index) => expect(charts[index].props("ys")).toEqual(curve.ys));
    expect(
      wrapper
        .get('[aria-label="Ride curves smoothing"]')
        .findAll("button")[0]
        .attributes("aria-pressed")
    ).toBe("true");
    expect(wrapper.emitted("hover")?.at(-1)).toEqual([null]);
    expect(wrapper.emitted("update:range")?.at(-1)).toEqual([null]);
    expect(wrapper.emitted("update:range")).toHaveLength(updateCount + 1);
    expect(wrapper.findComponent(LapAnalysisBar).props("source")).toBe("detected");
  });
});
