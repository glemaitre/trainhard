import { mount } from "@vue/test-utils";
import { Line } from "vue-chartjs";
import { describe, expect, it, vi } from "vitest";
import type { ThresholdEvent, ThresholdMetric } from "../lib/api";
import ThresholdHistoryChart from "./ThresholdHistoryChart.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options"],
      template: "<div />",
    }),
  };
});

function event(id: number, metric: ThresholdMetric, value: number, day: string): ThresholdEvent {
  return {
    id,
    athlete_id: "a1",
    metric,
    value,
    source: "manual",
    effective_on: day,
    created_at: `${day}T10:00:00Z`,
    updated_at: `${day}T10:00:00Z`,
  };
}

const lt1Events = [
  event(2, "lt1_watts", 210, "2026-06-15"),
  event(1, "lt1_watts", 200, "2026-01-15"),
  event(3, "lt1_watts", 220, "2027-01-15"),
];
const lt2Events = [event(4, "lt2_watts", 300, "2026-03-15")];
const window = { preset: "custom" as const, start: "2026-01-01", end: "2026-12-31" };

function mountChart(overrides: Record<string, unknown> = {}) {
  return mount(ThresholdHistoryChart, {
    props: {
      series: [
        { id: "lt1", label: "LT1", colorToken: "--data-sky", events: lt1Events },
        { id: "lt2", label: "LT2", colorToken: "--data-brand", events: lt2Events },
      ],
      window,
      unit: "W",
      storageKey: "test-threshold-history",
      resizeLabel: "Resize test history",
      ...overrides,
    },
  });
}

interface TestChartData {
  datasets: { label: string; stepped: string; data: { x: number; y: number }[] }[];
}

interface TestChartOptions {
  scales: { y: { title: { text: string } } };
  plugins: {
    tooltip: {
      callbacks: {
        label: (context: { parsed: { y: number }; dataset: { label: string } }) => string;
      };
    };
  };
}

function chartData(wrapper: ReturnType<typeof mountChart>): TestChartData {
  return wrapper.getComponent(Line).props("data") as unknown as TestChartData;
}

function chartOptions(wrapper: ReturnType<typeof mountChart>): TestChartOptions {
  return wrapper.getComponent(Line).props("options") as unknown as TestChartOptions;
}

describe("ThresholdHistoryChart", () => {
  it("plots sorted step-line series and filters them to the time window", async () => {
    const wrapper = mountChart();
    const data = chartData(wrapper);
    expect(data.datasets.map((dataset) => dataset.label)).toEqual(["LT1", "LT2"]);
    expect(data.datasets[0].stepped).toBe("after");
    expect(data.datasets[0].data).toEqual([
      { x: Date.parse("2026-01-15T00:00:00Z"), y: 200 },
      { x: Date.parse("2026-06-15T00:00:00Z"), y: 210 },
    ]);

    await wrapper.setProps({
      window: { preset: "custom", start: "2026-06-01", end: "2026-06-30" },
    });
    expect(chartData(wrapper).datasets[0].data).toEqual([
      { x: Date.parse("2026-06-15T00:00:00Z"), y: 210 },
    ]);
    expect(chartData(wrapper).datasets[1].data).toEqual([]);
  });

  it("scales W/kg values and formats power tooltips", () => {
    const wrapper = mountChart({ unit: "W/kg", perKg: true, weightKg: 50 });
    expect(chartData(wrapper).datasets[0].data[0].y).toBe(4);
    const options = chartOptions(wrapper);
    expect(options.scales.y.title.text).toBe("Power (W/kg)");
    const label = options.plugins.tooltip.callbacks.label;
    expect(label({ parsed: { y: 4 }, dataset: { label: "LT1" } })).toBe("LT1: 4.00 W/kg");
  });

  it("formats bpm axes and tooltips", () => {
    const wrapper = mountChart({
      series: [
        {
          id: "hr",
          label: "HRmax",
          colorToken: "--data-negative",
          events: [event(1, "hr_max", 190, "2026-01-15")],
        },
      ],
      unit: "bpm",
    });
    const options = chartOptions(wrapper);
    expect(options.scales.y.title.text).toBe("Heart rate (bpm)");
    expect(
      options.plugins.tooltip.callbacks.label({ parsed: { y: 190 }, dataset: { label: "HRmax" } })
    ).toBe("HRmax: 190 bpm");
  });

  it("emits time-window changes", async () => {
    const wrapper = mountChart();
    await wrapper.get('[aria-label="Time of interest"]').trigger("click");
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:window")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("renders loading, error, and empty states", async () => {
    const wrapper = mountChart({ loading: true });
    expect(wrapper.text()).toContain("Loading threshold history");

    await wrapper.setProps({ loading: false, error: "Could not load history" });
    expect(wrapper.get('[role="alert"]').text()).toBe("Could not load history");

    await wrapper.setProps({ error: null, series: [], emptyMessage: "No LT history yet." });
    expect(wrapper.text()).toContain("No LT history yet.");
    expect(wrapper.findComponent(Line).exists()).toBe(false);
  });
});
