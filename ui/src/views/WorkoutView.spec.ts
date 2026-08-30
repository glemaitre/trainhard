import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  api: {
    workout: vi.fn(),
    patchWorkout: vi.fn(),
    workoutTemplates: vi.fn(),
    athlete: vi.fn(),
    effectiveThresholds: vi.fn(),
    track: vi.fn(),
    ridePowerCurve: vi.fn(),
    athletePowerCurve: vi.fn(),
    athleteHrCurve: vi.fn(),
  },
}));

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
  type AthletePowerCurve,
  type Lap,
  type RidePowerCurve,
  type Track,
  type WorkoutDetail,
} from "../lib/api";
import { clearCrumb, setCrumb, useBreadcrumb } from "../composables/useBreadcrumb";
import CombinedChart from "../components/CombinedChart.vue";
import MetricChart from "../components/MetricChart.vue";
import MetricDistribution from "../components/MetricDistribution.vue";
import PowerZoneDistributionTable from "../components/PowerZoneDistributionTable.vue";
import WorkoutMeanMaxChart from "../components/WorkoutMeanMaxChart.vue";
import WorkoutView from "./WorkoutView.vue";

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

function workoutDetail(workoutId: number): WorkoutDetail {
  return {
    workout_id: workoutId,
    athlete_id: "a1",
    athlete_name: "Ada Lovelace",
    workout_day: "2026-03-12",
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

function athleteWithZones(): AthleteDetail {
  return {
    athlete_id: "a1",
    tp_athlete_id: null,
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
    thresholds_updated_at: null,
  };
}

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
  options: { embedded?: boolean; embeddedInPlan?: boolean; workoutId?: string } = {}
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
    },
    global: { plugins: [router] },
  });
  await flushPromises();
  return { wrapper, router };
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

function clickPowerView(wrapper: VueWrapper, label: string) {
  const button = card(wrapper, "Power")
    .findAll(".segmented-btn")
    .find((candidate) => candidate.text() === label);
  return button!.trigger("click");
}

function panelItem(wrapper: VueWrapper, label: string) {
  return wrapper.findAll(".panel-item").find((candidate) => candidate.text() === label)!;
}

let scrollIntoView: ReturnType<typeof vi.fn>;

beforeEach(() => {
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
    })
  );
  vi.mocked(api.workoutTemplates).mockResolvedValue([
    {
      id: "endurance-id",
      template_id: "endurance-id",
      name: "Long ride",
      group: "endurance",
      category: "Endurance",
      environment: "unspecified",
      description: "Aerobic",
      default_duration_s: 3600,
      default_distance_m: 30000,
      block_layout: {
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
      },
      archived_at: null,
      created_at: "2026-08-01T00:00:00Z",
      updated_at: "2026-08-01T00:00:00Z",
      segments: [],
      duration_h: 1,
      intensity_factor: 0.7,
      tss: 49,
    },
  ]);
  vi.mocked(api.athlete).mockRejectedValue(new Error("no athlete"));
  vi.mocked(api.effectiveThresholds).mockResolvedValue({
    ftp: null,
    map: null,
    hr_max: null,
  });
  vi.mocked(api.track).mockResolvedValue(track);
  vi.mocked(api.ridePowerCurve).mockResolvedValue(ridePowerCurve);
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
  vi.clearAllMocks();
  clearCrumb();
});

