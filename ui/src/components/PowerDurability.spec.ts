import { mount } from "@vue/test-utils";
import { Line } from "vue-chartjs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AthleteDurability, DurabilityFtp, DurabilityLevel, DurabilityMap } from "../lib/api";
import PowerDurability from "./PowerDurability.vue";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options", "plugins"],
      template: "<div />",
    }),
  };
});

function ftp(overrides: Partial<DurabilityFtp> = {}): DurabilityFtp {
  return {
    fit_points: [],
    ftp_20min: null,
    ftp_60min: null,
    cp2: null,
    ftp_cp2: null,
    cp3: null,
    ftp_cp3: null,
    fit_min_s: 180,
    fit_max_s: 1200,
    cp_to_ftp_ratio: 0.95,
    ...overrides,
  };
}

function map(map_power: number | null): DurabilityMap | null {
  if (map_power == null) return null;
  return {
    slope: -18,
    intercept: 390,
    r_squared: 0.97,
    residual_sd: 5,
    fit_points: [],
    candidates: [],
    map_power,
    map_duration_s: 300,
    fit_min_s: 600,
    fit_max_s: 14400,
    candidate_min_s: 180,
    candidate_max_s: 420,
  };
}

function level(
  after: number,
  ride_count: number,
  powers: Record<number, number>,
  ftpFields: Partial<DurabilityFtp>,
  mapPower: number | null
): DurabilityLevel {
  return {
    after,
    ride_count,
    points: Object.entries(powers).map(([duration_s, max_power]) => ({
      duration_s: Number(duration_s),
      max_power,
      best_day: "2026-06-01",
    })),
    ftp: ftp(ftpFields),
    map: map(mapPower),
  };
}

const durationData: AthleteDurability = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  work_unit: "kj",
  per_kg: false,
  exclude_outliers: true,
  excluded_outliers: 0,
  ride_count: 10,
  max_work: 1000,
  levels: [
    level(
      0,
      10,
      { 60: 400, 300: 320, 1200: 280, 3600: 250 },
      {
        ftp_20min: 300,
        ftp_60min: 400,
        ftp_cp2: 280,
        ftp_cp3: 260,
      },
      480
    ),
    level(
      500,
      7,
      { 60: 360, 300: 280, 1200: 240 },
      {
        ftp_20min: 270,
        ftp_cp2: 250,
        ftp_cp3: 230,
      },
      430
    ),
    level(
      1000,
      3,
      { 60: 300, 300: 240 },
      {
        ftp_20min: 225,
        ftp_60min: 260,
      },
      null
    ),
  ],
};

const perKgData: AthleteDurability = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  work_unit: "kj_per_kg",
  per_kg: true,
  exclude_outliers: true,
  excluded_outliers: 0,
  ride_count: 4,
  max_work: 5,
  levels: [
    level(
      0,
      4,
      { 60: 5.5, 300: 4.4, 1200: 3.85, 3600: 3.3 },
      {
        ftp_20min: 4.2,
        ftp_60min: 3.9,
        ftp_cp2: 4.1,
        ftp_cp3: 4.0,
      },
      5.5
    ),
    level(5, 2, { 60: 5.0, 300: 4.0 }, { ftp_20min: 3.8 }, 5.0),
  ],
};

function mountDurability(overrides: Partial<InstanceType<typeof PowerDurability>["$props"]> = {}) {
  return mount(PowerDurability, {
    props: {
      data: durationData,
      window: { preset: "3m" },
      perKg: false,
      loading: false,
      error: null,
      ...overrides,
    },
  });
}

function chartDatasets(wrapper: ReturnType<typeof mountDurability>, chartIndex: number) {
  return wrapper.findAllComponents(Line)[chartIndex]!.props("data").datasets as {
    label: string;
    data: { x: number; y: number }[];
    borderColor: string;
    borderWidth: number;
  }[];
}

function menuItems(
  wrapper: ReturnType<typeof mountDurability>,
  trigger: { attributes: (name: string) => string | undefined }
) {
  const menuId = trigger.attributes("aria-controls");
  return wrapper.get(`#${menuId}`).findAll('[role="menuitem"]');
}

function chartOptions(wrapper: ReturnType<typeof mountDurability>, chartIndex: number) {
  return wrapper.findAllComponents(Line)[chartIndex]!.props("options") as {
    scales: { x: { title: { text: string } }; y: { title: { text: string } } };
  };
}

