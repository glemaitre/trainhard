import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { ChartOptions } from "chart.js";
import { Bar } from "vue-chartjs";
import type { AthletePmc, WorkoutSummary } from "../lib/api";
import FitnessWeeklySummary from "./FitnessWeeklySummary.vue";

vi.mock("vue-chartjs", () => ({
  Bar: {
    name: "Bar",
    props: ["data", "options", "plugins"],
    template: '<div class="bar-stub" />',
  },
}));

const workouts: WorkoutSummary[] = [
  {
    workout_id: 1,
    workout_day: "2026-03-03",
    title: "Tempo",
    sport: "Bike",
    completed: true,
    total_time_planned_h: 1,
    total_time_actual_h: 1.5,
    distance_planned_m: 30_000,
    distance_actual_m: 42_000,
    tss_planned: 50,
    tss_actual: 72,
    elevation_gain_m: 650,
    has_file: true,
    template_group: null,
  },
  {
    workout_id: 2,
    workout_day: "2026-03-05",
    title: "Recovery",
    sport: "Bike",
    completed: false,
    total_time_planned_h: 0.5,
    total_time_actual_h: null,
    distance_planned_m: 10_000,
    distance_actual_m: null,
    tss_planned: 20,
    tss_actual: null,
    elevation_gain_m: 100,
    has_file: false,
    template_group: null,
  },
];

const pmc: AthletePmc = {
  athlete_id: "athlete-1",
  start: "2026-03-01",
  end: "2026-03-31",
  period: null,
  tau_ctl: 42,
  tau_atl: 7,
  ride_count: 2,
  forecast_start: null,
  forecast_days: 0,
  points: [{ day: "2026-03-08", tss: 0, ctl: 50.2, atl: 54.3, tsb: -4.1 }],
};

function mountSummary() {
  const loadWorkouts = vi.fn().mockResolvedValue(workouts);
  const loadPmc = vi.fn().mockResolvedValue(pmc);
  const wrapper = mount(FitnessWeeklySummary, { props: { loadWorkouts, loadPmc } });
  return { wrapper, loadWorkouts, loadPmc };
}

async function selectWindow(
  wrapper: ReturnType<typeof mountSummary>["wrapper"],
  start: string,
  end: string
) {
  await wrapper.get("[data-dropdown-trigger]").trigger("click");
  const [startInput, endInput] = wrapper.findAll(".range input");
  await startInput.setValue(start);
  await endInput.setValue(end);
  await flushPromises();
}

async function selectMarchWindow(wrapper: ReturnType<typeof mountSummary>["wrapper"]) {
  await selectWindow(wrapper, "2026-03-01", "2026-03-31");
}

const CHART_SIZE = { width: 600, height: 300 };

type ExternalTooltip = (context: {
  chart: { width: number; height: number };
  tooltip: {
    opacity: number;
    caretX: number;
    caretY: number;
    dataPoints: { dataIndex: number }[];
  };
}) => void;

/** Drives the external tooltip on the one week that carries the fixtures. */
async function hoverWeek(
  wrapper: ReturnType<typeof mountSummary>["wrapper"],
  caret: { caretX: number; caretY: number }
) {
  const bar = wrapper.findComponent(Bar);
  const data = bar.props("data") as { datasets: { data: number[] }[] };
  const options = bar.props("options") as ChartOptions<"bar">;
  const external = options.plugins?.tooltip?.external as unknown as ExternalTooltip;
  external({
    chart: CHART_SIZE,
    tooltip: {
      opacity: 1,
      ...caret,
      dataPoints: [{ dataIndex: data.datasets[0].data.findIndex((value) => value > 0) }],
    },
  });
  await flushPromises();
}