describe("WorkoutView", () => {
  it("stacks overview, power, heart rate, cadence and laps", async () => {
    const { wrapper } = await mountWorkout();

    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 7");
    expect(card(wrapper, "Laps").find(".lap-embedded").exists()).toBe(true);
  });

  it("wraps the cards in the workspace shell and links to them from the panel", async () => {
    const { wrapper } = await mountWorkout();

    expect(wrapper.find(".workspace").exists()).toBe(true);
    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Overview",
      "Block layout",
      "Map",
      "Measurements",
      "Power",
      "Heart rate",
      "Cadence",
      "Laps",
    ]);

    await panelItem(wrapper, "Power").trigger("click");

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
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
    expect(disabled).toEqual(["Block layout", "Power", "Heart rate", "Cadence", "Laps"]);
  });

  it("drops the workspace shell and the title block when embedded", async () => {
    const { wrapper } = await mountWorkout({ embedded: true });

    expect(wrapper.find(".workspace").exists()).toBe(false);
    expect(wrapper.find(".panel-item").exists()).toBe(false);
    expect(wrapper.find(".bar-heading").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Sweet spot 7");
    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Cadence", "Laps"]);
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
  });

  it("traces the tagged session targets over the ride and scores time in band", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
    });
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 200, source: "manual", effective_on: "2026-03-01" },
      map: null,
      hr_max: null,
    });
    const { wrapper } = await mountWorkout();
    const power = card(wrapper, "Power");

    // The 1h template is stretched over the ride, so 0.9 FTP lands at 180 W.
    expect(power.findComponent(MetricChart).props("overlayYs")).toEqual([180, 180]);
    expect(power.get(".overlay-note").text()).toBe("Long ride targets · 50% in band");
  });

  it("keeps the tagged session block layout behind the overview toggle, above the map", async () => {
    vi.mocked(api.workout).mockResolvedValue({
      ...workoutDetail(7),
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
    });
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find("#block-overview-layout").exists()).toBe(false);

    await overview.find(".more").trigger("click");

    expect(overview.findAll("h2").map((heading) => heading.text())).toEqual([
      "Block layout",
      "Map",
      "Measurements",
    ]);
    expect(overview.get("#block-overview-layout .step-card .title-text").text()).toContain(
      "Z3 · Tempo"
    );
    expect(overview.find('.step-card [aria-label^="Edit "]').exists()).toBe(false);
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

  it("keeps the map and the charts behind the overview toggle", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".map-block").exists()).toBe(false);
    expect(overview.find(".section-heading").exists()).toBe(false);

    await overview.find(".more").trigger("click");

    expect(overview.find(".map-block").exists()).toBe(true);
    expect(overview.findComponent(CombinedChart).exists()).toBe(true);
    expect(overview.get('[role="separator"]').attributes("aria-label")).toBe(
      "Resize measurements height"
    );
    expect(overview.findAll("h2").map((heading) => heading.text())).toEqual([
      "Map",
      "Measurements",
    ]);
    expect(overview.get("[data-dropdown-trigger]").text()).toContain("Measurements");
    expect(overview.text()).not.toContain("Click a legend entry");
    expect(overview.text()).not.toContain("Single chart");
    expect(overview.text()).not.toContain("Multiple charts");
    expect(overview.text()).not.toContain("Uniform bins");
  });

  it("shows the ride curve as the main content of each metric card", async () => {
    const { wrapper } = await mountWorkout();

    expect(card(wrapper, "Power").findComponent(MetricChart).props("ys")).toEqual([180, 220, 200]);
    expect(card(wrapper, "Heart rate").findComponent(MetricChart).props("ys")).toEqual([
      120, 145, 135,
    ]);
    expect(card(wrapper, "Cadence").findComponent(MetricChart).props("ys")).toEqual([80, 88, 84]);
    expect(
      ["Power", "Heart rate", "Cadence"].map((title) => card(wrapper, title).find(".more").exists())
    ).toEqual([false, false, false]);
    expect(
      ["Power", "Heart rate", "Cadence"].map((title) =>
        card(wrapper, title).get('[role="separator"]').attributes("aria-label")
      )
    ).toEqual([
      "Resize power curve height",
      "Resize heart-rate curve height",
      "Resize cadence curve height",
    ]);
    expect(card(wrapper, "Cadence").text()).not.toContain("Mean max");
  });

  it("puts the ride-curve legend on each distribution pane", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: { value: 320, source: "manual", effective_on: "2026-02-01" },
      hr_max: { value: 188, source: "observed", effective_on: "2026-02-05" },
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

  it("keeps independent ranges across card views and filters distributions", async () => {
    vi.mocked(api.athlete).mockResolvedValue(athleteWithZones());
    vi.mocked(api.effectiveThresholds).mockResolvedValue({
      ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
      map: { value: 320, source: "manual", effective_on: "2026-02-01" },
      hr_max: { value: 188, source: "observed", effective_on: "2026-02-05" },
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
    expect(ranged.props("ride").points[0].max_power).toBe(220);

    await power.get('button[aria-label="Clear Power range"]').trigger("click");

    expect(power.find(".range-badge").exists()).toBe(false);
    expect(power.findComponent(WorkoutMeanMaxChart).props("ride")).toEqual(ridePowerCurve);
  });

  it("loads comparison curves and gives the power and heart-rate plots a profile legend", async () => {
    const { wrapper } = await mountWorkout();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7);
    expect(api.athletePowerCurve).toHaveBeenCalledTimes(1);
    expect(api.athletePowerCurve).toHaveBeenCalledWith("a1", { period: "3m" });

    const power = card(wrapper, "Power");
    expect(power.find("#power-panel-ride").exists()).toBe(true);

    await clickPowerView(wrapper, "Mean max");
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
    expect(heartRate.get("[data-dropdown-trigger]").text()).toContain("Mean Max Heart Rate");
    expect(heartRate.get('[role="separator"]').attributes("aria-label")).toBe(
      "Resize mean max heart-rate height"
    );

    await clickPowerView(wrapper, "Distribution");
    expect(power.find("#power-panel-meanmax").exists()).toBe(false);
    expect(power.find("#power-panel-distribution").text()).toContain("No MAP history");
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
    expect(api.ridePowerCurve).toHaveBeenLastCalledWith(8);
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 8");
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