describe("PowerDurability", () => {
  const themeColors: Record<string, string> = {
    "--data-brand": "#ff6600",
    "--data-brand-selected": "#cc5200",
    "--data-slate-dark": "#64748b",
    "--data-sprint": "#dc2626",
    "--data-sky": "#0ea5e9",
    "--data-purple": "#a855f7",
    "--data-endurance": "#16a34a",
  };

  beforeEach(() => {
    for (const [token, value] of Object.entries(themeColors)) {
      document.documentElement.style.setProperty(token, value);
    }
  });

  afterEach(() => {
    for (const token of Object.keys(themeColors)) {
      document.documentElement.style.removeProperty(token);
    }
  });

  it("draws one fan curve per effort level with a brand-to-dark ramp", () => {
    const wrapper = mountDurability();
    const datasets = chartDatasets(wrapper, 0);

    expect(datasets.map((dataset) => dataset.label)).toEqual(["Fresh", "≥500 kJ", "≥1,000 kJ"]);
    expect(datasets[0]!.data).toEqual([
      { x: 60, y: 400 },
      { x: 300, y: 320 },
      { x: 1200, y: 280 },
      { x: 3600, y: 250 },
    ]);
    expect(datasets[0]!.borderColor).toBe("#ff6600");
    expect(datasets[2]!.borderColor).toBe("#cc5200");
    expect(chartOptions(wrapper, 0).scales.y.title.text).toBe("Power (W)");
  });

  it("opens the time window from the durability legend", async () => {
    const wrapper = mountDurability();
    const trigger = wrapper.get('button[aria-label="Durability"]');

    expect(trigger.text()).toContain("Durability");
    expect(trigger.text()).toContain("from");
    expect(trigger.text()).toContain("to");

    await trigger.trigger("click");
    await wrapper
      .findAll('[role="menuitemradio"]')
      .find((item) => item.text() === "Last 6 months")!
      .trigger("click");

    expect(wrapper.emitted("update:window")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("renders the level table with fresh percentages, red below 90%, and dashes", () => {
    const wrapper = mountDurability();
    const rows = wrapper.findAll("tbody tr");

    expect(rows).toHaveLength(3);
    expect(rows[0]!.findAll("td").map((cell) => cell.text())).toEqual([
      "100%",
      "100%",
      "100%",
      "100%",
      "300 W",
      "480 W",
      "10",
    ]);
    expect(rows[1]!.findAll("td").map((cell) => cell.text())).toEqual([
      "90%",
      "88%",
      "86%",
      "—",
      "270 W",
      "430 W",
      "7",
    ]);
    expect(rows[1]!.findAll("td")[1]!.classes()).toContain("low");
    expect(rows[1]!.findAll("td")[0]!.classes()).not.toContain("low");
    expect(rows[2]!.findAll("td").map((cell) => cell.text())).toEqual([
      "75%",
      "75%",
      "—",
      "—",
      "225 W",
      "—",
      "3",
    ]);
    expect(rows[2]!.findAll("td")[2]!.classes()).toContain("muted");
  });

  it("updates the FTP column from its method menu without a request", async () => {
    const wrapper = mountDurability();
    const ftpTrigger = wrapper.get('[aria-label="FTP method"]');
    await ftpTrigger.trigger("click");
    expect(menuItems(wrapper, ftpTrigger).map((item) => item.text())).toEqual([
      "20-min × 0.95",
      "60-min direct",
      "CP (2-param)",
      "CP (3-param Morton)",
    ]);
    await menuItems(wrapper, ftpTrigger)
      .find((item) => item.text() === "60-min direct")!
      .trigger("click");

    const ftpCells = wrapper.findAll("tbody tr").map((row) => row.findAll("td")[4]!.text());
    expect(ftpCells).toEqual(["400 W", "—", "260 W"]);
  });

  it("updates the MAP column from its method menu without a request", async () => {
    const wrapper = mountDurability();
    const mapTrigger = wrapper.get('[aria-label="MAP method"]');
    await mapTrigger.trigger("click");
    expect(menuItems(wrapper, mapTrigger).map((item) => item.text())).toEqual([
      "Pinot & Grappe",
      "FTP / 0.79",
    ]);
    await menuItems(wrapper, mapTrigger)
      .find((item) => item.text() === "FTP / 0.79")!
      .trigger("click");

    const mapCells = wrapper.findAll("tbody tr").map((row) => row.findAll("td")[5]!.text());
    expect(mapCells).toEqual(["380 W", "342 W", "285 W"]);
  });

  it("highlights the hovered row's fan curve", async () => {
    const wrapper = mountDurability();
    const rows = wrapper.findAll("tbody tr");
    expect(chartDatasets(wrapper, 0)[0]!.borderWidth).toBe(1.8);

    await rows[1]!.trigger("mouseenter");

    expect(rows[1]!.classes()).toContain("highlighted");
    const hovered = chartDatasets(wrapper, 0);
    expect(hovered[1]!.borderWidth).toBe(4);
    expect(hovered[0]!.borderWidth).toBeLessThan(4);

    await rows[1]!.trigger("mouseleave");
    expect(chartDatasets(wrapper, 0)[1]!.borderWidth).toBe(1.8);
  });

  it("plots every method against work done and toggles one line per chip", async () => {
    const wrapper = mountDurability();
    const datasets = chartDatasets(wrapper, 1);

    expect(datasets.map((dataset) => dataset.label)).toEqual([
      "20-min × 0.95",
      "60-min direct",
      "CP (2-param)",
      "CP (3-param Morton)",
      "MAP (Pinot & Grappe)",
    ]);
    expect(new Set(datasets.map((dataset) => dataset.borderColor)).size).toBe(5);
    expect(datasets.map((dataset) => dataset.borderColor)).toEqual([
      "#64748b",
      "#dc2626",
      "#0ea5e9",
      "#a855f7",
      "#16a34a",
    ]);
    expect(datasets[0]!.data).toEqual([
      { x: 0, y: 300 },
      { x: 500, y: 270 },
      { x: 1000, y: 225 },
    ]);
    expect(datasets[1]!.data).toEqual([{ x: 0, y: 400 }]);
    expect(datasets[2]!.data).toEqual([
      { x: 0, y: 280 },
      { x: 500, y: 250 },
    ]);
    expect(datasets[4]!.data).toEqual([
      { x: 0, y: 480 },
      { x: 500, y: 430 },
    ]);
    expect(chartOptions(wrapper, 1).scales.x.title.text).toBe("Work done (kJ)");
    expect(chartOptions(wrapper, 1).scales.y.title.text).toBe("Power (W)");

    const chips = wrapper.findAll(".chip");
    expect(chips.map((chip) => chip.attributes("aria-pressed"))).toEqual([
      "true",
      "true",
      "true",
      "true",
      "true",
    ]);

    await chips[1]!.trigger("click");

    expect(chartDatasets(wrapper, 1).map((dataset) => dataset.label)).toEqual([
      "20-min × 0.95",
      "CP (2-param)",
      "CP (3-param Morton)",
      "MAP (Pinot & Grappe)",
    ]);
    expect(wrapper.findAll(".chip")[1]!.attributes("aria-pressed")).toBe("false");

    await wrapper.findAll(".chip")[1]!.trigger("click");
    expect(chartDatasets(wrapper, 1)).toHaveLength(5);
  });

  it("follows the W/kg setting for values, effort labels, and axes", () => {
    const wrapper = mountDurability({ data: perKgData, perKg: true });

    const row = wrapper.findAll("tbody tr")[1]!;
    expect(row.find("th").text()).toContain("≥5 kJ/kg");
    expect(row.findAll("td").map((cell) => cell.text())).toEqual([
      "91%",
      "91%",
      "—",
      "—",
      "3.80 W/kg",
      "5.00 W/kg",
      "2",
    ]);
    expect(chartOptions(wrapper, 0).scales.y.title.text).toBe("Power (W/kg)");
    expect(chartOptions(wrapper, 1).scales.x.title.text).toBe("Work done (kJ/kg)");
    expect(chartOptions(wrapper, 1).scales.y.title.text).toBe("Power (W/kg)");
  });

  it("shows loading, error, and empty states inside the fan frame", () => {
    expect(mountDurability({ data: null, loading: true }).text()).toContain("Loading durability…");
    expect(mountDurability({ data: null, error: "boom" }).text()).toContain("boom");
    const empty = mountDurability({
      data: { ...durationData, levels: [] },
    });
    expect(empty.text()).toContain("No rides with power data in this window.");
    expect(empty.findAll("tbody tr")).toHaveLength(0);
    expect(empty.findAllComponents(Line)).toHaveLength(0);
  });
});
