import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";

vi.mock("../lib/api", () => ({
  api: {
    workout: vi.fn(),
    patchWorkout: vi.fn(),
    workoutTemplates: vi.fn(),
    athlete: vi.fn(),
    athletePmc: vi.fn(),
    effectiveThresholds: vi.fn(),
    track: vi.fn(),
    ridePowerCurve: vi.fn(),
    workoutWPrimeBalance: vi.fn(),
    athletePowerCurve: vi.fn(),
    athleteHrCurve: vi.fn(),
  },
}));

vi.mock("../composables/usePowerUnit", async () => {
  const { ref } = await import("vue");
  const perKg = ref(false);
  return { usePowerUnit: () => ({ perKg }) };
});

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
  Bar: {
    name: "Bar",
    props: ["data", "options", "plugins"],
    template: '<div class="bar-chart-stub" />',
  },
}));

import {
  api,
  type AthleteDetail,
  type AthletePmc,
  type AthletePowerCurve,
  type BlockLayout,
  type Lap,
  type RidePowerCurve,
  type RideWPrimeBalance,
  type Track,
  type WorkoutDetail,
  type WorkoutTemplate,
} from "../lib/api";
import { clearCrumb, setCrumb, useBreadcrumb } from "../composables/useBreadcrumb";
import { usePowerUnit } from "../composables/usePowerUnit";
import { useWorkspaceStats } from "../composables/useWorkspaceStats";
import { formatIsoDay, timeWindowRangeLabels, todayIso } from "../lib/timeWindow";
import MetricChart from "../components/MetricChart.vue";
import ChartAxisToggle from "../components/ChartAxisToggle.vue";
import RouteMap from "../components/RouteMap.vue";
import ResizablePlot from "../components/ResizablePlot.vue";
import MetricHint from "../components/MetricHint.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import MetricDistribution from "../components/MetricDistribution.vue";
import PowerZoneDistributionTable from "../components/PowerZoneDistributionTable.vue";
import RideOverviewStats from "../components/RideOverviewStats.vue";
import LapTable from "../components/LapTable.vue";
import LapAnalysisBar from "../components/LapAnalysisBar.vue";
import EffortSlider from "../components/EffortSlider.vue";
import PowerUnitToggle from "../components/PowerUnitToggle.vue";
import PowerCurveCompare from "../components/PowerCurveCompare.vue";
import BlockLayoutEditor from "../components/BlockLayoutEditor.vue";
import WorkoutMeanMaxChart from "../components/WorkoutMeanMaxChart.vue";
import RideWPrimeCard from "../components/RideWPrimeCard.vue";
import WorkspaceLayout from "../components/WorkspaceLayout.vue";
import CompactRideCurves from "../components/CompactRideCurves.vue";
import WorkoutView from "./WorkoutView.vue";
import { COMPACT_RIDE_STORAGE_KEY } from "./useCompactRide";
import { rideWPrimeFixture } from "./components/physiologyFixtures";

const lap: Lap = {
  lap_index: 1,
  total_elapsed_time_s: 1800,
  total_distance_m: 15000,
  avg_heart_rate: 140,
  max_heart_rate: 168,
  avg_power: 200,
  max_power: 380,
  normalized_power: 210,
  avg_cadence: 85,
  avg_speed_mps: 8.3,
  total_ascent_m: 150,
};

/** What the API resolves for a ride tagged with the "Long ride" template. */
const enduranceLayout: BlockLayout = {
  nodes: [
    {
      type: "step",
      end: { kind: "time", duration_s: 3600 },
      power: { basis: "ftp", value: 0.9 },
      cadence: null,
    },
  ],
  duration_behavior: "fill",
  default_power: { basis: "map", value: 0.575 },
};

const enduranceTemplate: WorkoutTemplate = {
  id: "endurance-id",
  template_id: "endurance-id",
  name: "Long ride",
  group: "endurance",
  category: "Endurance",
  environment: "unspecified",
  description: "Aerobic",
  default_duration_s: 3600,
  default_distance_m: 30000,
  block_layout: enduranceLayout,
  archived_at: null,
  created_at: "2026-08-01T00:00:00Z",
  updated_at: "2026-08-01T00:00:00Z",
  segments: [],
  duration_h: 1,
  intensity_factor: 0.7,
  tss: 49,
};

function workoutDetail(workoutId: number): WorkoutDetail {
  return {
    workout_id: workoutId,
    athlete_id: "a1",
    athlete_name: "Ada Lovelace",
    workout_day: "2026-03-12",
    weight_kg: 50,
    title: `Sweet spot ${workoutId}`,
    description: "Three by twelve at threshold.",
    sport: "cycling",
    completed: true,
    coach_comments: null,
    athlete_comments: null,
    template_id: null,
    template_name: null,
    template_group: null,
    planned_workout_id: null,
    block_layout: null,
    block_layout_overridden: false,
    total_time_planned_h: null,
    distance_planned_m: null,
    tss_planned: null,
    if_planned: null,
    total_time_actual_h: 1,
    distance_actual_m: 30000,
    tss_actual: 80,
    if_actual: 0.8,
    avg_hr: 140,
    max_hr: 170,
    avg_power: 200,
    max_power: 400,
    normalized_power: 210,
    avg_cadence: 85,
    elevation_gain_m: 300,
    energy_kj: 720,
    ride: {
      sport: "cycling",
      sub_sport: null,
      start_time: "2026-03-12T07:30:00Z",
      total_elapsed_time_s: 3600,
      total_distance_m: 30000,
      avg_speed_mps: 8.3,
      max_speed_mps: 14,
      avg_heart_rate: 140,
      max_heart_rate: 170,
      avg_power: 200,
      max_power: 400,
      normalized_power: 210,
      avg_cadence: 85,
      total_ascent_m: 300,
      total_descent_m: 300,
      total_calories_kcal: 700,
      training_stress_score: 80,
      intensity_factor: 0.8,
      laps: [lap, { ...lap, lap_index: 2 }],
    },
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

const track: Track = {
  points: [
    {
      t: 0,
      d: 0,
      lat: null,
      lng: null,
      alt: 100,
      speed: null,
      power: 180,
      hr: 120,
      cadence: 80,
      temp: null,
    },
    {
      t: 1800,
      d: 15000,
      lat: null,
      lng: null,
      alt: 150,
      speed: null,
      power: 220,
      hr: 145,
      cadence: 88,
      temp: null,
    },
    {
      t: 3600,
      d: 30000,
      lat: null,
      lng: null,
      alt: 100,
      speed: null,
      power: 200,
      hr: 135,
      cadence: 84,
      temp: null,
    },
  ],
  laps: [
    { index: 0, start_t: 0, end_t: 1800, duration_s: 1800, distance_m: 15000 },
    { index: 1, start_t: 1800, end_t: 3600, duration_s: 1800, distance_m: 15000 },
  ],
  has_gps: false,
  bounds: null,
  available_metrics: ["alt", "power", "hr", "cadence"],
};

const ridePowerCurve: RidePowerCurve = {
  workout_id: 7,
  athlete_id: "a1",
  points: [{ duration_s: 60, max_power: 400, samples_count: 1 }],
};

const rideWPrimeBalance: RideWPrimeBalance = {
  ...rideWPrimeFixture,
  workout_id: 7,
  athlete_id: "a1",
};

function athleteWithZones(): AthleteDetail {
  return {
    athlete_id: "a1",
    tp_athlete_id: null,
    tp_connected_by: null,
    first_name: "Ada",
    last_name: "Lovelace",
    email: null,
    workout_count: 1,
    settings: {
      powerZones: [{ workoutTypeId: 0, zones: [{ label: "Endurance", minimum: 0, maximum: 250 }] }],
      heartRateZones: [{ workoutTypeId: 0, zones: [{ label: "Easy", minimum: 0, maximum: 150 }] }],
    },
    settings_synced_at: null,
    last_workout_synced_at: null,
    ftp_watts: 250,
    map_watts: null,
    ftp_source: null,
    map_source: null,
    hr_max_bpm: 180,
    hr_source: null,
    weight_kg: 72.4,
    weight_source: "manual",
    thresholds_updated_at: null,
    can_manage_integrations: true,
    integrations_requested_at: null,
    polar_configured: false,
    polar_user_id: null,
    polar_connected_at: null,
    polar_last_synced_at: null,
  };
}

function effective(value: number, day: string) {
  return { value, source: "manual", effective_on: day };
}

const athletePmc: AthletePmc = {
  athlete_id: "a1",
  start: null,
  end: null,
  period: "3m",
  tau_ctl: 42,
  tau_atl: 7,
  ride_count: 4,
  forecast_start: null,
  forecast_days: 0,
  points: [{ day: "2020-01-01", tss: 60, ctl: 48.4, atl: 55.1, tsb: -6.7 }],
};

const athletePowerCurve: AthletePowerCurve = {
  athlete_id: "a1",
  start: null,
  end: null,
  period: "3m",
  ride_count: 4,
  excluded_outliers: 0,
  exclude_outliers: true,
  points: [
    {
      duration_s: 60,
      max_power: 420,
      p50: null,
      p90: null,
      p95: null,
      p99: null,
      best_day: "2026-03-01",
      samples_count: 1,
      ride_count: 1,
    },
  ],
};

async function mountWorkout(
  options: {
    embedded?: boolean;
    embeddedInPlan?: boolean;
    omitOverview?: boolean;
    workoutId?: string;
    stubs?: Record<string, boolean>;
  } = {}
) {
  const workoutId = options.workoutId ?? "7";
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      {
        path: "/workouts/:workoutId",
        name: "workout",
        component: WorkoutView,
        props: true,
      },
    ],
  });
  await router.push(`/workouts/${workoutId}`);
  await router.isReady();
  const wrapper = mount(WorkoutView, {
    props: {
      workoutId,
      embedded: options.embedded,
      embeddedInPlan: options.embeddedInPlan,
      omitOverview: options.omitOverview,
    },
    global: { plugins: [router], stubs: options.stubs },
  });
  await flushPromises();
  return { wrapper, router };
}

async function mountExpansion(
  transitionProperty = "grid-template-rows",
  transitionDuration = "0.2s"
) {
  const mounted = await mountWorkout({
    stubs: { MetricChart: true, RouteMap: true, transition: false },
  });
  const computedStyle = vi.fn().mockReturnValue({
    transitionProperty,
    transitionDuration,
  } as CSSStyleDeclaration);
  vi.stubGlobal("getComputedStyle", computedStyle);
  return { ...mounted, computedStyle };
}

function fireOverviewTransition(inner: Element, type: "transitionend" | "transitioncancel") {
  const event = new Event(type, { bubbles: true });
  Object.defineProperty(event, "propertyName", { value: "grid-template-rows" });
  inner.dispatchEvent(event);
}

function cardTitles(wrapper: VueWrapper): string[] {
  return wrapper
    .findAll(".expandable-card")
    .map((candidate) => candidate.get(".title-text").text());
}

function card(wrapper: VueWrapper, title: string) {
  return wrapper
    .findAll(".expandable-card")
    .find((candidate) => candidate.get(".title-text").text() === title)!;
}

function metricChart(wrapper: VueWrapper, title: string) {
  if (title === "Elevation") {
    return wrapper.get("#block-overview-elevation").findComponent(MetricChart);
  }
  return card(wrapper, title).findComponent(MetricChart);
}

function clickPowerView(wrapper: VueWrapper, label: string) {
  const button = card(wrapper, "Power")
    .findAll(".segmented-btn")
    .find((candidate) => candidate.text() === label);
  return button!.trigger("click");
}

function panelItem(wrapper: VueWrapper, label: string) {
  return wrapper.findAll(".panel-item").find((candidate) => candidate.text() === label)!;
}

function storeCompact(overrides: Record<string, unknown> = {}) {
  localStorage.setItem(
    COMPACT_RIDE_STORAGE_KEY,
    JSON.stringify({
      view: "compact",
      hiddenCurves: [],
      overviewOpen: false,
      curvesOpen: false,
      ...overrides,
    })
  );
}

async function selectView(wrapper: VueWrapper, label: "Cards" | "Compact") {
  await wrapper
    .findAll(".ride-view-switch button")
    .find((button) => button.text() === label)!
    .trigger("click");
  await flushPromises();
}

