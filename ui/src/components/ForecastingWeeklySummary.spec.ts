import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ForecastingWeeklySummary from "./ForecastingWeeklySummary.vue";
import type { AthletePmc, PlannedWorkout } from "../lib/api";

const STORAGE_KEY = "trainhard.forecast-range";

const planned: PlannedWorkout = {
  id: 9,
  athlete_id: "a1",
  planned_day: "2026-08-26",
  template_id: null,
  completed_workout_id: null,
  estimated_tss: 80,
  estimated_duration_h: 1.5,
  estimated_distance_m: 40000,
  estimated_if: 0.8,
  ftp_used: null,
  map_used: null,
  notes: null,
  created_at: "2026-08-01T00:00:00Z",
  template_name: null,
  template_category: null,
  template_group: null,
  snapshot_name: "Sweet spot",
  snapshot_source_block_layout: null,
  snapshot_block_layout: null,
  snapshot_metadata: null,
};

const pmc: AthletePmc = {
  athlete_id: "a1",
  start: "2026-05-23",
  end: "2026-08-26",
  period: null,
  tau_ctl: 42,
  tau_atl: 7,
  ride_count: 12,
  forecast_start: "2026-08-24",
  forecast_days: 3,
  points: [{ day: "2026-08-30", tss: 80, ctl: 55.5, atl: 60.2, tsb: -4.7 }],
};

function mountSummary() {
  return mount(ForecastingWeeklySummary, {
    props: {
      loadWorkouts: vi.fn().mockResolvedValue([]),
      loadPlanned: vi.fn().mockResolvedValue([planned]),
      loadPmc: vi.fn().mockResolvedValue(pmc),
    },
    global: {
      stubs: {
        PmcChart: {
          name: "PmcChart",
          props: ["points", "forecastStart", "series"],
          template:
            '<pmc-chart-stub><slot name="selectors" /><slot name="placeholder" /></pmc-chart-stub>',
        },
      },
    },
  });
}