describe("FitnessWeeklySummary", () => {
  it("loads lazily on mount and defaults to the chart", async () => {
    const { wrapper, loadWorkouts, loadPmc } = mountSummary();
    await flushPromises();

    expect(loadWorkouts).toHaveBeenCalledOnce();
    expect(loadPmc).toHaveBeenCalledOnce();
    expect(wrapper.get("h2").text()).toBe("Weekly summary");
    expect(wrapper.get('[aria-label="Weekly summary view"]').text()).toContain("Chart");
    expect(wrapper.find("#weekly-panel-chart").exists()).toBe(true);
    expect(wrapper.find("#weekly-panel-table").exists()).toBe(false);
    expect(wrapper.get('[aria-label="Time of interest"]').text()).toContain("Time of interest");
    expect(wrapper.find(".legend-frame").exists()).toBe(true);
  });

  it("switches to a table with actual and planned weekly totals", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();
    await selectMarchWindow(wrapper);
    await wrapper.get("#weekly-view-table").trigger("click");

    const table = wrapper.get("#weekly-panel-table");
    expect(table.text()).toContain("Workouts");
    expect(table.text()).toContain("2");
    expect(table.text()).toContain("2h00");
    expect(table.text()).toContain("52.0 km");
    expect(table.text()).toContain("750 m");
    expect(table.text()).toContain("92");
    expect(table.text()).toContain("50.2");
    expect(table.text()).toContain("54.3");
    expect(table.text()).toContain("-4.1");
    expect(table.find('[aria-label="Fitness definition"]').exists()).toBe(true);
    expect(table.find('[aria-label="Fatigue definition"]').exists()).toBe(true);
    expect(table.find('[aria-label="Form definition"]').exists()).toBe(true);
  });

  it("paginates the weekly table newest-first at ten weeks per page", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();
    // Twelve Monday-aligned weeks so page 1 is the ten most recent.
    await selectWindow(wrapper, "2026-01-05", "2026-03-29");
    await wrapper.get("#weekly-view-table").trigger("click");

    const firstPageRows = wrapper.findAll("tbody tr");
    expect(wrapper.get('[aria-label="Weekly summary pages"]').text()).toContain("Page 1 of 2");
    expect(firstPageRows).toHaveLength(10);
    expect(firstPageRows[0].get(".week").text()).toBe("Mar 23 – Mar 29, 2026");
    expect(firstPageRows[9].get(".week").text()).toBe("Jan 19 – Jan 25, 2026");

    await wrapper.get('[aria-label="Next page"]').trigger("click");
    const secondPageRows = wrapper.findAll("tbody tr");
    expect(wrapper.get('[aria-label="Weekly summary pages"]').text()).toContain("Page 2 of 2");
    expect(secondPageRows).toHaveLength(2);
    expect(secondPageRows[0].get(".week").text()).toBe("Jan 12 – Jan 18, 2026");
    expect(secondPageRows[1].get(".week").text()).toBe("Jan 5 – Jan 11, 2026");
  });

  it("titles the chart legend with the plotted metric only", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();
    await selectMarchWindow(wrapper);

    const legend = wrapper.get(".chart-frame [data-dropdown-trigger]");
    expect(legend.text()).toContain("Distance (km)");
    expect(legend.text()).not.toContain("Training");
    expect(legend.text()).not.toContain("from");
    expect(wrapper.find(".bar-stats").exists()).toBe(false);
  });

  it("picks the plotted metric from the chart legend", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();

    const legend = wrapper.get(".chart-frame [data-dropdown-trigger]");
    expect(legend.text()).toContain("Distance (km)");

    await legend.trigger("click");
    const options = wrapper.findAll(".metric-option");
    expect(options.map((option) => option.text())).toEqual(["Time", "Distance", "Elev gain"]);
    expect(options[0].find("i").classes()).toContain("fa-clock");
    expect(options[1].attributes("aria-pressed")).toBe("true");

    await options[0].trigger("click");
    expect(wrapper.get(".chart-frame [data-dropdown-trigger]").text()).toContain("Time (h)");
    // Picking a metric leaves the panel open.
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.findAll(".metric-option")[0].attributes("aria-pressed")).toBe("true");
  });

  it("reports the whole week in the chart tooltip with icons", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();
    await selectMarchWindow(wrapper);

    await hoverWeek(wrapper, { caretX: 40, caretY: 200 });

    const tooltip = wrapper.get(".chart-tooltip");
    expect(tooltip.text()).toContain("Workouts");
    expect(tooltip.text()).toContain("2");
    expect(tooltip.text()).toContain("Time");
    expect(tooltip.text()).toContain("2h00");
    expect(tooltip.text()).toContain("Distance");
    expect(tooltip.text()).toContain("52.0 km");
    expect(tooltip.text()).toContain("Elevation");
    expect(tooltip.text()).toContain("750 m");
    expect(tooltip.text()).toContain("TSS");
    expect(tooltip.text()).toContain("92");
    expect(tooltip.text()).toContain("Fitness");
    expect(tooltip.text()).toContain("50.2");
    expect(tooltip.text()).toContain("Fatigue");
    expect(tooltip.text()).toContain("54.3");
    expect(tooltip.text()).toContain("Form");
    expect(tooltip.text()).toContain("-4.1");
    expect(tooltip.find(".fa-person-biking").exists()).toBe(true);
    expect(tooltip.find(".fa-clock").exists()).toBe(true);
    expect(tooltip.find(".fa-route").exists()).toBe(true);
    expect(tooltip.find(".fa-mountain").exists()).toBe(true);
    expect(tooltip.find(".fa-bolt").exists()).toBe(true);
    expect(tooltip.find(".fa-heart-pulse").exists()).toBe(true);
    expect(tooltip.find(".fa-battery-half").exists()).toBe(true);
    expect(tooltip.find(".fa-gauge-high").exists()).toBe(true);
  });

  it("keeps the chart tooltip inside the plot, which clips overflow", async () => {
    const { wrapper } = mountSummary();
    await flushPromises();
    await selectMarchWindow(wrapper);
    await hoverWeek(wrapper, { caretX: 300, caretY: 200 });

    const box = wrapper.get(".chart-tooltip").element as HTMLElement;
    Object.defineProperty(box, "offsetWidth", { value: 200, configurable: true });
    Object.defineProperty(box, "offsetHeight", { value: 180, configurable: true });

    // Room above the bar: centred on the caret, sitting on top of it.
    await hoverWeek(wrapper, { caretX: 300, caretY: 250 });
    expect(box.style.left).toBe("200px");
    expect(box.style.top).toBe("62px");

    // Tall bar against the right edge: drops below the caret, held inside.
    await hoverWeek(wrapper, { caretX: 590, caretY: 20 });
    expect(box.style.left).toBe("400px");
    expect(box.style.top).toBe("28px");

    // Short bar against the left edge: held inside.
    await hoverWeek(wrapper, { caretX: 10, caretY: 250 });
    expect(box.style.left).toBe("0px");
  });

  it("uses one custom time window for chart and table data", async () => {
    const { wrapper, loadWorkouts, loadPmc } = mountSummary();
    await flushPromises();

    await selectMarchWindow(wrapper);

    expect(loadWorkouts).toHaveBeenLastCalledWith("2026-03-01", "2026-03-31");
    expect(loadPmc).toHaveBeenLastCalledWith("2026-03-01", "2026-03-31");

    await wrapper.get("#weekly-view-table").trigger("click");
    expect(wrapper.get("#weekly-panel-table").text()).toContain("52.0 km");
  });
});