function stubCompactOverlay(wrapper: VueWrapper, width = 200) {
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

let scrollIntoView: Mock;

beforeEach(() => {
  usePowerUnit().perKg.value = false;
  useWorkspaceStats().statsOpen.value = true;
  localStorage.clear();
  scrollIntoView = vi.fn();
  Element.prototype.scrollIntoView = scrollIntoView;
  vi.mocked(api.workout).mockImplementation((workoutId: number) =>
    Promise.resolve(workoutDetail(workoutId))
  );
  vi.mocked(api.patchWorkout).mockImplementation((_id, body) =>
    Promise.resolve({
      ...workoutDetail(7),
      description: body.description ?? null,
      template_id: body.template_id ?? null,
      template_name: body.template_id ? "Long ride" : null,
      template_group: body.template_id ? "endurance" : null,
      block_layout: body.block_layout ?? null,
      block_layout_overridden: body.block_layout != null,
    })
  );
  vi.mocked(api.workoutTemplates).mockResolvedValue([enduranceTemplate]);
  vi.mocked(api.athlete).mockRejectedValue(new Error("no athlete"));
  vi.mocked(api.athletePmc).mockResolvedValue(athletePmc);
  vi.mocked(api.effectiveThresholds).mockResolvedValue({
    ftp: null,
    map: null,
    hr_max: null,
    weight_kg: null,
  });
  vi.mocked(api.track).mockResolvedValue(track);
  vi.mocked(api.ridePowerCurve).mockResolvedValue(ridePowerCurve);
  vi.mocked(api.workoutWPrimeBalance).mockResolvedValue(rideWPrimeBalance);
  vi.mocked(api.athletePowerCurve).mockResolvedValue(athletePowerCurve);
  vi.mocked(api.athleteHrCurve).mockResolvedValue({
    athlete_id: "a1",
    start: null,
    end: null,
    period: "3m",
    ride_count: 4,
    excluded_outliers: 0,
    exclude_outliers: true,
    points: [
      {
        duration_s: 60,
        max_hr: 175,
        p50: null,
        p90: null,
        p95: null,
        p99: null,
        best_day: "2026-03-01",
        samples_count: 1,
        ride_count: 1,
      },
    ],
  });
});

afterEach(() => {
  useWorkspaceStats().statsOpen.value = true;
  localStorage.clear();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
  clearCrumb();
});

describe("WorkoutView", () => {
  it("stacks the top-level cards with a compact overview", async () => {
    const { wrapper } = await mountWorkout();

    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
    expect(wrapper.find("#card-elevation").exists()).toBe(false);
    expect(wrapper.find("#block-overview-map").exists()).toBe(false);
    expect(wrapper.find("#block-overview-elevation").exists()).toBe(false);
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 7");
    expect(card(wrapper, "Laps").find(".lap-embedded").exists()).toBe(true);
  });

  it("uses the ride-day weight for the overview and lap power", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    const { wrapper } = await mountWorkout();

    usePowerUnit().perKg.value = true;
    await flushPromises();

    const overview = wrapper.getComponent(RideOverviewStats);
    expect(overview.props("perKg")).toBe(true);
    expect(overview.props("weightKg")).toBe(50);
    expect(overview.text()).toContain("4.00 W/kg");
    expect(overview.text()).toContain("4.20 W/kg");
    expect(overview.text()).toContain("8.00 W/kg");

    const laps = wrapper.getComponent(LapTable);
    expect(laps.props("weightKg")).toBe(50);
    expect(laps.text()).toContain("4.00 W/kg");
    expect(laps.text()).toContain("7.60 W/kg");

    const power = card(wrapper, "Power");
    const toggle = power.getComponent(PowerUnitToggle);
    expect(toggle.props("perKg")).toBe(true);
    expect(toggle.props("weightKg")).toBe(50);
    await power.get(".more").trigger("click");
    const analysis = power.getComponent(LapAnalysisBar);
    expect(analysis.props("weightKg")).toBe(50);
    expect(analysis.text()).toContain("4.20 W/kg");

    await toggle.findAll("button")[0].trigger("click");
    await flushPromises();
    expect(usePowerUnit().perKg.value).toBe(false);
    expect(overview.props("perKg")).toBe(false);
    expect(overview.text()).toContain("200 W");
  });

  it("uses ride-day weight for block-layout displays without saving the layout", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      block_layout: enduranceLayout,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    const { wrapper } = await mountWorkout();
    vi.mocked(api.patchWorkout).mockClear();

    usePowerUnit().perKg.value = true;
    await flushPromises();
    const overview = card(wrapper, "Overview");
    await overview.get(".more").trigger("click");
    const editor = overview.getComponent(BlockLayoutEditor);

    expect(editor.props("perKg")).toBe(true);
    expect(editor.props("weightKg")).toBe(50);
    expect(editor.text()).toContain("90% FTP · 3.60 W/kg");
    expect(api.patchWorkout).not.toHaveBeenCalled();
  });

  it("keeps a ride without weight in watts and marks W/kg unavailable", async () => {
    vi.mocked(api.workout).mockResolvedValue({ ...workoutDetail(7), weight_kg: null });
    usePowerUnit().perKg.value = true;
    const { wrapper } = await mountWorkout();

    const toggle = card(wrapper, "Power").getComponent(PowerUnitToggle);
    expect(toggle.props("perKg")).toBe(false);
    expect(toggle.props("weightKg")).toBeNull();
    expect(toggle.findAll("button")[1].attributes("aria-disabled")).toBe("true");
    expect(toggle.findAll("button")[1].attributes("disabled")).toBeUndefined();
    expect(toggle.text()).not.toContain("Set your weight in the profile to use W/kg");
    await toggle.get(".floating-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "Set your weight in the profile to use W/kg"
    );
    await toggle.get(".floating-tooltip").trigger("mouseleave");
    expect(wrapper.getComponent(RideOverviewStats).props("perKg")).toBe(false);
    expect(wrapper.getComponent(RideOverviewStats).text()).toContain("200 W");
  });

  it("switches all power chart tabs and refetches comparison curves", async () => {
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: { value: 320, source: "manual", effective_on: "2026-02-01" },
      hr_max: null,
      weight_kg: { value: 72.4, source: "manual", effective_on: "2026-02-01" },
    });
    vi.mocked(api.athletePowerCurve).mockImplementation((_athleteId, opts) =>
      Promise.resolve({
        ...athletePowerCurve,
        points: athletePowerCurve.points.map((point) => ({
          ...point,
          max_power: opts?.perKg ? point.max_power / 50 : point.max_power,
        })),
      })
    );
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    await clickPowerView(wrapper, "Mean max");
    await flushPromises();
    vi.mocked(api.athletePowerCurve).mockClear();

    usePowerUnit().perKg.value = true;
    await vi.waitFor(() =>
      expect(api.athletePowerCurve).toHaveBeenCalledWith("a1", {
        period: "3m",
        perKg: true,
        afterKjPerKg: 0,
      })
    );
    await flushPromises();
    await clickPowerView(wrapper, "Ride curve");
    await wrapper.vm.$nextTick();
    expect(power.findComponent(MetricChart).props("perKg")).toBe(true);
    expect(power.findComponent(MetricChart).props("weightKg")).toBe(50);

    power.findComponent(MetricChart).vm.$emit("update:range", { start: 0, end: 1800 });
    await wrapper.vm.$nextTick();
    await power
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    const table = power.getComponent(PowerZoneDistributionTable);
    expect(table.props("thresholdValue")).toBe("6.40 W/kg");
    expect(table.props("totalSeconds")).toBe(1800);
    expect(table.props("rows").every((row) => row.rangeLabel.includes("W/kg"))).toBe(true);

    await power
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    let meanMax = power.getComponent(WorkoutMeanMaxChart);
    let comparison = meanMax.getComponent(PowerCurveCompare);
    expect(comparison.props("unit")).toBe("W/kg");
    expect(comparison.props("ride")!.points[0]!.max_power).toBe(4.4);
    expect(comparison.props("windows")![0]!.points[0]!.max_power).toBe(8.4);

    await power.getComponent(PowerUnitToggle).findAll("button")[0].trigger("click");
    await vi.waitFor(() =>
      expect(api.athletePowerCurve).toHaveBeenLastCalledWith("a1", { period: "3m" })
    );
    await flushPromises();
    meanMax = power.getComponent(WorkoutMeanMaxChart);
    comparison = meanMax.getComponent(PowerCurveCompare);
    expect(comparison.props("unit")).toBe("W");
    expect(comparison.props("ride")!.points[0]!.max_power).toBe(220);
    expect(comparison.props("windows")![0]!.points[0]!.max_power).toBe(420);
  });

  it("defers mean-max comparison curves until the meanmax tab is selected", async () => {
    const { wrapper } = await mountWorkout();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, {});
    expect(api.athletePowerCurve).not.toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();

    await clickPowerView(wrapper, "Mean max");
    await flushPromises();
    expect(api.athletePowerCurve).toHaveBeenCalledTimes(1);
    expect(api.athletePowerCurve).toHaveBeenCalledWith("a1", { period: "3m" });
    expect(api.athleteHrCurve).not.toHaveBeenCalled();

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await flushPromises();
    expect(api.athleteHrCurve).toHaveBeenCalledTimes(1);

    await clickPowerView(wrapper, "Distribution");
    await clickPowerView(wrapper, "Mean max");
    await flushPromises();
    expect(api.athletePowerCurve).toHaveBeenCalledTimes(1);
  });

  it("loads and renders W′ balance only from the Power tab", async () => {
    const { wrapper } = await mountWorkout();

    expect(api.workoutWPrimeBalance).not.toHaveBeenCalled();
    expect(
      card(wrapper, "Power")
        .findAll('[role="tab"]')
        .map((button) => button.text())
    ).toEqual(["Ride curve", "Distribution", "Mean max", "W′ balance"]);
    expect(
      card(wrapper, "Heart rate")
        .findAll('[role="tab"]')
        .map((button) => button.text())
    ).toEqual(["Ride curve", "Distribution", "Mean max"]);
    expect(
      card(wrapper, "Cadence")
        .findAll('[role="tab"]')
        .map((button) => button.text())
    ).toEqual(["Ride curve", "Distribution"]);

    await clickPowerView(wrapper, "W′ balance");
    await flushPromises();

    expect(api.workoutWPrimeBalance).toHaveBeenCalledTimes(1);
    expect(api.workoutWPrimeBalance).toHaveBeenCalledWith(7);
    expect(wrapper.find("#power-panel-wprime").exists()).toBe(true);
    const rideCard = card(wrapper, "Power").getComponent(RideWPrimeCard);
    expect(rideCard.props("data")).toMatchObject({ workout_id: 7, calibration_level: 2 });
    expect(rideCard.props("perKg")).toBe(false);
    expect(rideCard.props("weightKg")).toBe(50);
  });

  it("ignores stale W′ replies and resets when the workout changes", async () => {
    const stale = deferred<RideWPrimeBalance>();
    const current = deferred<RideWPrimeBalance>();
    vi.mocked(api.workoutWPrimeBalance)
      .mockImplementationOnce(() => stale.promise)
      .mockImplementationOnce(() => current.promise);
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "W′ balance");

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();
    expect(api.workout).toHaveBeenCalledWith(8);
    expect(wrapper.findComponent(RideWPrimeCard).exists()).toBe(false);

    await clickPowerView(wrapper, "W′ balance");
    current.resolve({ ...rideWPrimeBalance, workout_id: 8, calibration_level: 3 });
    await flushPromises();
    stale.resolve({ ...rideWPrimeBalance, workout_id: 7, calibration_level: 1 });
    await flushPromises();

    expect(api.workoutWPrimeBalance).toHaveBeenLastCalledWith(8);
    expect(card(wrapper, "Power").getComponent(RideWPrimeCard).props("data")).toMatchObject({
      workout_id: 8,
      calibration_level: 3,
    });
  });

  it("ignores stale comparison replies without refetching ride or HR curves", async () => {
    const stale = deferred<AthletePowerCurve>();
    const current = deferred<AthletePowerCurve>();
    vi.mocked(api.athletePowerCurve).mockImplementation((_athleteId, opts) =>
      opts?.perKg ? stale.promise : current.promise
    );
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    current.resolve(athletePowerCurve);
    await flushPromises();
    vi.mocked(api.ridePowerCurve).mockClear();
    vi.mocked(api.athleteHrCurve).mockClear();

    usePowerUnit().perKg.value = true;
    await wrapper.vm.$nextTick();
    usePowerUnit().perKg.value = false;
    await wrapper.vm.$nextTick();
    await flushPromises();

    stale.resolve({
      ...athletePowerCurve,
      points: athletePowerCurve.points.map((point) => ({ ...point, max_power: 999 })),
    });
    await flushPromises();

    const comparison = card(wrapper, "Power").getComponent(PowerCurveCompare);
    expect(comparison.props("windows")![0]!.points[0]!.max_power).toBe(420);
    expect(api.ridePowerCurve).not.toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
  });

  it("shows a lone device lap and disables the empty detected view", async () => {
    const detail = workoutDetail(7);
    detail.ride!.laps = [lap];
    vi.mocked(api.workout).mockResolvedValue(detail);
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: false,
      detected_laps: [],
    });
    const { wrapper } = await mountWorkout();
    const laps = card(wrapper, "Laps");
    const buttons = laps.findAll(".segmented-btn");

    expect(cardTitles(wrapper)).toContain("Laps");
    expect(panelItem(wrapper, "Laps").attributes("disabled")).toBeUndefined();
    expect(buttons.map((button) => button.text())).toEqual(["Automatic", "Manual"]);
    expect(buttons[0].attributes("disabled")).toBeDefined();
    expect(buttons[1].attributes("disabled")).toBeUndefined();
    expect(laps.findAll("tbody tr")).toHaveLength(1);
  });

  it("switches the laps card between device and detected tables", async () => {
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      detected_laps: [{ ...lap, lap_index: 0 }],
    });
    const { wrapper } = await mountWorkout();
    const laps = card(wrapper, "Laps");

    expect(laps.findAll(".segmented-btn").map((button) => button.text())).toEqual([
      "Automatic",
      "Manual",
    ]);
    expect(laps.findAll(".segmented-btn")[0].attributes("disabled")).toBeUndefined();
    expect(laps.findAll(".segmented-btn")[1].attributes("disabled")).toBeUndefined();
    expect(laps.findAll("tbody tr")).toHaveLength(1);

    await laps.findAll(".segmented-btn")[1].trigger("click");

    expect(laps.findAll("tbody tr")).toHaveLength(2);
  });

  it("highlights the overview section by default", async () => {
    const { wrapper } = await mountWorkout();

    expect(panelItem(wrapper, "Overview").attributes("aria-current")).toBe("true");
  });

  it("tracks the deepest visible card with scrollspy and disconnects on unmount", async () => {
    class MockIntersectionObserver {
      static instances: MockIntersectionObserver[] = [];
      observed: Element[] = [];
      disconnect = vi.fn();
      constructor(public callback: IntersectionObserverCallback) {
        MockIntersectionObserver.instances.push(this);
      }
      observe(element: Element) {
        this.observed.push(element);
      }
      unobserve() {}
      takeRecords() {
        return [];
      }
    }
    vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
    try {
      const { wrapper } = await mountWorkout();
      const layout = wrapper.getComponent(WorkspaceLayout);
      const scrollElement = (layout.vm as unknown as { scrollElement: HTMLElement | null })
        .scrollElement!;
      await card(wrapper, "Overview").get(".more").trigger("click");
      await flushPromises();
      const observer = MockIntersectionObserver.instances.at(-1)!;
      const entry = (target: Element, isIntersecting: boolean) =>
        ({ target, isIntersecting }) as IntersectionObserverEntry;
      const elevation = scrollElement.querySelector('[data-block-key="overview-elevation"]')!;
      const power = scrollElement.querySelector('[data-block-key="power"]')!;
      expect(observer.observed).toContain(elevation);
      const heartRate = scrollElement.querySelector('[data-block-key="heart-rate"]')!;

      observer.callback([entry(elevation, true)], observer as unknown as IntersectionObserver);
      await wrapper.vm.$nextTick();
      expect(panelItem(wrapper, "Elevation").attributes("aria-current")).toBe("true");

      observer.callback([entry(power, true)], observer as unknown as IntersectionObserver);
      await wrapper.vm.$nextTick();
      expect(panelItem(wrapper, "Power").attributes("aria-current")).toBe("true");

      observer.callback([entry(heartRate, true)], observer as unknown as IntersectionObserver);
      await wrapper.vm.$nextTick();
      expect(panelItem(wrapper, "Heart rate").attributes("aria-current")).toBe("true");

      observer.callback([entry(heartRate, false)], observer as unknown as IntersectionObserver);
      await wrapper.vm.$nextTick();
      expect(panelItem(wrapper, "Power").attributes("aria-current")).toBe("true");

      Object.defineProperty(scrollElement, "scrollHeight", { value: 1000, configurable: true });
      Object.defineProperty(scrollElement, "clientHeight", { value: 500, configurable: true });
      scrollElement.scrollTop = 500;
      scrollElement.dispatchEvent(new Event("scroll"));
      await wrapper.vm.$nextTick();
      expect(panelItem(wrapper, "Laps").attributes("aria-current")).toBe("true");

      await card(wrapper, "Overview").get(".more").trigger("click");
      await flushPromises();
      const collapsedObserver = MockIntersectionObserver.instances.at(-1)!;
      expect(collapsedObserver.observed).not.toContain(elevation);

      wrapper.unmount();
      expect(collapsedObserver.disconnect).toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("smooths the power ride trace with 1s, 5s, and 30s rolling averages", async () => {
    const powers = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      points: powers.map((power, t) => ({
        ...track.points[0],
        t,
        d: t * 10,
        power,
      })),
    });
    const { wrapper } = await mountWorkout();
    const chart = card(wrapper, "Power").findComponent(MetricChart);
    await chart.get("[data-dropdown-trigger]").trigger("click");
    const smoothing = (label: string) =>
      chart
        .get('[aria-label="Power smoothing"]')
        .findAll("button")
        .find((button) => button.text() === label)!;

    expect(chart.props("ys")).toEqual(powers);
    await smoothing("5s").trigger("click");
    expect(chart.props("ys")).toEqual([10, 15, 20, 25, 30, 40, 50, 60, 70, 80]);
    await smoothing("30s").trigger("click");
    expect(chart.props("ys")).toEqual([10, 15, 20, 25, 30, 35, 40, 45, 50, 55]);
    await smoothing("1s").trigger("click");
    expect(chart.props("ys")).toEqual(powers);
  });

  it("smooths heart rate, cadence, and elevation from their plot legends", async () => {
    const heartRates = [100, 120, 140];
    const cadences = [80, 90, 100];
    const elevations = [100, 140, 180];
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      points: heartRates.map((hr, t) => ({
        ...track.points[0],
        t,
        d: t * 10,
        hr,
        cadence: cadences[t],
        alt: elevations[t],
      })),
    });
    const { wrapper } = await mountWorkout();
    await card(wrapper, "Overview").get(".more").trigger("click");

    for (const [title, values, expected] of [
      ["Heart rate", heartRates, [100, 110, 120]],
      ["Cadence", cadences, [80, 85, 90]],
      ["Elevation", elevations, [100, 120, 140]],
    ] as const) {
      const chart = metricChart(wrapper, title);
      expect(chart.props("ys")).toEqual(values);
      await chart.get("[data-dropdown-trigger]").trigger("click");
      await chart.get(`[aria-label="${title} smoothing"]`).findAll("button")[1].trigger("click");
      expect(chart.props("ys")).toEqual(expected);
    }
  });

  it("renders elevation as a filled informational curve with axis and smoothing controls", async () => {
    const { wrapper } = await mountWorkout();
    await card(wrapper, "Overview").get(".more").trigger("click");
    const elevation = wrapper.get("#block-overview-elevation");
    const chart = metricChart(wrapper, "Elevation");

    expect(elevation.getComponent(ResizablePlot).props("storageKey")).toBe(
      "workout-elevation-ride"
    );
    expect(chart.props()).toMatchObject({
      title: "Elevation",
      colorToken: "--data-slate",
      fillColorToken: "--data-slate-fill-soft",
      unit: "m",
      xs: [0, 1800, 3600],
      distanceXs: [0, 15000, 30000],
      ys: [100, 150, 100],
      totalDuration: 3600,
      range: null,
      selectable: false,
      fill: true,
      height: 240,
      smoothing: 1,
      xDomain: "distance",
    });
    expect(chart.find(".x-cursors").exists()).toBe(false);
    const line = chart.findComponent({ name: "Line" });
    expect(line.props("data").datasets[1].fill).toBe(true);
    expect(line.props("options").scales.y.title.text).toBe("m");
    expect(elevation.find(".more").exists()).toBe(false);
    expect(elevation.find('[role="tablist"]').exists()).toBe(false);

    await chart.get("[data-dropdown-trigger]").trigger("click");
    const axis = chart.get('[aria-label="X-axis"]');
    expect(axis.findAll("button").map((button) => button.text())).toEqual(["Time", "Distance"]);
    await axis.findAll("button")[0].trigger("click");
    expect(chart.props("xDomain")).toBe("time");
    await axis.findAll("button")[1].trigger("click");
    expect(chart.props("xDomain")).toBe("distance");
    expect(
      chart
        .get('[aria-label="Elevation smoothing"]')
        .findAll("button")
        .map((button) => button.text())
    ).toEqual(["1s", "5s", "30s"]);
  });

  it("syncs elevation hover to the route map and clears it", async () => {
    const points = track.points.map((point, index) => ({
      ...point,
      lat: 46 + index * 0.01,
      lng: 8 + index * 0.01,
    }));
    vi.mocked(api.track).mockResolvedValue({ ...track, points, has_gps: true });
    const { wrapper } = await mountWorkout({ stubs: { RouteMap: true } });
    await card(wrapper, "Overview").get(".more").trigger("click");
    const map = wrapper.getComponent(RouteMap);
    const chart = metricChart(wrapper, "Elevation");

    expect(map.props("cursorPoint")).toBeNull();

    chart.vm.$emit("hover", 1800);
    await wrapper.vm.$nextTick();
    expect(map.props("cursorPoint")).toEqual(points[1]);

    chart.vm.$emit("hover", null);
    await wrapper.vm.$nextTick();
    expect(map.props("cursorPoint")).toBeNull();
  });

  it("wraps the cards in the workspace shell and links to them from the panel", async () => {
    const { wrapper } = await mountWorkout();

    expect(wrapper.find(".workspace").exists()).toBe(true);
    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Overview",
      "Block layout",
      "Map",
      "Elevation",
      "Power",
      "Laps analysis",
      "Heart rate",
      "Laps analysis",
      "Cadence",
      "Laps analysis",
      "Laps",
    ]);
    expect(panelItem(wrapper, "Block layout").classes()).toContain("nested");
    expect(panelItem(wrapper, "Map").classes()).toContain("nested");
    expect(panelItem(wrapper, "Elevation").classes()).toContain("nested");
    expect(panelItem(wrapper, "Elevation").attributes("disabled")).toBeUndefined();
    expect(panelItem(wrapper, "Elevation").find(".panel-icon").exists()).toBe(false);
    expect(wrapper.find("#block-overview-elevation").exists()).toBe(false);

    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();

    expect(wrapper.find("#block-overview-elevation").exists()).toBe(true);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect((scrollIntoView.mock.contexts[0] as Element).id).toBe("block-overview-elevation");
    expect(panelItem(wrapper, "Elevation").attributes("aria-current")).toBe("true");

    await panelItem(wrapper, "Power").trigger("click");

    expect(scrollIntoView).toHaveBeenCalledTimes(2);
    expect(panelItem(wrapper, "Power").attributes("aria-current")).toBe("true");
    expect(wrapper.find(".tab").exists()).toBe(false);
    expect(wrapper.get(".bar-back").text()).toBe("Back");
    expect(wrapper.find(".bar-back .fa-arrow-left").exists()).toBe(true);
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 7");
    expect(wrapper.find(".bar-title .fa-person-biking").exists()).toBe(true);
    expect(wrapper.get(".bar-heading .bar-detail").text()).toContain("2026");
    expect(wrapper.get(".workspace-bar").classes()).toContain("aligned");
  });

  it("sends the back button to the athlete calendar", async () => {
    const { wrapper, router } = await mountWorkout();

    await wrapper.get(".bar-back").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.path).toBe("/athletes/a1");
    expect(router.currentRoute.value.query.section).toBe("calendar");
  });

  it("waits for the overview expansion before scrolling to elevation", async () => {
    const { wrapper, computedStyle } = await mountExpansion();

    expect(wrapper.get("#card-overview > .more").attributes("aria-expanded")).toBe("false");
    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();

    const inner = wrapper.get("#card-overview > .inner").element;
    expect(computedStyle).toHaveBeenCalledWith(inner);
    expect(scrollIntoView).not.toHaveBeenCalled();

    fireOverviewTransition(inner, "transitionend");
    await flushPromises();

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect((scrollIntoView.mock.contexts[0] as Element).id).toBe("block-overview-elevation");
  });

  it("cancels a pending elevation scroll when another card is selected", async () => {
    const { wrapper } = await mountExpansion();
    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();
    const inner = wrapper.get("#card-overview > .inner").element;

    await panelItem(wrapper, "Power").trigger("click");
    await flushPromises();

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect((scrollIntoView.mock.contexts[0] as Element).id).toBe("card-power");

    fireOverviewTransition(inner, "transitionend");
    await flushPromises();

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(
      scrollIntoView.mock.contexts.some(
        (context) => (context as Element).id === "block-overview-elevation"
      )
    ).toBe(false);
  });

  it("does not scroll when the overview expansion is cancelled", async () => {
    const { wrapper } = await mountExpansion();
    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();
    const inner = wrapper.get("#card-overview > .inner").element;

    fireOverviewTransition(inner, "transitioncancel");
    await flushPromises();
    fireOverviewTransition(inner, "transitionend");
    await flushPromises();

    expect(scrollIntoView).not.toHaveBeenCalled();
  });

  it("waits for an active enter when switching between nested sections", async () => {
    const { wrapper } = await mountExpansion();
    await panelItem(wrapper, "Map").trigger("click");
    await flushPromises();
    const inner = wrapper.get("#card-overview > .inner").element;
    inner.classList.add("expand-enter-active");

    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();

    expect(scrollIntoView).not.toHaveBeenCalled();

    fireOverviewTransition(inner, "transitionend");
    await flushPromises();

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect((scrollIntoView.mock.contexts[0] as Element).id).toBe("block-overview-elevation");
  });

  it("scrolls immediately when the paired grid duration is zero", async () => {
    const { wrapper } = await mountExpansion("grid-template-rows, opacity", "0s, 0.2s");

    await panelItem(wrapper, "Elevation").trigger("click");
    await flushPromises();

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect((scrollIntoView.mock.contexts[0] as Element).id).toBe("block-overview-elevation");
  });

  it("opens the overview pane when a section is picked in the panel", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find("#block-overview-map").exists()).toBe(false);

    await panelItem(wrapper, "Map").trigger("click");
    await flushPromises();

    expect(overview.find("#block-overview-map").exists()).toBe(true);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(panelItem(wrapper, "Map").attributes("aria-current")).toBe("true");
  });

  it("disables the panel links whose card is missing", async () => {
    vi.mocked(api.workout).mockResolvedValue({ ...workoutDetail(7), ride: null });
    const { wrapper } = await mountWorkout();

    const disabled = wrapper
      .findAll(".panel-item")
      .filter((item) => item.attributes("disabled") !== undefined)
      .map((item) => item.text());
    expect(disabled).toEqual([
      "Block layout",
      "Elevation",
      "Power",
      "Laps analysis",
      "Heart rate",
      "Laps analysis",
      "Cadence",
      "Laps analysis",
      "Laps",
    ]);
  });

  it("opens a metric's Laps analysis pane from the panel", async () => {
    const { wrapper } = await mountWorkout();
    const heartRate = card(wrapper, "Heart rate");

    expect(heartRate.find("#block-heart-rate-analysis").exists()).toBe(false);

    const analysis = wrapper
      .findAll(".panel-item")
      .filter((item) => item.text() === "Laps analysis");
    expect(analysis.map((item) => item.classes().includes("nested"))).toEqual([true, true, true]);
    await analysis[1].trigger("click");
    await flushPromises();

    expect(heartRate.find("#block-heart-rate-analysis .lap-analysis").exists()).toBe(true);
    expect(card(wrapper, "Power").find("#block-power-analysis").exists()).toBe(false);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });

  it("drops the workspace shell and the title block when embedded", async () => {
    const { wrapper } = await mountWorkout({ embedded: true });

    expect(wrapper.find(".workspace").exists()).toBe(false);
    expect(wrapper.find(".panel-item").exists()).toBe(false);
    expect(wrapper.find(".bar-heading").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Sweet spot 7");
    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
  });

  it("shows the athlete key stats open in the workspace panel", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    const { wrapper } = await mountWorkout();

    const stats = wrapper.get(".pane.stats");
    expect(stats.get(".pane-title").text()).toBe("Key stats");
    expect((stats.get(".stats-content").element as HTMLElement).style.display).not.toBe("none");
    expect(stats.findAll(".row dt").map((row) => row.text())).toEqual([
      "MAP",
      "FTP",
      "HRmax",
      "Weight",
      "Fitness",
      "Fatigue",
      "Form",
    ]);
    expect(stats.findAll(".row dd .value").map((row) => row.text())).toEqual([
      "—",
      "250 W",
      "180 bpm",
      "72.4 kg",
      "48.4",
      "55.1",
      "-6.7",
    ]);
  });

  it("uses current weight for workspace stats instead of ride-day weight", async () => {
    vi.mocked(api.athlete).mockResolvedValue({ ...athleteWithZones(), map_watts: 320 });
    usePowerUnit().perKg.value = true;
    const { wrapper } = await mountWorkout();

    const stats = wrapper.getComponent(WorkspaceStatsPane);
    expect(stats.props("perKg")).toBe(true);
    expect(stats.props("weightKg")).toBe(72.4);
    expect(stats.text()).toContain("4.42 W/kg");
    expect(stats.text()).toContain("3.45 W/kg");
    expect(stats.text()).not.toContain("6.40 W/kg");
  });

  it("dates the key stats from the thresholds in force today", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: null,
      hr_max: { value: 180, source: "observed", effective_on: "2026-02-05" },
      weight_kg: { value: 72.4, source: "manual", effective_on: "2026-02-05" },
    });
    const { wrapper } = await mountWorkout();

    expect(api.effectiveThresholds).toHaveBeenCalledWith("a1", todayIso());
    const notes = wrapper
      .findComponent(WorkspaceStatsPane)
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));
    expect(notes[1]).toBe("Set on Feb 1, 2026");
    expect(notes[2]).toBe("Set on Feb 5, 2026");
    expect(notes[3]).toBe("Set on Feb 5, 2026");
    expect(notes[4]).toBe("As of Jan 1, 2020");
  });

  it("skips the key stats pane and its panel fetches when embedded", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    const { wrapper } = await mountWorkout({ embedded: true });

    expect(wrapper.find(".pane.stats").exists()).toBe(false);
    expect(api.athletePmc).not.toHaveBeenCalled();
    expect(api.effectiveThresholds).not.toHaveBeenCalledWith("a1", todayIso());
  });

  it("shows the notes column and the summary stats in the overview body", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".ride-title").exists()).toBe(false);
    expect(overview.find(".overview-main .notes").text()).toContain(
      "Three by twelve at threshold."
    );
    expect(overview.find(".block-layout").exists()).toBe(false);
    expect(overview.find(".overview-main .overview-stats .stats-inline").exists()).toBe(true);
    const values = overview.findAll(".stat-big .value").map((el) => el.text());
    expect(values).toContain("30.00 km");
    expect(values).toContain("300 m");
    expect(overview.find(".stat-big .unit").exists()).toBe(false);
  });

  it("omits the overview card when a planned session already owns it", async () => {
    const { wrapper } = await mountWorkout({ embedded: true, omitOverview: true });

    expect(cardTitles(wrapper)).toEqual(["Power", "Heart rate", "Cadence", "Laps"]);
    expect(wrapper.find("#card-overview").exists()).toBe(false);
    expect(wrapper.find("#block-overview-elevation").exists()).toBe(false);
  });

  it("hides ride type when nested in a planned session and still allows editing notes", async () => {
    const { wrapper } = await mountWorkout({ embeddedInPlan: true });
    const overview = card(wrapper, "Overview");

    expect(overview.find(".ride-type").exists()).toBe(false);
    expect(overview.find(".block-layout").exists()).toBe(false);
    expect(overview.find('[aria-label="Edit"]').exists()).toBe(true);
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();
    expect(overview.find('[aria-label="Description"]').exists()).toBe(true);
  });

  it("edits the ride type and description from the overview pen", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".ride-type").text()).toContain("Long ride");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    await overview.get('[aria-label="Description"]').setValue("Held **Z2**.");
    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchWorkout).toHaveBeenCalledWith(7, {
      title: "Sweet spot 7",
      description: "Held **Z2**.",
      template_id: "endurance-id",
    });
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("keeps ride type read-only when the workout fulfills a plan", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      planned_workout_id: 9,
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".ride-type").text()).toContain("Long ride");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    expect(overview.find(".ride-type .picker-list").exists()).toBe(false);
    await overview.get('[aria-label="Description"]').setValue("Held **Z2**.");
    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchWorkout).toHaveBeenCalledWith(7, {
      title: "Sweet spot 7",
      description: "Held **Z2**.",
    });
  });

  it("saves the title from the overview pen and refreshes the breadcrumb", async () => {
    vi.mocked(api.patchWorkout).mockImplementation((_id, body) =>
      Promise.resolve({
        ...workoutDetail(7),
        title: typeof body.title === "string" ? body.title : "Sweet spot 7",
      })
    );
    const { crumb } = useBreadcrumb();
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    const curveLoadCount = vi.mocked(api.ridePowerCurve).mock.calls.length;

    await overview.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Title"]').setValue("Tuesday endurance");
    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchWorkout).toHaveBeenCalledWith(7, {
      title: "Tuesday endurance",
      description: "Three by twelve at threshold.",
      template_id: null,
    });
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Tuesday endurance");
    expect(crumb.value?.current).toBe("Tuesday endurance");
    expect(vi.mocked(api.ridePowerCurve).mock.calls).toHaveLength(curveLoadCount);
  });

  it("traces the tagged session targets over the ride", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      layout_offset_s: 0,
      layout_match_score: 0.9,
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    // The 1h template is stretched over the ride, so 0.9 FTP lands at 180 W.
    expect(power.findComponent(MetricChart).props("overlayYs")).toEqual([180, 180]);
    expect(power.find(".overlay-note").exists()).toBe(false);
  });

  it("hides layout results when correlation is not accepted", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: false,
      layout_offset_s: 0,
      layout_match_score: 0.3,
    });

    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    expect(power.findComponent(MetricChart).props("overlayXs")).toBeUndefined();
  });

  it("places tagged targets at the matched layout offset", async () => {
    const intervalsLayout: BlockLayout = {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 1.0 },
          cadence: { target: 100, min: null, max: null },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 0.5 },
          cadence: { target: 70, min: null, max: null },
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "ftp", value: 0.6 },
    };
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "intervals-id",
      template_name: "VO2",
      template_group: "power_interval",
      block_layout: intervalsLayout,
    });
    vi.mocked(api.workoutTemplates).mockResolvedValue([
      {
        id: "intervals-id",
        template_id: "intervals-id",
        name: "VO2",
        group: "power_interval",
        category: "VO2max",
        environment: "unspecified",
        description: "Short",
        default_duration_s: 120,
        default_distance_m: null,
        block_layout: intervalsLayout,
        archived_at: null,
        created_at: "2026-08-01T00:00:00Z",
        updated_at: "2026-08-01T00:00:00Z",
        segments: [],
        duration_h: 0.03,
        intensity_factor: 0.8,
        tss: 10,
      },
    ]);
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      layout_offset_s: 30,
      layout_match_score: 0.95,
      layout_default_power_watts: 115,
    });
    const { wrapper } = await mountWorkout();
    const powerChart = card(wrapper, "Power").findComponent(MetricChart);
    const cadenceChart = card(wrapper, "Cadence").findComponent(MetricChart);

    expect(powerChart.props("overlayXs")).toEqual([0, 30, 30, 90, 90, 150, 150, 3600]);
    expect(powerChart.props("overlayYs")).toEqual([115, 115, 200, 200, 100, 100, 115, 115]);
    expect(powerChart.props("overlayScore")).toBe(0.95);
    expect(cadenceChart.props("overlayXs")).toEqual([30, 90, 90, 150]);
    expect(cadenceChart.props("overlayYs")).toEqual([100, 100, 70, 70]);
  });

  it("traces detected windows when interval times drift from the prescription", async () => {
    const intervalsLayout: BlockLayout = {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 1.0 },
          cadence: { target: 100, min: null, max: null },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 0.5 },
          cadence: { target: 70, min: null, max: null },
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "ftp", value: 0.6 },
    };
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "intervals-id",
      template_name: "VO2",
      template_group: "power_interval",
      block_layout: intervalsLayout,
    });
    vi.mocked(api.workoutTemplates).mockResolvedValue([
      {
        id: "intervals-id",
        template_id: "intervals-id",
        name: "VO2",
        group: "power_interval",
        category: "VO2max",
        environment: "unspecified",
        description: "Short",
        default_duration_s: 120,
        default_distance_m: null,
        block_layout: intervalsLayout,
        archived_at: null,
        created_at: "2026-08-01T00:00:00Z",
        updated_at: "2026-08-01T00:00:00Z",
        segments: [],
        duration_h: 0.03,
        intensity_factor: 0.8,
        tss: 10,
      },
    ]);
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      layout_offset_s: 20,
      layout_match_score: 0.95,
      layout_default_power_watts: 115,
      detected_laps: [
        { ...lap, lap_index: 0, start_t: 0, end_t: 20, step_group: null },
        { ...lap, lap_index: 1, start_t: 20, end_t: 95, step_group: 0 },
        { ...lap, lap_index: 2, start_t: 95, end_t: 140, step_group: 1 },
      ],
    });
    const { wrapper } = await mountWorkout();
    const powerChart = card(wrapper, "Power").findComponent(MetricChart);
    const cadenceChart = card(wrapper, "Cadence").findComponent(MetricChart);

    expect(powerChart.props("overlayXs")).toEqual([0, 20, 20, 95, 95, 140, 140, 3600]);
    expect(powerChart.props("overlayYs")).toEqual([115, 115, 200, 200, 100, 100, 115, 115]);
    expect(cadenceChart.props("overlayXs")).toEqual([20, 95, 95, 140]);
    expect(cadenceChart.props("overlayYs")).toEqual([100, 100, 70, 70]);
  });

  it("keeps the tagged session block layout behind the overview toggle, above the map", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find("#block-overview-layout").exists()).toBe(false);

    await overview.find(".more").trigger("click");

    expect(
      overview
        .findAll(".overview-details > .overview-section")
        .map((section) => section.attributes("id"))
    ).toEqual(["block-overview-layout", "block-overview-map", "block-overview-elevation"]);
    expect(overview.get("#block-overview-layout h3").text()).toBe("Block layout");
    expect(overview.get("#block-overview-layout .step-card .title-text").text()).toContain(
      "Z3 · Tempo"
    );
    // The layout is edited on its own, so it offers its blocks outside the pen.
    expect(overview.find('#block-overview-layout [aria-label="Add block"]').exists()).toBe(true);
    expect(overview.find('.step-card [aria-label^="Edit "]').exists()).toBe(true);
  });

  it("autosaves a block added outside the pen", async () => {
    vi.useFakeTimers();
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    try {
      const { wrapper } = await mountWorkout();
      const overview = card(wrapper, "Overview");
      await overview.find(".more").trigger("click");

      await overview.get('#block-overview-layout [aria-label="Add block"]').trigger("click");
      await overview.get("#block-overview-layout .add-option").trigger("click");

      expect(api.patchWorkout).not.toHaveBeenCalled();

      await vi.advanceTimersByTimeAsync(500);

      const [workoutId, body] = vi.mocked(api.patchWorkout).mock.calls[0]!;
      expect(workoutId).toBe(7);
      expect(Object.keys(body)).toEqual(["block_layout"]);
      expect(body.block_layout!.nodes).toHaveLength(2);
      expect(body.block_layout!.nodes[0]).toEqual(enduranceLayout.nodes[0]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("saves a tweaked block layout as an override for the ride", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    await overview.find(".more").trigger("click");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    await overview.get('#block-overview-layout [aria-label="Add block"]').trigger("click");
    await overview.get("#block-overview-layout .add-option").trigger("click");
    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    const body = vi.mocked(api.patchWorkout).mock.calls[0]![1];
    expect(body.block_layout!.nodes).toHaveLength(2);
    expect(body.block_layout!.nodes[0]).toEqual(enduranceLayout.nodes[0]);
  });

  it("autosaves a block derived from the measurements outside the pen", async () => {
    vi.useFakeTimers();
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    try {
      const { wrapper } = await mountWorkout();
      const overview = card(wrapper, "Overview");
      await overview.find(".more").trigger("click");

      await overview.get('#block-overview-layout [aria-label="Add block"]').trigger("click");
      await overview
        .findAll("#block-overview-layout .add-option")
        .find((option) => option.text() === "From measurement")!
        .trigger("click");

      await vi.advanceTimersByTimeAsync(500);

      const body = vi.mocked(api.patchWorkout).mock.calls[0]![1];
      expect(body.block_layout!.nodes.at(-1)).toMatchObject({
        end: { kind: "time", duration_s: 3600 },
        power: { basis: "watts", value: 200 },
        measurement_interval: { start_t: 0, end_t: 3600 },
      });
      // Outside the pen the new block opens in edit so the measurement
      // window can be adjusted, then saved with the floppy.
      expect(overview.findAll("#block-overview-layout .step-card .recap")).toHaveLength(1);
      expect(overview.find("#block-overview-layout .measurement-chart").exists()).toBe(true);
      expect(overview.find('#block-overview-layout [aria-label="Save block"]').exists()).toBe(true);
    } finally {
      vi.useRealTimers();
    }
  });

  it("leaves an untouched layout out of the patch", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();
    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(vi.mocked(api.patchWorkout).mock.calls[0]![1]).not.toHaveProperty("block_layout");
  });

  it("adopts the layout of the ride type it is switched to", async () => {
    const intervalsLayout: BlockLayout = {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 1.1 },
          cadence: null,
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 120 },
          power: { basis: "ftp", value: 0.5 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    };
    vi.mocked(api.workoutTemplates).mockResolvedValue([
      enduranceTemplate,
      {
        ...enduranceTemplate,
        id: "intervals-id",
        template_id: "intervals-id",
        name: "VO2",
        group: "power_interval",
        category: "VO2max",
        default_duration_s: 180,
        block_layout: intervalsLayout,
      },
    ]);
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
      block_layout_overridden: true,
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    await overview.find(".more").trigger("click");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    expect(overview.findAll("#block-overview-layout .step-card")).toHaveLength(1);

    await overview.get('.ride-type [aria-label="Power interval"]').trigger("click");
    await overview
      .findAll(".ride-type .template")
      .find((option) => option.text().includes("VO2"))!
      .trigger("click");
    await flushPromises();

    const steps = overview.findAll("#block-overview-layout .step-card");
    expect(steps).toHaveLength(2);
    expect(steps[0].get(".title-text").text()).toContain("Z5 · VO₂max");
    expect(overview.get("#block-overview-layout .power-bar").attributes("style")).toContain(
      "var(--workout-group-power-interval)"
    );

    await overview.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    // The catalog layout is the ride's prescription, not an override of it.
    expect(api.patchWorkout).toHaveBeenCalledWith(7, {
      title: "Sweet spot 7",
      description: "Three by twelve at threshold.",
      template_id: "intervals-id",
    });
  });

  it("clears the override when resetting to the session layout", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      block_layout: enduranceLayout,
      block_layout_overridden: true,
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    await overview.find(".more").trigger("click");
    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    await overview.get(".reset-layout").trigger("click");
    await flushPromises();

    expect(api.patchWorkout).toHaveBeenCalledWith(7, { block_layout: null });
  });

  it("offers a layout above the map when editing a ride that has none", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");
    await overview.find(".more").trigger("click");

    expect(overview.find("#block-overview-layout").exists()).toBe(false);
    expect(
      overview
        .findAll(".overview-details > .overview-section")
        .map((section) => section.attributes("id"))
    ).toEqual(["block-overview-map", "block-overview-elevation"]);

    await overview.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();

    expect(overview.find('#block-overview-layout [aria-label="Add block"]').exists()).toBe(true);
    expect(overview.find("#block-overview-layout .step-card").exists()).toBe(false);
    expect(
      overview
        .findAll(".overview-details > .overview-section")
        .map((section) => section.attributes("id"))
    ).toEqual(["block-overview-layout", "block-overview-map", "block-overview-elevation"]);
  });

  it("uses the canonical actual TSS instead of the FIT session estimate", async () => {
    const detail = workoutDetail(7);
    detail.ride!.training_stress_score = 95;
    vi.mocked(api.workout).mockResolvedValue(detail);
    const { wrapper } = await mountWorkout();
    const tss = card(wrapper, "Overview")
      .findAll(".stat-big")
      .find((stat) => stat.find('[aria-label="TSS definition"]').exists())!;

    expect(tss.get(".value").text()).toBe("80");
  });

  it("always shows the avg/max table in the summary", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".details-toggle").exists()).toBe(false);
    expect(overview.find(".overview-stats .ride-table").exists()).toBe(true);
    expect(overview.find(".ride-table").text()).toContain("Heart Rate");
  });

  it("keeps the map and elevation behind the overview toggle", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".map-block").exists()).toBe(false);
    expect(overview.find("#block-overview-elevation").exists()).toBe(false);
    expect(overview.find(".section-heading").exists()).toBe(false);

    await overview.find(".more").trigger("click");

    expect(overview.find(".map-block").exists()).toBe(true);
    expect(overview.find("#block-overview-analysis").exists()).toBe(false);
    expect(overview.findAll("h2").map((heading) => heading.text())).toEqual([
      "Overview",
      "Map",
      "Elevation",
    ]);
    expect(overview.text()).not.toContain("Click a legend entry");
    expect(overview.text()).not.toContain("Single chart");
    expect(overview.text()).not.toContain("Multiple charts");
    expect(overview.text()).not.toContain("Uniform bins");
  });

  it("shows the ride curve as the main content of each metric card", async () => {
    const { wrapper } = await mountWorkout();
    await card(wrapper, "Overview").get(".more").trigger("click");

    expect(metricChart(wrapper, "Power").props("ys")).toEqual([180, 220, 200]);
    expect(metricChart(wrapper, "Heart rate").props("ys")).toEqual([120, 145, 135]);
    expect(metricChart(wrapper, "Cadence").props("ys")).toEqual([80, 88, 84]);
    expect(metricChart(wrapper, "Elevation").props("ys")).toEqual([100, 150, 100]);
    expect(
      ["Power", "Heart rate", "Cadence"].map((title) => card(wrapper, title).find(".more").exists())
    ).toEqual([true, true, true]);
    expect(wrapper.get("#block-overview-elevation").find(".more").exists()).toBe(false);
    expect(card(wrapper, "Power").find(".lap-analysis").exists()).toBe(false);
    expect(
      ["Power", "Heart rate", "Cadence"].map((title) =>
        card(wrapper, title).get('[role="separator"]').attributes("aria-label")
      )
    ).toEqual([
      "Resize power curve height",
      "Resize heart-rate curve height",
      "Resize cadence curve height",
    ]);
    expect(
      wrapper.get("#block-overview-elevation").get('[role="separator"]').attributes("aria-label")
    ).toBe("Resize elevation curve height");
    expect(card(wrapper, "Cadence").text()).not.toContain("Mean max");
  });

  it("puts the ride-curve legend on each distribution pane", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: { value: 320, source: "manual", effective_on: "2026-02-01" },
      hr_max: { value: 188, source: "observed", effective_on: "2026-02-05" },
      weight_kg: { value: 72.4, source: "manual", effective_on: "2026-02-05" },
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    const heartRate = card(wrapper, "Heart rate");
    const cadence = card(wrapper, "Cadence");

    await power
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    await cadence
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");

    expect(power.find(".legend-title").text()).toMatch(
      /^Power · MAP of\s+320 W\s+·\s+\w+ \d+, 2026$/
    );
    expect(power.findAll(".legend-emphasis").map((node) => node.text())).toEqual([
      "320 W",
      expect.stringMatching(/2026/),
    ]);
    expect(heartRate.find(".legend-title").text()).toMatch(
      /^Heart rate · HRmax of\s+188 bpm\s+·\s+\w+ \d+, 2026$/
    );
    expect(heartRate.findAll(".legend-emphasis").map((node) => node.text())).toEqual([
      "188 bpm",
      expect.stringMatching(/2026/),
    ]);
    expect(cadence.find(".legend-title").text()).toBe("Cadence");
    expect(cadence.get('[role="separator"]').attributes("aria-label")).toBe(
      "Resize cadence distribution height"
    );
    expect(
      [power, heartRate, cadence].map((pane) => pane.find('[role="tooltip"]').exists())
    ).toEqual([false, false, false]);
  });

  it("uses date-effective lactate power and HR zones with pair dates", async () => {
    vi.mocked(api.athlete).mockResolvedValue({
      ...athleteWithZones(),
      power_zone_reference: "lactate",
      hr_zone_reference: "lactate",
      map_watts: 400,
      lt1_watts: 200,
      lt2_watts: 300,
      lt1_hr_bpm: 150,
      lt2_hr_bpm: 180,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: null,
      map: effective(400, "2026-02-01"),
      hr_max: null,
      weight_kg: null,
      lt1_watts: effective(200, "2026-01-01"),
      lt2_watts: effective(300, "2026-02-01"),
      lt1_hr: effective(150, "2026-01-15"),
      lt2_hr: effective(180, "2026-02-15"),
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    await clickPowerView(wrapper, "Mean max");
    const meanMax = power.getComponent(WorkoutMeanMaxChart);
    expect(meanMax.props("defaultZoneReference")).toBe("lactate");
    expect(meanMax.props("zoneDisplay")).toBe("lactate");
    expect(meanMax.props("anchors")).toMatchObject({ lt1: 200, lt2: 300, map: 400 });
    expect(meanMax.props("weightKg")).toBe(50);
    expect(meanMax.getComponent(PowerCurveCompare).props("weightKg")).toBe(50);

    await clickPowerView(wrapper, "Distribution");
    const powerTable = power.getComponent(PowerZoneDistributionTable);
    expect(powerTable.props("thresholdLabel")).toBe("LT1 / LT2");
    expect(powerTable.props("thresholdValue")).toBe("200 W / 300 W");
    expect(powerTable.props("thresholdDate")).toBe(formatIsoDay("2026-02-01"));
    expect(powerTable.props("rows").map((row) => row.zoneShortLabel)).toEqual([
      "Z1",
      "Z2",
      "Z3",
      "Z4",
      "Z5",
      "Z6",
    ]);

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    const hrTable = heartRate.getComponent(PowerZoneDistributionTable);
    expect(hrTable.props("thresholdLabel")).toBe("LT1 / LT2 HR");
    expect(hrTable.props("thresholdValue")).toBe("150 bpm / 180 bpm");
    expect(hrTable.props("thresholdDate")).toBe(formatIsoDay("2026-02-15"));
    expect(hrTable.props("rows").map((row) => row.zoneShortLabel)).toEqual([
      "Z1",
      "Z2",
      "Z3",
      "Z4",
      "Z5",
    ]);

    const stats = wrapper.getComponent(WorkspaceStatsPane);
    expect(stats.props("powerZoneReference")).toBe("lactate");
    expect(stats.props("hrZoneReference")).toBe("lactate");
    expect(stats.props("powerAnchors")).toMatchObject({ lt1: 200, lt2: 300 });
    expect(stats.props("hrAnchors")).toMatchObject({ lt1Hr: 150, lt2Hr: 180 });
  });

  it("uses Coggan FTP and LTHR ride zones", async () => {
    vi.mocked(api.athlete).mockResolvedValue({
      ...athleteWithZones(),
      power_zone_reference: "coggan",
      hr_zone_reference: "coggan",
      ftp_watts: 250,
      hr_max_bpm: 188,
      lthr_bpm: 170,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: effective(250, "2026-02-01"),
      map: null,
      hr_max: effective(188, "2026-02-05"),
      weight_kg: null,
      lthr: effective(170, "2026-02-03"),
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    await clickPowerView(wrapper, "Distribution");
    const powerTable = power.getComponent(PowerZoneDistributionTable);
    expect(powerTable.props("thresholdLabel")).toBe("FTP");
    expect(powerTable.props("thresholdValue")).toBe("250 W");
    expect(powerTable.props("rows").map((row) => row.zoneShortLabel)).toEqual([
      "Z1",
      "Z2",
      "Z3",
      "Z4",
      "Z5",
      "Z6",
      "Z7",
    ]);

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    const hrTable = heartRate.getComponent(PowerZoneDistributionTable);
    expect(hrTable.props("thresholdLabel")).toBe("LTHR");
    expect(hrTable.props("thresholdValue")).toBe("170 bpm");
    expect(hrTable.props("rows").map((row) => row.zoneShortLabel)).toEqual([
      "Z1",
      "Z2",
      "Z3",
      "Z4",
      "Z5",
    ]);
  });

  it("uses ventilatory power and HR zones", async () => {
    vi.mocked(api.athlete).mockResolvedValue({
      ...athleteWithZones(),
      power_zone_reference: "ventilatory",
      hr_zone_reference: "ventilatory",
      map_watts: 400,
      vt1_watts: 180,
      vt2_watts: 280,
      vt1_hr_bpm: 145,
      vt2_hr_bpm: 175,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: null,
      map: effective(400, "2026-02-01"),
      hr_max: null,
      weight_kg: null,
      vt1_watts: effective(180, "2026-01-01"),
      vt2_watts: effective(280, "2026-02-01"),
      vt1_hr: effective(145, "2026-01-15"),
      vt2_hr: effective(175, "2026-02-15"),
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    await clickPowerView(wrapper, "Distribution");
    const powerTable = power.getComponent(PowerZoneDistributionTable);
    expect(powerTable.props("thresholdLabel")).toBe("VT1 / VT2");
    expect(powerTable.props("thresholdValue")).toBe("180 W / 280 W");
    expect(powerTable.props("rows")).toHaveLength(6);

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    const hrTable = heartRate.getComponent(PowerZoneDistributionTable);
    expect(hrTable.props("thresholdLabel")).toBe("VT1 / VT2 HR");
    expect(hrTable.props("thresholdValue")).toBe("145 bpm / 175 bpm");
    expect(hrTable.props("rows")).toHaveLength(5);
  });

  it("falls back silently when ride-day convention anchors are unset", async () => {
    vi.mocked(api.athlete).mockResolvedValue({
      ...athleteWithZones(),
      power_zone_reference: "lactate",
      hr_zone_reference: "ventilatory",
      ftp_watts: 250,
      hr_max_bpm: 188,
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: effective(250, "2026-02-01"),
      map: null,
      hr_max: effective(188, "2026-02-05"),
      weight_kg: null,
    });
    const { wrapper } = await mountWorkout();
    expect(api.effectiveThresholds).toHaveBeenCalledWith("a1", "2026-03-12");

    const power = card(wrapper, "Power");
    await clickPowerView(wrapper, "Distribution");
    const powerTable = power.getComponent(PowerZoneDistributionTable);
    expect(powerTable.props("thresholdLabel")).toBe("FTP");
    expect(powerTable.props("rows")).toHaveLength(7);

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    const hrTable = heartRate.getComponent(PowerZoneDistributionTable);
    expect(hrTable.props("thresholdLabel")).toBe("HRmax");
    expect(hrTable.props("rows")).toHaveLength(5);
  });

  it("keeps independent ranges across card views and filters distributions", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: { value: 320, source: "manual", effective_on: "2026-02-01" },
      hr_max: { value: 188, source: "observed", effective_on: "2026-02-05" },
      weight_kg: { value: 72.4, source: "manual", effective_on: "2026-02-05" },
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    const heartRate = card(wrapper, "Heart rate");
    const cadence = card(wrapper, "Cadence");

    power.findComponent(MetricChart).vm.$emit("update:range", { start: 0, end: 1800 });
    heartRate.findComponent(MetricChart).vm.$emit("update:range", { start: 1800, end: 3600 });
    cadence.findComponent(MetricChart).vm.$emit("update:range", { start: 0, end: 1800 });
    await wrapper.vm.$nextTick();

    expect(power.find(".range-badge").text()).toContain("0m–30m");
    expect(heartRate.find(".range-badge").text()).toContain("30m–1:00");
    expect(cadence.find(".range-badge").text()).toContain("0m–30m");

    await power
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");
    await cadence
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Distribution")!
      .trigger("click");

    expect(power.findComponent(PowerZoneDistributionTable).props("totalSeconds")).toBe(1800);
    expect(heartRate.findComponent(PowerZoneDistributionTable).props("totalSeconds")).toBe(1800);
    expect(cadence.findComponent(MetricDistribution).props("values")).toEqual([80, 88]);
    expect(power.find(".range-badge").exists()).toBe(true);
  });

  it("selects laps independently per metric and restores the full ride", async () => {
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      detected_laps: [
        { ...lap, lap_index: 0, start_t: 0, end_t: 900 },
        { ...lap, lap_index: 1, start_t: 900, end_t: 1800 },
        { ...lap, lap_index: 2, start_t: 1800, end_t: 3600 },
      ],
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    const heartRate = card(wrapper, "Heart rate");

    await power.get(".more").trigger("click");
    expect(power.get(".lap-analysis .stats").text()).toContain("180 W");
    expect(
      power
        .get('[aria-label="Power lap source"]')
        .findAll('[role="tab"]')
        .map((tab) => tab.text())
    ).toEqual(["Automatic", "Manual"]);
    await power.findAll(".seg")[0].trigger("click");
    await wrapper.vm.$nextTick();

    expect(power.findComponent(MetricChart).props("range")).toEqual({ start: 0, end: 900 });
    expect(heartRate.find(".range-badge").exists()).toBe(false);

    await power.get('[aria-label="Power lap source"]').findAll("button")[1].trigger("click");
    await wrapper.vm.$nextTick();
    await power.findAll(".seg")[1].trigger("click");
    await wrapper.vm.$nextTick();

    expect(power.findComponent(MetricChart).props("range")).toEqual({ start: 1800, end: 3600 });
    expect(heartRate.findComponent(MetricChart).props("range")).toBeNull();

    await power.get('button[aria-label="Clear Power range"]').trigger("click");
    await wrapper.vm.$nextTick();
    expect(power.findComponent(MetricChart).props("range")).toBeNull();
  });

  it("colors detected laps by their prescribed step", async () => {
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      layout_matched: true,
      detected_laps: [
        { ...lap, lap_index: 0, start_t: 0, end_t: 900, step_group: 0 },
        { ...lap, lap_index: 1, start_t: 900, end_t: 1800, step_group: 1 },
        { ...lap, lap_index: 2, start_t: 1800, end_t: 2700, step_group: 0 },
        { ...lap, lap_index: 3, start_t: 2700, end_t: 3600 },
      ],
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");
    await power.get(".more").trigger("click");

    expect(
      power.findAll(".seg").map((seg) => seg.classes().find((name) => name.startsWith("tone-")))
    ).toEqual(["tone-0", "tone-1", "tone-0", "tone-none"]);
  });

  it("waits for the track before loading analysis and comparison curves", async () => {
    let arrive: (value: Track) => void = () => {};
    vi.mocked(api.track).mockReturnValue(
      new Promise<Track>((resolve) => {
        arrive = resolve;
      })
    );
    const { wrapper } = await mountWorkout();

    expect(card(wrapper, "Power").find(".more").exists()).toBe(true);
    expect(api.ridePowerCurve).not.toHaveBeenCalled();
    expect(api.athletePowerCurve).not.toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
    await clickPowerView(wrapper, "Mean max");
    expect(card(wrapper, "Power").text()).toContain("Loading power curves…");

    arrive(track);
    await flushPromises();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, {});
    expect(api.athletePowerCurve).toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
    await card(wrapper, "Heart rate")
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await flushPromises();
    expect(api.athleteHrCurve).toHaveBeenCalled();
    await card(wrapper, "Power").get(".more").trigger("click");

    expect(card(wrapper, "Power").find(".lap-analysis").exists()).toBe(true);
    expect(card(wrapper, "Power").findAll(".seg")).toHaveLength(2);
  });

  it("loads power curves when the track request fails", async () => {
    vi.mocked(api.track).mockRejectedValue(new Error("track unavailable"));

    const { wrapper } = await mountWorkout();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, {});
    expect(api.athletePowerCurve).not.toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
    await clickPowerView(wrapper, "Mean max");
    await flushPromises();
    expect(api.athletePowerCurve).toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
    await card(wrapper, "Heart rate")
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await flushPromises();
    expect(api.athleteHrCurve).toHaveBeenCalled();
  });

  it("resets to the full ride when the Analysis pane is collapsed", async () => {
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    await power.get(".more").trigger("click");
    expect(power.findAll("h2").map((heading) => heading.text())).toContain("Laps analysis");

    await power.findAll(".seg")[1].trigger("click");
    await wrapper.vm.$nextTick();
    expect(power.findComponent(MetricChart).props("range")).toEqual({ start: 1800, end: 3600 });

    await power.get(".more").trigger("click");
    await wrapper.vm.$nextTick();

    expect(power.findComponent(MetricChart).props("range")).toBeNull();
    expect(power.find(".range-badge").exists()).toBe(false);
  });

  it("uses a selected range for this-ride mean max and clears it from the badge", async () => {
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    power.findComponent(MetricChart).vm.$emit("update:range", { start: 0, end: 1800 });
    await wrapper.vm.$nextTick();
    await power
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");

    const ranged = power.findComponent(WorkoutMeanMaxChart);
    expect(ranged.props("rideRange")).toEqual({ start: "0m", end: "30m" });
    expect(ranged.props("ride")!.points[0]!.max_power).toBe(220);
    expect(ranged.props("rideEffortDisabled")).toBe(true);
    expect(ranged.props("rideEffortHint")).toContain("Clear the selected range");

    await power.get('button[aria-label="Clear Power range"]').trigger("click");

    expect(power.find(".range-badge").exists()).toBe(false);
    const restored = power.findComponent(WorkoutMeanMaxChart);
    expect(restored.props("ride")).toEqual(ridePowerCurve);
    expect(restored.props("rideEffortDisabled")).toBe(false);
  });

  it("refetches only the ride curve when its effort changes", async () => {
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const chart = card(wrapper, "Power").getComponent(WorkoutMeanMaxChart);
    vi.mocked(api.ridePowerCurve).mockClear();
    vi.mocked(api.athletePowerCurve).mockClear();

    chart.vm.$emit("update:rideAfterWork", 1000);
    await flushPromises();

    expect(api.ridePowerCurve).toHaveBeenCalledTimes(1);
    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, { afterKj: 1000 });
    expect(api.athletePowerCurve).not.toHaveBeenCalled();
    expect(card(wrapper, "Power").getComponent(WorkoutMeanMaxChart).props("rideAfterWork")).toBe(
      1000
    );
  });

  it("keeps the ride legend open while its effort changes and across a failed request", async () => {
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const power = card(wrapper, "Power");

    await power.get("[data-dropdown-trigger]").trigger("click");
    expect(power.find(".dropdown-panel").exists()).toBe(true);
    expect(power.find(".dropdown-panel").text()).not.toContain("Curve 1");

    vi.mocked(api.ridePowerCurve).mockClear();
    power
      .getComponent(WorkoutMeanMaxChart)
      .getComponent(EffortSlider)
      .vm.$emit("update:modelValue", 500);
    await flushPromises();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, { afterKj: 500 });
    expect(power.find(".dropdown-panel").exists()).toBe(true);
    expect(power.find(".curve.fixed .editor").exists()).toBe(true);

    vi.mocked(api.ridePowerCurve).mockRejectedValueOnce(new Error("Ride curve failed"));
    power
      .getComponent(WorkoutMeanMaxChart)
      .getComponent(EffortSlider)
      .vm.$emit("update:modelValue", 1000);
    await flushPromises();

    expect(power.find(".dropdown-panel").exists()).toBe(true);
    const chart = power.getComponent(WorkoutMeanMaxChart);
    expect(chart.props("ride")).toBeNull();
    // Loaded comparison curves stay drawn; the notice names the ride curve.
    expect(chart.props("placeholder")).toBeNull();
    expect(power.find(".chart-placeholder").exists()).toBe(false);
    expect(power.get(".chart-notice").text()).toBe("This ride: Ride curve failed");
    const series = chart.props("series") as { points: unknown[] }[];
    expect(series[0]!.points).toHaveLength(1);
    wrapper.unmount();
  });

  it("shows the placeholder only when no curve has points and names each failed curve", async () => {
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const power = card(wrapper, "Power");
    await power.get("[data-dropdown-trigger]").trigger("click");
    const range = timeWindowRangeLabels({ preset: "6m" });

    vi.mocked(api.ridePowerCurve).mockRejectedValueOnce(new Error("Ride curve failed"));
    power
      .getComponent(WorkoutMeanMaxChart)
      .getComponent(EffortSlider)
      .vm.$emit("update:modelValue", 500);
    await flushPromises();
    expect(power.get(".chart-notice").text()).toBe("This ride: Ride curve failed");

    vi.mocked(api.athletePowerCurve).mockRejectedValueOnce(new Error("comparison failed"));
    await power.get(".curve:not(.fixed) .curve-title").trigger("click");
    await power.findAll(".segment")[2]!.trigger("click");
    await flushPromises();

    const placeholder = power.get(".chart-placeholder");
    expect(placeholder.classes()).toContain("error");
    expect(placeholder.text()).toContain("This ride: Ride curve failed");
    expect(placeholder.text()).toContain(`from ${range.start} to ${range.end}: comparison failed`);
    expect(power.find("canvas").exists()).toBe(false);
    expect(power.find(".dropdown-panel").exists()).toBe(true);
    wrapper.unmount();
  });

  it("clears only the failed comparison curve and names it", async () => {
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const power = card(wrapper, "Power");
    await power.get("[data-dropdown-trigger]").trigger("click");
    await power.get(".curve:not(.fixed) .curve-title").trigger("click");

    vi.mocked(api.athletePowerCurve).mockRejectedValueOnce(new Error("comparison failed"));
    await power.findAll(".segment")[2]!.trigger("click");
    await flushPromises();

    const range = timeWindowRangeLabels({ preset: "6m" });
    const chart = power.getComponent(WorkoutMeanMaxChart);
    const series = chart.props("series") as {
      id: string;
      points: unknown[];
      rideCount: number | null;
    }[];
    expect(series[0]!.points).toEqual([]);
    expect(series[0]!.rideCount).toBeNull();
    expect(chart.props("ride")?.points).toHaveLength(ridePowerCurve.points.length);
    expect(power.find(".dropdown-panel").exists()).toBe(true);
    expect(power.get(".chart-notice").text()).toBe(
      `from ${range.start} to ${range.end}: comparison failed`
    );
    wrapper.unmount();
  });

  it("clears comparison curves and keeps ride Effort levels across a unit switch", async () => {
    vi.mocked(api.ridePowerCurve).mockResolvedValue({ ...ridePowerCurve, total_work: 1200 });
    vi.mocked(api.athletePowerCurve).mockImplementation((_athleteId, opts) =>
      Promise.resolve({
        ...athletePowerCurve,
        ride_count: 18,
        max_work: opts?.perKg ? 38 : 1900,
        history_max_work: opts?.perKg ? 38 : 1900,
      })
    );
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const power = card(wrapper, "Power");
    await power.get("[data-dropdown-trigger]").trigger("click");

    const pending = deferred<AthletePowerCurve>();
    vi.mocked(api.athletePowerCurve).mockImplementation((_athleteId, opts) =>
      opts?.perKg ? pending.promise : Promise.resolve(athletePowerCurve)
    );
    usePowerUnit().perKg.value = true;
    await wrapper.vm.$nextTick();
    await flushPromises();

    const chart = power.getComponent(WorkoutMeanMaxChart);
    const series = chart.props("series") as {
      points: unknown[];
      rideCount: number | null;
      maxWork: number | null;
    }[];
    expect(series[0]!.points).toEqual([]);
    expect(series[0]!.rideCount).toBeNull();
    expect(series[0]!.maxWork).toBeNull();
    expect(chart.props("loadingIds")).toEqual(["pcw-1"]);
    // Ride total work 1200 kJ over 50 kg = 24 kJ/kg is the fallback scale.
    expect(chart.props("effortMaxWork")).toBe(24);
    expect(power.find(".dropdown-panel").exists()).toBe(true);
    expect(power.get(".curve:not(.fixed) .loading").text()).toBe("Loading…");
    const slider = power.getComponent(WorkoutMeanMaxChart).getComponent(EffortSlider);
    expect(slider.props("levels")).toEqual([0, 5, 10, 15, 20]);

    pending.resolve({
      ...athletePowerCurve,
      ride_count: 18,
      max_work: 38,
      history_max_work: 38,
    });
    await flushPromises();
    expect(power.getComponent(WorkoutMeanMaxChart).props("effortMaxWork")).toBe(38);
    expect(power.find(".curve:not(.fixed) .loading").exists()).toBe(false);
    usePowerUnit().perKg.value = false;
    await flushPromises();
    wrapper.unmount();
  });

  it("loads comparison curves and gives the power and heart-rate plots a profile legend", async () => {
    const { wrapper } = await mountWorkout();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7, {});
    expect(api.athletePowerCurve).not.toHaveBeenCalled();
    expect(api.athleteHrCurve).not.toHaveBeenCalled();

    const power = card(wrapper, "Power");
    expect(power.find("#power-panel-ride").exists()).toBe(true);

    await clickPowerView(wrapper, "Mean max");
    await flushPromises();
    expect(api.athletePowerCurve).toHaveBeenCalledTimes(1);
    expect(api.athletePowerCurve).toHaveBeenCalledWith("a1", { period: "3m" });
    expect(api.athleteHrCurve).not.toHaveBeenCalled();
    expect(power.find("#power-panel-meanmax").exists()).toBe(true);
    expect(power.get('[role="separator"]').attributes("aria-label")).toBe(
      "Resize mean max power height"
    );
    expect(power.get("[data-dropdown-trigger]").text()).toContain("Mean Max Power");
    expect(power.findAll("[data-dropdown-trigger] .series")).toHaveLength(2);

    const heartRate = card(wrapper, "Heart rate");
    await heartRate
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await flushPromises();
    expect(api.athleteHrCurve).toHaveBeenCalledTimes(1);
    expect(heartRate.get("[data-dropdown-trigger]").text()).toContain("Mean Max Heart Rate");
    expect(heartRate.get('[role="separator"]').attributes("aria-label")).toBe(
      "Resize mean max heart-rate height"
    );

    await clickPowerView(wrapper, "Distribution");
    expect(power.find("#power-panel-meanmax").exists()).toBe(false);
    expect(power.find("#power-panel-distribution").text()).toContain(
      "No power thresholds are available for this workout date."
    );
  });

  it("disables elevation navigation and hides its section without altitude samples", async () => {
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      points: track.points.map((point) => ({ ...point, alt: null })),
      available_metrics: track.available_metrics.filter((metric) => metric !== "alt"),
    });
    const { wrapper } = await mountWorkout();
    await card(wrapper, "Overview").get(".more").trigger("click");

    expect(panelItem(wrapper, "Elevation").attributes("disabled")).toBeDefined();
    expect(wrapper.find("#block-overview-elevation").exists()).toBe(false);
    expect(wrapper.find("#card-elevation").exists()).toBe(false);
    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
  });

  it("hides the cards whose source data is missing", async () => {
    vi.mocked(api.workout).mockResolvedValue({ ...workoutDetail(7), ride: null });
    const { wrapper } = await mountWorkout();

    expect(cardTitles(wrapper)).toEqual(["Overview"]);
    expect(api.ridePowerCurve).not.toHaveBeenCalled();
  });

  it("reloads when the workout id changes", async () => {
    const { wrapper } = await mountWorkout();

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();

    expect(api.workout).toHaveBeenLastCalledWith(8);
    expect(api.track).toHaveBeenLastCalledWith(8);
    expect(api.ridePowerCurve).toHaveBeenLastCalledWith(8, {});
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 8");
  });

  it("resets all metric smoothing when the workout id changes", async () => {
    const { wrapper } = await mountWorkout();
    const titles = ["Power", "Heart rate", "Cadence", "Elevation"] as const;
    await card(wrapper, "Overview").get(".more").trigger("click");

    for (const title of titles) {
      const chart = metricChart(wrapper, title);
      await chart.get("[data-dropdown-trigger]").trigger("click");
      await chart.get(`[aria-label="${title} smoothing"]`).findAll("button")[1].trigger("click");
      expect(chart.props("smoothing")).toBe(5);
    }

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();
    await card(wrapper, "Overview").get(".more").trigger("click");

    for (const title of titles) {
      expect(metricChart(wrapper, title).props("smoothing")).toBe(1);
    }
  });

  it("drops the power curve of the workout left behind by a reload", async () => {
    let releaseStale: (curve: RidePowerCurve) => void = () => {};
    vi.mocked(api.ridePowerCurve).mockImplementationOnce(
      () => new Promise<RidePowerCurve>((resolve) => (releaseStale = resolve))
    );
    const { wrapper } = await mountWorkout();

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();
    releaseStale({ ...ridePowerCurve, workout_id: 99 });
    await flushPromises();
    await clickPowerView(wrapper, "Mean max");

    expect(
      card(wrapper, "Power").findComponent({ name: "WorkoutMeanMaxChart" }).props("ride")
    ).toMatchObject({
      workout_id: ridePowerCurve.workout_id,
    });
  });

  it("drops comparison curves from the workout left behind by a reload", async () => {
    const stalePower = deferred<AthletePowerCurve>();
    const staleHr = deferred<{
      athlete_id: string;
      start: null;
      end: null;
      period: string;
      ride_count: number;
      excluded_outliers: number;
      exclude_outliers: boolean;
      points: {
        duration_s: number;
        max_hr: number;
        p50: null;
        p90: null;
        p95: null;
        p99: null;
        best_day: string;
        samples_count: number;
        ride_count: number;
      }[];
    }>();
    const freshPower: AthletePowerCurve = {
      ...athletePowerCurve,
      points: athletePowerCurve.points.map((point) => ({ ...point, max_power: 111 })),
    };
    const freshHr = {
      athlete_id: "a1",
      start: null,
      end: null,
      period: "3m",
      ride_count: 4,
      excluded_outliers: 0,
      exclude_outliers: true,
      points: [
        {
          duration_s: 60,
          max_hr: 150,
          p50: null,
          p90: null,
          p95: null,
          p99: null,
          best_day: "2026-03-01",
          samples_count: 1,
          ride_count: 1,
        },
      ],
    };
    vi.mocked(api.athletePowerCurve)
      .mockImplementationOnce(() => stalePower.promise)
      .mockResolvedValue(freshPower);
    vi.mocked(api.athleteHrCurve)
      .mockImplementationOnce(() => staleHr.promise)
      .mockResolvedValue(freshHr);
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    await vi.waitFor(() => expect(api.athletePowerCurve).toHaveBeenCalledTimes(1));
    await card(wrapper, "Heart rate")
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await vi.waitFor(() => expect(api.athleteHrCurve).toHaveBeenCalledTimes(1));

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();
    await clickPowerView(wrapper, "Mean max");
    await vi.waitFor(() => expect(api.athletePowerCurve).toHaveBeenCalledTimes(2));
    await card(wrapper, "Heart rate")
      .findAll(".segmented-btn")
      .find((button) => button.text() === "Mean max")!
      .trigger("click");
    await vi.waitFor(() => expect(api.athleteHrCurve).toHaveBeenCalledTimes(2));
    stalePower.resolve({
      ...athletePowerCurve,
      points: athletePowerCurve.points.map((point) => ({ ...point, max_power: 999 })),
    });
    staleHr.resolve({
      ...freshHr,
      points: freshHr.points.map((point) => ({ ...point, max_hr: 199 })),
    });
    await flushPromises();

    const powerComparison = card(wrapper, "Power").getComponent(PowerCurveCompare);
    expect(powerComparison.props("windows")![0]!.points[0]!.max_power).toBe(111);
    const heartRate = card(wrapper, "Heart rate");
    const hrComparison = heartRate.getComponent(WorkoutMeanMaxChart);
    expect(
      hrComparison.getComponent(PowerCurveCompare).props("windows")![0]!.points[0]!.max_power
    ).toBe(150);
  });

  it("snaps comparison efforts on a unit switch", async () => {
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const chart = card(wrapper, "Power").getComponent(WorkoutMeanMaxChart);
    vi.mocked(api.athletePowerCurve).mockClear();

    chart.vm.$emit("update:windows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-sky", afterWork: 1500 },
    ]);
    await vi.waitFor(() =>
      expect(api.athletePowerCurve).toHaveBeenCalledWith(
        "a1",
        expect.objectContaining({ period: "3m", afterKj: 1500 })
      )
    );
    vi.mocked(api.athletePowerCurve).mockClear();

    usePowerUnit().perKg.value = true;
    await vi.waitFor(() =>
      expect(api.athletePowerCurve).toHaveBeenCalledWith(
        "a1",
        expect.objectContaining({ period: "3m", perKg: true, afterKjPerKg: 30 })
      )
    );
  });

  it("clamps the ride effort to the ride total work after a unit snap", async () => {
    vi.mocked(api.workout).mockResolvedValue({ ...workoutDetail(7), weight_kg: 80 });
    vi.mocked(api.ridePowerCurve).mockImplementation((_id, opts) => {
      if (opts?.afterKjPerKg != null) {
        return Promise.resolve({ ...ridePowerCurve, total_work: 10.25 });
      }
      if (opts?.afterKj === 1000) {
        return Promise.resolve({ ...ridePowerCurve, total_work: 820, points: [] });
      }
      return Promise.resolve({ ...ridePowerCurve, total_work: 820 });
    });
    usePowerUnit().perKg.value = true;
    const { wrapper } = await mountWorkout();
    await clickPowerView(wrapper, "Mean max");
    const chart = card(wrapper, "Power").getComponent(WorkoutMeanMaxChart);

    chart.vm.$emit("update:rideAfterWork", 800);
    await vi.waitFor(() =>
      expect(api.ridePowerCurve).toHaveBeenCalledWith(7, { afterKjPerKg: 10 })
    );
    await flushPromises();

    usePowerUnit().perKg.value = false;
    await vi.waitFor(() =>
      expect(api.ridePowerCurve).toHaveBeenLastCalledWith(7, { afterKj: 500 })
    );
    await flushPromises();
    const restored = card(wrapper, "Power").getComponent(WorkoutMeanMaxChart);
    expect(restored.props("rideAfterWork")).toBe(500);
    expect(restored.props("ride")!.points).toHaveLength(1);
  });
});