describe("ForecastingWeeklySummary", () => {
  // The runner's global localStorage is a stub without the Storage methods.
  const store = new Map<string, string>();

  beforeEach(() => {
    store.clear();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
      removeItem: (key: string) => store.delete(key),
    });
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 7, 23));
  });

  it("shows the forecast chart first and switches to the weekly table", async () => {
    const wrapper = mountSummary();
    await flushPromises();

    expect(wrapper.find("pmc-chart-stub").exists()).toBe(true);
    expect(wrapper.get("#forecast-weekly-title").text()).toBe("Fatigue-Fitness");
    expect(wrapper.find("table").exists()).toBe(false);

    await wrapper.get("#forecast-view-table").trigger("click");

    expect(wrapper.find("pmc-chart-stub").exists()).toBe(false);
    const table = wrapper.get("table");
    expect(table.text()).toContain("Expected time");
    // The planned session lands on a future week, so the table reaches past today.
    expect(table.text()).toContain("1h30");
    expect(table.find('[aria-label="Fitness definition"]').exists()).toBe(true);
    expect(table.find('[aria-label="Fatigue definition"]').exists()).toBe(true);
    expect(table.find('[aria-label="Form definition"]').exists()).toBe(true);
  });

  it("defaults to three months back through the last planned session", async () => {
    const wrapper = mountSummary();
    await flushPromises();

    const loadPlanned = wrapper.props("loadPlanned") as ReturnType<typeof vi.fn>;
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    // Looks a year ahead for planned sessions, then keeps the last one as the
    // end — here the seven-day forecast tail reaches further.
    expect(loadPlanned).toHaveBeenCalledWith("2026-05-23", "2027-08-23");
    expect(loadPmc).toHaveBeenCalledWith("2026-05-23", "2026-08-30");
    expect(wrapper.text()).toContain("Aug 30, 2026");
  });

  it("loads a stored range instead of the default", async () => {
    store.set(STORAGE_KEY, JSON.stringify({ start: "2026-01-01", end: "2026-02-01" }));
    const wrapper = mountSummary();
    await flushPromises();

    const loadPlanned = wrapper.props("loadPlanned") as ReturnType<typeof vi.fn>;
    expect(loadPlanned).toHaveBeenCalledWith("2026-01-01", "2026-02-01");
  });

  it("keeps the time window and the curves in one legend", async () => {
    const wrapper = mountSummary();
    await flushPromises();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");

    expect(wrapper.get(".dropdown-panel").attributes("role")).toBe("group");
    expect(wrapper.findAll(".dropdown-panel h3").map((heading) => heading.text())).toEqual([
      "Date",
      "Curves",
    ]);

    const fatigue = wrapper.findAll(".option").find((item) => item.text().includes("Fatigue"))!;
    await fatigue.trigger("click");

    expect(wrapper.getComponent({ name: "PmcChart" }).props("series")).toEqual([
      "TSS",
      "Fitness (CTL)",
      "Form (TSB)",
    ]);
  });

  it("refetches the forecast when the calendar changes", async () => {
    const wrapper = mountSummary();
    await flushPromises();
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    const loadPlanned = wrapper.props("loadPlanned") as ReturnType<typeof vi.fn>;
    loadPmc.mockClear();
    loadPlanned.mockClear();

    await wrapper.vm.reload();
    await flushPromises();

    expect(loadPlanned).toHaveBeenCalledWith("2026-05-23", "2027-08-23");
    expect(loadPmc).toHaveBeenCalledWith("2026-05-23", "2026-08-30");
  });

  it("widens the default window for a session planned past the end", async () => {
    const wrapper = mountSummary();
    await flushPromises();
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    const loadPlanned = wrapper.props("loadPlanned") as ReturnType<typeof vi.fn>;
    loadPlanned.mockResolvedValue([planned, { ...planned, id: 10, planned_day: "2026-10-15" }]);

    await wrapper.vm.reload();
    await flushPromises();

    expect(loadPmc).toHaveBeenLastCalledWith("2026-05-23", "2026-10-15");
  });

  it("keeps a stored range even when a session is planned past its end", async () => {
    store.set(STORAGE_KEY, JSON.stringify({ start: "2026-01-01", end: "2026-02-01" }));
    const wrapper = mountSummary();
    await flushPromises();
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    const loadPlanned = wrapper.props("loadPlanned") as ReturnType<typeof vi.fn>;
    loadPlanned.mockResolvedValue([{ ...planned, id: 10, planned_day: "2026-10-15" }]);

    await wrapper.vm.reload();
    await flushPromises();

    expect(loadPmc).toHaveBeenLastCalledWith("2026-01-01", "2026-02-01");
  });

  it("stores a range the athlete applies", async () => {
    const wrapper = mountSummary();
    await flushPromises();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get('input[aria-label="From"]').setValue("2026-06-01");
    await wrapper.get('input[aria-label="To"]').setValue("2026-09-30");
    await flushPromises();

    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(store.get(STORAGE_KEY)).toBe('{"start":"2026-06-01","end":"2026-09-30"}');
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    expect(loadPmc).toHaveBeenLastCalledWith("2026-06-01", "2026-09-30");
  });

  it("does nothing when unedited or restored forecast dates are left", async () => {
    const wrapper = mountSummary();
    await flushPromises();
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    loadPmc.mockClear();
    const from = wrapper.get('input[aria-label="From"]');
    const original = (from.element as HTMLInputElement).value;

    await from.trigger("blur");
    await from.trigger("keydown", { key: "Enter" });
    await flushPromises();
    expect(loadPmc).not.toHaveBeenCalled();
    expect(store.has(STORAGE_KEY)).toBe(false);

    await from.trigger("keydown", { key: "2" });
    await from.setValue("2026-06-01");
    await from.setValue(original);
    await from.trigger("blur");
    await flushPromises();
    expect(loadPmc).not.toHaveBeenCalled();
    expect(store.has(STORAGE_KEY)).toBe(false);
  });

  it("waits for Enter or blur before applying a typed forecast date", async () => {
    const wrapper = mountSummary();
    await flushPromises();
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    loadPmc.mockClear();
    const from = wrapper.get('input[aria-label="From"]');

    await from.trigger("keydown", { key: "2" });
    await from.setValue("2026-06-01");
    await flushPromises();
    expect(loadPmc).not.toHaveBeenCalled();

    await from.trigger("blur");
    await flushPromises();
    expect(loadPmc).toHaveBeenCalledWith("2026-06-01", "2026-08-30");
  });

  it("does not reset typed dates when an in-flight forecast answer returns", async () => {
    const wrapper = mountSummary();
    await flushPromises();
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const loadPmc = wrapper.props("loadPmc") as ReturnType<typeof vi.fn>;
    let resolvePmc!: (value: unknown) => void;
    const pending = new Promise((resolve) => {
      resolvePmc = resolve;
    });
    loadPmc.mockReturnValueOnce(pending);

    const from = wrapper.get('input[aria-label="From"]');
    await from.trigger("keydown", { key: "2" });
    await from.setValue("2026-06-01");
    await from.trigger("keydown", { key: "Enter" });
    await flushPromises();
    expect(loadPmc).toHaveBeenCalledWith("2026-06-01", "2026-08-30");

    await from.trigger("keydown", { key: "0" });
    await from.setValue("0202-06-01");
    resolvePmc(pmc);
    await flushPromises();

    expect((from.element as HTMLInputElement).value).toBe("0202-06-01");
    await from.trigger("blur");
    expect((from.element as HTMLInputElement).value).toBe("0202-06-01");
  });
});