describe("WorkoutView compact", () => {
  it("defaults to Cards, switches views, and restores the stored choice", async () => {
    const first = await mountWorkout();
    expect(cardTitles(first.wrapper)).toEqual([
      "Overview",
      "Power",
      "Heart rate",
      "Cadence",
      "Laps",
    ]);
    expect(first.wrapper.get(".ride-view-switch button").attributes("aria-pressed")).toBe("true");

    await selectView(first.wrapper, "Compact");
    expect(cardTitles(first.wrapper)).toEqual(["Overview", "Ride curves"]);
    expect(JSON.parse(localStorage.getItem(COMPACT_RIDE_STORAGE_KEY)!).view).toBe("compact");

    await selectView(first.wrapper, "Cards");
    expect(cardTitles(first.wrapper)).toContain("Power");
    await selectView(first.wrapper, "Compact");
    first.wrapper.unmount();

    const restored = await mountWorkout();
    expect(cardTitles(restored.wrapper)).toEqual(["Overview", "Ride curves"]);
    expect(restored.wrapper.findComponent(CompactRideCurves).exists()).toBe(true);
  });

  it("cancels a pending expansion scroll when switching views", async () => {
    const { wrapper } = await mountExpansion();
    await panelItem(wrapper, "Map").trigger("click");
    await flushPromises();
    const inner = wrapper.get("#card-overview > .inner").element;

    await selectView(wrapper, "Compact");
    fireOverviewTransition(inner, "transitionend");
    await flushPromises();

    expect(scrollIntoView).not.toHaveBeenCalled();
  });

  it("keeps Overview statistics identical to Cards", async () => {
    const { wrapper } = await mountWorkout();
    const cardsHtml = card(wrapper, "Overview").getComponent(RideOverviewStats).html();

    await selectView(wrapper, "Compact");
    const compact = card(wrapper, "Overview").getComponent(RideOverviewStats);
    expect(compact.html()).toBe(cardsHtml);
    expect(compact.find(".compact-stats").exists()).toBe(false);
  });

  it("persists both Compact See more sections, closed by default", async () => {
    storeCompact();
    const first = await mountWorkout();
    expect(first.wrapper.find("#block-overview-map").exists()).toBe(false);
    expect(first.wrapper.find("#block-curves-analysis").exists()).toBe(false);

    await card(first.wrapper, "Overview").get(".more").trigger("click");
    await first.wrapper.get("#card-curves > .more").trigger("click");
    const stored = JSON.parse(localStorage.getItem(COMPACT_RIDE_STORAGE_KEY)!);
    expect(stored.overviewOpen).toBe(true);
    expect(stored.curvesOpen).toBe(true);
    first.wrapper.unmount();

    const restored = await mountWorkout();
    expect(restored.wrapper.find("#block-overview-map").exists()).toBe(true);
    expect(restored.wrapper.find("#block-overview-elevation").exists()).toBe(false);
    expect(restored.wrapper.find("#block-curves-analysis").exists()).toBe(true);
  });

  it("keeps embedded views in Cards with no View switch when Compact is stored", async () => {
    storeCompact();
    const embedded = await mountWorkout({ embedded: true });
    expect(cardTitles(embedded.wrapper)).toEqual([
      "Overview",
      "Power",
      "Heart rate",
      "Cadence",
      "Laps",
    ]);
    expect(embedded.wrapper.find(".ride-view-switch").exists()).toBe(false);
    expect(embedded.wrapper.findComponent(CompactRideCurves).exists()).toBe(false);

    const planned = await mountWorkout({
      embedded: true,
      embeddedInPlan: true,
      omitOverview: true,
    });
    expect(cardTitles(planned.wrapper)).toEqual(["Power", "Heart rate", "Cadence", "Laps"]);
    expect(planned.wrapper.find(".ride-view-switch").exists()).toBe(false);
    expect(planned.wrapper.findComponent(CompactRideCurves).exists()).toBe(false);
  });

  it("keeps hidden curves listed and greyed while removing charts and table rows", async () => {
    storeCompact();
    const { wrapper } = await mountWorkout();
    const compact = wrapper.getComponent(CompactRideCurves);
    expect(compact.findAllComponents(MetricChart)).toHaveLength(4);

    await panelItem(wrapper, "Power").trigger("click");
    expect(panelItem(wrapper, "Power").attributes("aria-pressed")).toBe("false");
    expect(panelItem(wrapper, "Power").classes()).toContain("off");
    expect(panelItem(wrapper, "Power").get(".toggle-state").classes()).toContain("fa-eye-slash");
    expect(compact.findAllComponents(MetricChart)).toHaveLength(3);
    expect(
      compact.findAllComponents(MetricChart).some((chart) => chart.props("title") === "Power")
    ).toBe(false);

    await wrapper.get("#card-curves > .more").trigger("click");
    expect(wrapper.find('[data-summary-curve="power"]').exists()).toBe(false);
    expect(panelItem(wrapper, "Power").exists()).toBe(true);

    for (const label of ["Elevation", "Heart rate", "Cadence"]) {
      await panelItem(wrapper, label).trigger("click");
    }
    expect(compact.findAllComponents(MetricChart)).toHaveLength(0);
    expect(wrapper.findAll("[data-summary-curve]")).toHaveLength(0);
    expect(compact.text()).toContain("All curves are hidden. Turn one on in the left menu.");
    expect(wrapper.findAll(".panel-item.toggle")).toHaveLength(4);
  });

  it("shows a no-data state instead of the all-hidden message for zero-metric rides", async () => {
    storeCompact({ curvesOpen: true });
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      points: track.points.map((point) => ({
        ...point,
        alt: null,
        power: null,
        hr: null,
        cadence: null,
      })),
      available_metrics: [],
    });
    const { wrapper } = await mountWorkout();
    const compact = wrapper.getComponent(CompactRideCurves);

    expect(compact.props("curves")).toEqual([]);
    expect(compact.text()).toContain("No curve data for this activity.");
    expect(compact.text()).not.toContain("All curves are hidden");
    expect(compact.find(".more").exists()).toBe(false);
    expect(wrapper.find("#block-curves-analysis").exists()).toBe(false);
    expect(wrapper.findAll(".panel-item.toggle")).toHaveLength(0);
    expect(panelItem(wrapper, "Ride curves").attributes("disabled")).toBeDefined();
    expect(panelItem(wrapper, "Laps analysis").attributes("disabled")).toBeDefined();
  });

  it("shows only curves with ride data in Compact and Contents", async () => {
    storeCompact();
    vi.mocked(api.track).mockResolvedValue({
      ...track,
      points: track.points.map((point) => ({ ...point, alt: null, cadence: null })),
      available_metrics: ["power", "hr"],
    });
    const { wrapper } = await mountWorkout();
    const compact = wrapper.getComponent(CompactRideCurves);

    expect(compact.props("curves").map((curve: { key: string }) => curve.key)).toEqual([
      "power",
      "hr",
    ]);
    expect(compact.findAllComponents(MetricChart)).toHaveLength(2);
    const toggles = wrapper.findAll(".panel-item.toggle").map((item) => item.text());
    expect(toggles).toEqual(["Power", "Heart rate"]);
  });

  it("opens Map and Laps analysis from Contents and disables a missing Block layout", async () => {
    storeCompact();
    const { wrapper } = await mountWorkout();
    expect(panelItem(wrapper, "Block layout").attributes("disabled")).toBeDefined();
    expect(wrapper.find("#block-overview-map").exists()).toBe(false);
    expect(wrapper.find("#block-curves-analysis").exists()).toBe(false);

    await panelItem(wrapper, "Map").trigger("click");
    await flushPromises();
    expect(wrapper.find("#block-overview-map").exists()).toBe(true);
    expect(card(wrapper, "Overview").get(".more").attributes("aria-expanded")).toBe("true");

    await panelItem(wrapper, "Laps analysis").trigger("click");
    await flushPromises();
    expect(wrapper.find("#block-curves-analysis").exists()).toBe(true);
    expect(wrapper.get("#card-curves > .more").attributes("aria-expanded")).toBe("true");
    expect(panelItem(wrapper, "Block layout").isVisible()).toBe(true);
    expect(panelItem(wrapper, "Map").isVisible()).toBe(true);
    expect(scrollIntoView).toHaveBeenCalledTimes(2);
  });

  it("commits a shared brush to every curve and RouteMap on drop", async () => {
    storeCompact();
    const points = track.points.map((point, index) => ({
      ...point,
      lat: 46 + index * 0.01,
      lng: 8 + index * 0.01,
    }));
    vi.mocked(api.track).mockResolvedValue({ ...track, points, has_gps: true });
    const { wrapper } = await mountWorkout({ stubs: { RouteMap: true } });
    await card(wrapper, "Overview").get(".more").trigger("click");
    const map = wrapper.getComponent(RouteMap);
    const compact = wrapper.getComponent(CompactRideCurves);
    stubCompactOverlay(wrapper);

    await compact.findAll(".plot")[0].trigger("pointerdown", {
      button: 0,
      clientX: 50,
      clientY: 50,
      pointerId: 1,
    });
    window.dispatchEvent(
      new PointerEvent("pointermove", { clientX: 150, clientY: 50, pointerId: 1 })
    );
    await wrapper.vm.$nextTick();
    expect(compact.findAll(".brush-band")).toHaveLength(4);
    expect(map.props("selectedRange")).toBeNull();

    window.dispatchEvent(
      new PointerEvent("pointerup", { clientX: 150, clientY: 50, pointerId: 1 })
    );
    await wrapper.vm.$nextTick();
    const expected = { start: 900, end: 2700 };
    compact
      .findAllComponents(MetricChart)
      .forEach((chart) => expect(chart.props("range")).toEqual(expected));
    expect(map.props("selectedRange")).toEqual(expected);
  });

  it("updates RouteMap only when a range is committed", async () => {
    storeCompact();
    const points = track.points.map((point, index) => ({
      ...point,
      lat: 46 + index * 0.01,
      lng: 8 + index * 0.01,
    }));
    vi.mocked(api.track).mockResolvedValue({ ...track, points, has_gps: true });
    const { wrapper } = await mountWorkout({ stubs: { RouteMap: true } });
    await card(wrapper, "Overview").get(".more").trigger("click");
    const map = wrapper.getComponent(RouteMap);
    const compact = wrapper.getComponent(CompactRideCurves);
    const range = { start: 0, end: 900 };

    compact.vm.$emit("update:range", range);
    await wrapper.vm.$nextTick();
    expect(map.props("selectedRange")).toBeNull();
    compact.vm.$emit("commit:range", range);
    await wrapper.vm.$nextTick();
    expect(map.props("selectedRange")).toEqual(range);
    compact.vm.$emit("commit:range", null);
    await wrapper.vm.$nextTick();
    expect(map.props("selectedRange")).toBeNull();
  });

  it("shares lap selection and hover with every curve and the RouteMap", async () => {
    storeCompact();
    const points = track.points.map((point, index) => ({
      ...point,
      lat: 46 + index * 0.01,
      lng: 8 + index * 0.01,
    }));
    vi.mocked(api.track).mockResolvedValue({ ...track, points, has_gps: true });
    const { wrapper } = await mountWorkout({ stubs: { RouteMap: true } });
    await card(wrapper, "Overview").get(".more").trigger("click");
    await wrapper.get("#card-curves > .more").trigger("click");
    const map = wrapper.getComponent(RouteMap);

    await wrapper.get("#card-curves .seg").trigger("click");
    const charts = wrapper.getComponent(CompactRideCurves).findAllComponents(MetricChart);
    expect(charts.map((chart) => chart.props("range"))).toEqual([
      { start: 0, end: 1800 },
      { start: 0, end: 1800 },
      { start: 0, end: 1800 },
      { start: 0, end: 1800 },
    ]);
    expect(map.props("selectedRange")).toEqual({ start: 0, end: 1800 });

    charts[1].vm.$emit("hover", 1800);
    await wrapper.vm.$nextTick();
    expect(map.props("cursorPoint")).toEqual(points[1]);
    expect(charts.every((chart) => chart.props("hoverTime") === 1800)).toBe(true);

    await wrapper.get('[aria-label="Clear lap selection"]').trigger("click");
    expect(map.props("selectedRange")).toBeNull();
    expect(
      wrapper
        .getComponent(CompactRideCurves)
        .findAllComponents(MetricChart)
        .every((chart) => chart.props("range") === null)
    ).toBe(true);
  });

  it("keeps the mobile drawer open for curve toggles and labels the View switch", async () => {
    const media = vi.spyOn(window, "matchMedia").mockImplementation(
      (query: string) =>
        ({
          matches: true,
          media: query,
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
        }) as unknown as MediaQueryList
    );
    storeCompact();
    const { wrapper } = await mountWorkout();
    await wrapper.get(".workspace-bar .panel-toggle").trigger("click");
    expect(wrapper.find(".workspace-panel.drawer").exists()).toBe(true);
    expect(wrapper.get(".ride-view-switch").text()).toContain("Cards");
    expect(wrapper.get(".ride-view-switch").text()).toContain("Compact");

    await panelItem(wrapper, "Power").trigger("click");
    expect(wrapper.find(".workspace-panel.drawer").exists()).toBe(true);
    expect(panelItem(wrapper, "Power").attributes("aria-pressed")).toBe("false");
    media.mockRestore();
  });

  it("keeps the View switch and curve toggles usable and labelled on the icon rail", async () => {
    storeCompact();
    const { wrapper } = await mountWorkout();
    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");

    expect(wrapper.find('[aria-label="Cards view"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Compact view"]').exists()).toBe(true);
    const power = wrapper.get('.panel-item.toggle[aria-label="Power"]');
    expect(power.attributes("aria-pressed")).toBe("true");
    expect(power.attributes("title")).toBe("Hide Power");
    await power.trigger("click");
    expect(power.attributes("aria-label")).toBe("Power");
    expect(power.attributes("aria-pressed")).toBe("false");
    expect(power.attributes("title")).toBe("Show Power");
  });

  it("waits for the track before mounting Compact curves and defaults to Distance", async () => {
    storeCompact();
    const pending = deferred<Track>();
    vi.mocked(api.track).mockReturnValue(pending.promise);
    const { wrapper } = await mountWorkout();

    expect(wrapper.findComponent(CompactRideCurves).exists()).toBe(false);
    expect(wrapper.text()).toContain("Loading ride curves…");
    pending.resolve(track);
    await flushPromises();

    const compact = wrapper.getComponent(CompactRideCurves);
    expect(
      compact.findAllComponents(MetricChart).every((chart) => chart.props("xDomain") === "distance")
    ).toBe(true);
  });

  it("resets shared zoom when switching views", async () => {
    storeCompact();
    const { wrapper } = await mountWorkout();
    const compact = wrapper.getComponent(CompactRideCurves);
    compact.findComponent(MetricChart).vm.$emit("update:range", { start: 0, end: 1800 });
    await wrapper.vm.$nextTick();
    await wrapper.get('button[aria-label="Zoom interval"]').trigger("click");
    expect(
      compact.findAllComponents(MetricChart).every((chart) => chart.props("zoomRange") !== null)
    ).toBe(true);

    await selectView(wrapper, "Cards");
    expect(wrapper.findComponent(CompactRideCurves).exists()).toBe(false);
    await selectView(wrapper, "Compact");
    const restored = wrapper.getComponent(CompactRideCurves);
    expect(
      restored.findAllComponents(MetricChart).every((chart) => chart.props("zoomRange") === null)
    ).toBe(true);
    expect(
      restored.findAllComponents(MetricChart).every((chart) => chart.props("range") === null)
    ).toBe(true);
  });

  it("resets Compact lap, smoothing, and axis state when switching workouts", async () => {
    storeCompact();
    const { wrapper } = await mountWorkout();
    await wrapper.get('[aria-label="Ride curves smoothing"]').findAll("button")[1].trigger("click");
    await wrapper
      .findComponent(CompactRideCurves)
      .findComponent(ChartAxisToggle)
      .findAll("button")
      .find((button) => button.text() === "Time")!
      .trigger("click");
    await wrapper.get("#card-curves > .more").trigger("click");
    await wrapper.get("#card-curves .seg").trigger("click");

    await wrapper.setProps({ workoutId: "8" });
    await flushPromises();
    const compact = wrapper.getComponent(CompactRideCurves);
    const charts = compact.findAllComponents(MetricChart);
    expect(charts.every((chart) => chart.props("xDomain") === "distance")).toBe(true);
    expect(charts.every((chart) => chart.props("range") === null)).toBe(true);
    expect(
      compact
        .get('[aria-label="Ride curves smoothing"]')
        .findAll("button")[0]
        .attributes("aria-pressed")
    ).toBe("true");
    expect(compact.find(".range-badge").exists()).toBe(false);
  });

  it("falls back to Cards for invalid stored state", async () => {
    localStorage.setItem(COMPACT_RIDE_STORAGE_KEY, "not json");
    const { wrapper } = await mountWorkout();
    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
    expect(wrapper.findComponent(CompactRideCurves).exists()).toBe(false);
  });
});

describe("WorkoutView breadcrumb", () => {
  it("publishes the athlete link and the title only", async () => {
    const { crumb } = useBreadcrumb();
    const { wrapper } = await mountWorkout();

    expect(crumb.value?.athlete?.athleteId).toBe("a1");
    expect(crumb.value?.current).toBe("Sweet spot 7");
    expect(crumb.value?.tab).toBeUndefined();
    expect(crumb.value?.block).toBeUndefined();

    wrapper.unmount();
    expect(crumb.value).toBeNull();
  });

  it("leaves the host breadcrumb untouched when embedded, including on unmount", async () => {
    const { crumb } = useBreadcrumb();
    setCrumb({ current: "Planned session" });

    const { wrapper } = await mountWorkout({ embedded: true });
    expect(crumb.value).toEqual({ current: "Planned session" });

    wrapper.unmount();
    expect(crumb.value).toEqual({ current: "Planned session" });
  });
});
