import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/api", () => ({
  api: {
    plannedWorkout: vi.fn(),
    patchPlannedWorkout: vi.fn(),
    workoutTemplates: vi.fn(),
    workout: vi.fn(),
    patchWorkout: vi.fn(),
    track: vi.fn(),
    athlete: vi.fn(),
    athletePmc: vi.fn(),
    effectiveThresholds: vi.fn(),
    recoveryDays: vi.fn(),
  },
}));

vi.mock("../../composables/usePowerUnit", async () => {
  const { ref } = await import("vue");
  const perKg = ref(false);
  return { usePowerUnit: () => ({ perKg }) };
});

import {
  api,
  type AthleteDetail,
  type AthletePmc,
  type PlannedWorkout,
  type WorkoutDetail,
  type WorkoutTemplate,
} from "../../lib/api";
import MetricHint from "../../components/MetricHint.vue";
import PlannedWorkoutEditor from "../../components/PlannedWorkoutEditor.vue";
import RideOverviewStats from "../../components/RideOverviewStats.vue";
import PowerUnitToggle from "../../components/PowerUnitToggle.vue";
import WorkspaceStatsPane from "../../components/WorkspaceStatsPane.vue";
import PlannedRouteCard from "../../components/PlannedRouteCard.vue";
import type { PlannedRoute } from "../../lib/plannedRoute";
import { todayIso } from "../../lib/timeWindow";
import { usePowerUnit } from "../../composables/usePowerUnit";
import PlannedSessionDetail from "./PlannedSessionDetail.vue";
import { COMPACT_RIDE_STORAGE_KEY } from "../useCompactRide";

function completedRide(overrides: Partial<WorkoutDetail> = {}): WorkoutDetail {
  return {
    workout_id: 44,
    athlete_id: "a1",
    athlete_name: "Ada",
    workout_day: "2026-08-23",
    weight_kg: 50,
    title: "Sweet spot",
    description: "What happened on the bike.",
    sport: "cycling",
    completed: true,
    coach_comments: null,
    athlete_comments: null,
    template_id: null,
    template_name: null,
    template_group: null,
    planned_workout_id: 9,
    block_layout: null,
    block_layout_overridden: false,
    total_time_planned_h: null,
    distance_planned_m: null,
    tss_planned: null,
    if_planned: null,
    total_time_actual_h: 1,
    distance_actual_m: 30000,
    tss_actual: 72,
    if_actual: 0.78,
    avg_hr: 140,
    max_hr: 170,
    avg_power: 200,
    max_power: 400,
    normalized_power: 210,
    avg_cadence: 85,
    elevation_gain_m: 280,
    energy_kj: 650,
    ride: {
      sport: "cycling",
      sub_sport: null,
      start_time: "2026-08-23T07:00:00Z",
      total_elapsed_time_s: 3600,
      total_distance_m: 30000,
      avg_speed_mps: 8,
      max_speed_mps: 12,
      avg_heart_rate: 140,
      max_heart_rate: 170,
      avg_power: 200,
      max_power: 400,
      normalized_power: 210,
      avg_cadence: 85,
      total_ascent_m: 280,
      total_descent_m: 280,
      total_calories_kcal: 680,
      training_stress_score: 72,
      intensity_factor: 0.78,
      laps: [],
    },
    ...overrides,
  };
}

const planned: PlannedWorkout = {
  id: 9,
  athlete_id: "a1",
  planned_day: "2026-08-23",
  template_id: null,
  completed_workout_id: null,
  estimated_tss: 80,
  estimated_duration_h: 1.5,
  estimated_distance_m: 40000,
  estimated_if: 0.8,
  ftp_used: null,
  map_used: null,
  notes: "Keep **it** steady.",
  created_at: "2026-08-01T00:00:00Z",
  template_name: null,
  template_category: null,
  template_group: null,
  snapshot_name: "Sweet spot",
  snapshot_source_block_layout: null,
  snapshot_block_layout: null,
  snapshot_metadata: null,
  planned_route: null,
};

const athlete: AthleteDetail = {
  athlete_id: "a1",
  tp_athlete_id: null,
  tp_connected_by: null,
  first_name: "Ada",
  last_name: "Lovelace",
  email: null,
  workout_count: 1,
  settings: null,
  settings_synced_at: null,
  last_workout_synced_at: null,
  ftp_watts: 250,
  map_watts: 320,
  ftp_source: null,
  map_source: null,
  hr_max_bpm: 188,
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

const plannedRoute: PlannedRoute = {
  version: 1,
  waypoints: [
    { lat: 46.8, lng: 8.2 },
    { lat: 46.9, lng: 8.3 },
  ],
  points: [
    { lat: 46.8, lng: 8.2, distance_m: 0, elevation_m: 500 },
    { lat: 46.9, lng: 8.3, distance_m: 15000, elevation_m: 650 },
  ],
  distance_m: 15000,
  ascent_m: 150,
  descent_m: 0,
};

const catalog: WorkoutTemplate[] = [
  {
    id: "endurance-id",
    template_id: "endurance-id",
    name: "Long ride",
    group: "endurance",
    category: "Endurance",
    environment: "unspecified",
    description: "",
    default_duration_s: 3600,
    default_distance_m: 30000,
    block_layout: {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.65 },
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
  {
    id: "vo2-id",
    template_id: "vo2-id",
    name: "VO2 set",
    group: "power_interval",
    category: "Power interval",
    environment: "unspecified",
    description: "",
    default_duration_s: 1800,
    default_distance_m: null,
    block_layout: {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 180 },
          power: { basis: "ftp", value: 1.15 },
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
    duration_h: 0.5,
    intensity_factor: 1.05,
    tss: 70,
  },
];

const wrappers: ReturnType<typeof mount>[] = [];

async function mountDetail(options: { embedded?: boolean; stubs?: Record<string, unknown> } = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      {
        path: "/athletes/:athleteId/planned-workouts/:plannedId",
        name: "planned-session",
        component: { template: "<div />" },
      },
    ],
  });
  await router.push("/athletes/a1/planned-workouts/9");
  await router.isReady();
  const wrapper = mount(PlannedSessionDetail, {
    props: { athleteId: "a1", plannedId: 9, embedded: options.embedded },
    global: {
      plugins: [router],
      stubs: { WorkoutView: true, RouteMap: true, ...options.stubs },
    },
  });
  wrappers.push(wrapper);
  await flushPromises();
  return { wrapper, router };
}

function panelItem(wrapper: VueWrapper, label: string) {
  return wrapper.findAll(".panel-item").find((candidate) => candidate.text() === label)!;
}

beforeEach(() => {
  localStorage.clear();
  usePowerUnit().perKg.value = false;
  Element.prototype.scrollIntoView = vi.fn();
  vi.mocked(api.plannedWorkout).mockResolvedValue(planned);
  vi.mocked(api.patchPlannedWorkout).mockResolvedValue(planned);
  vi.mocked(api.workoutTemplates).mockResolvedValue(catalog);
  vi.mocked(api.workout).mockResolvedValue(completedRide());
  vi.mocked(api.patchWorkout).mockResolvedValue(completedRide());
  vi.mocked(api.athlete).mockResolvedValue(athlete);
  vi.mocked(api.athletePmc).mockResolvedValue(athletePmc);
  vi.mocked(api.recoveryDays).mockResolvedValue([]);
  vi.mocked(api.effectiveThresholds).mockResolvedValue({
    ftp: { value: 250, source: "manual", effective_on: "2026-02-01" },
    map: { value: 320, source: "estimate", effective_on: "2026-02-01" },
    hr_max: { value: 188, source: "observed", effective_on: "2026-02-05" },
    weight_kg: { value: 72.4, source: "manual", effective_on: "2026-02-05" },
  });
  vi.mocked(api.track).mockResolvedValue({
    points: [],
    laps: [],
    bounds: null,
    has_gps: false,
    available_metrics: ["power", "hr"],
  } as never);
});

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
  localStorage.clear();
  vi.clearAllMocks();
});

describe("PlannedSessionDetail", () => {
  it("keeps its completed ride embedded with no Compact view switch", async () => {
    localStorage.setItem(COMPACT_RIDE_STORAGE_KEY, JSON.stringify({ view: "compact" }));
    vi.mocked(api.plannedWorkout).mockResolvedValue({ ...planned, completed_workout_id: 44 });
    const { wrapper } = await mountDetail();
    const workout = wrapper.findComponent({ name: "WorkoutView" });

    expect(workout.exists()).toBe(true);
    expect(workout.props("embedded")).toBe(true);
    expect(wrapper.find(".ride-view-switch").exists()).toBe(false);
    expect(wrapper.find(".panel-view").exists()).toBe(false);
  });

  it("toggles planning units without dirtying or saving the planned workout", async () => {
    const { wrapper } = await mountDetail();
    const editor = wrapper.getComponent(PlannedWorkoutEditor);
    const dirtyEvents = wrapper.emitted("update:dirty")?.length ?? 0;

    await wrapper.getComponent(PowerUnitToggle).findAll("button")[1].trigger("click");
    await flushPromises();

    expect(usePowerUnit().perKg.value).toBe(true);
    expect(editor.props("perKg")).toBe(true);
    expect(editor.props("weightKg")).toBe(72.4);
    expect(wrapper.getComponent(WorkspaceStatsPane).props("perKg")).toBe(true);
    expect(wrapper.getComponent(WorkspaceStatsPane).props("weightKg")).toBe(72.4);
    expect(wrapper.emitted("update:dirty")?.length).toBe(dirtyEvents);
    expect(wrapper.emitted("update:dirty")?.at(-1)).toEqual([false]);
    expect(api.patchPlannedWorkout).not.toHaveBeenCalled();
  });

  it("uses completed-ride weight separately from planning weight", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({ ...planned, completed_workout_id: 44 });
    usePowerUnit().perKg.value = true;
    const { wrapper } = await mountDetail();

    const stats = wrapper.getComponent(RideOverviewStats);
    expect(stats.props("perKg")).toBe(true);
    expect(stats.props("weightKg")).toBe(50);
    expect(stats.text()).toContain("4.00 W/kg");
  });

  it("shows the plan estimates and notes", async () => {
    const { wrapper } = await mountDetail();

    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.text()).toContain("40.0 km");
    expect(wrapper.text()).toContain("1h30");
    expect(wrapper.text()).toContain("80");
    expect(wrapper.find('[aria-label="TSS definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="IF definition"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("Keep it steady.");
    expect(wrapper.get(".description .prose").html()).toContain("<strong>it</strong>");
    expect(wrapper.findComponent({ name: "WorkoutView" }).exists()).toBe(false);
    expect(wrapper.findComponent(PlannedRouteCard).exists()).toBe(true);
    expect(wrapper.find('[aria-label="Edit route"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Undo route change"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Workout"] .title-section').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save"]').exists()).toBe(false);
  });

  it("wraps the page in the workspace shell", async () => {
    const { wrapper } = await mountDetail();

    expect(wrapper.get(".bar-title").text()).toContain("Sweet spot");
    expect(wrapper.find(".heading-title").exists()).toBe(true);
    expect(wrapper.find('[aria-label="Edit title"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save"]').exists()).toBe(false);
    expect(wrapper.get(".bar-detail .date-trigger").text()).toBe("Sun, Aug 23, 2026");
    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Overview",
      "Block layout",
      "Route",
    ]);
    expect(panelItem(wrapper, "Block layout").attributes("disabled")).toBeDefined();
  });

  it("shows the athlete key stats in the workspace panel", async () => {
    const { wrapper } = await mountDetail();

    const stats = wrapper.get(".pane.stats");
    expect(stats.get(".pane-title").text()).toBe("Key stats");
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
      "320 W",
      "250 W",
      "188 bpm",
      "72.4 kg",
      "48.4",
      "55.1",
      "-6.7",
    ]);
  });

  it("dates the key stats from the thresholds in force today", async () => {
    const { wrapper } = await mountDetail();

    expect(api.effectiveThresholds).toHaveBeenCalledWith("a1", todayIso());
    const notes = wrapper
      .findComponent(WorkspaceStatsPane)
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));
    expect(notes).toEqual([
      "Set on Feb 1, 2026",
      "Set on Feb 1, 2026",
      "Set on Feb 5, 2026",
      "Set on Feb 5, 2026",
      "As of Jan 1, 2020",
      "As of Jan 1, 2020",
      "As of Jan 1, 2020",
    ]);
  });

  it("skips the key stats pane and its fetches when embedded", async () => {
    const { wrapper } = await mountDetail({ embedded: true });

    expect(wrapper.find(".pane.stats").exists()).toBe(false);
    expect(api.athlete).not.toHaveBeenCalled();
    expect(api.athletePmc).not.toHaveBeenCalled();
    expect(api.effectiveThresholds).not.toHaveBeenCalled();
    expect(api.recoveryDays).not.toHaveBeenCalled();
  });

  it("keeps Save off the workspace bar and the Overview card", async () => {
    const { wrapper } = await mountDetail();

    expect(wrapper.find(".bar-action").exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Discard changes"]').exists()).toBe(false);
  });

  it("changes and saves the planned day from the workspace header", async () => {
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...planned,
      planned_day: "2026-09-01",
    });
    const { wrapper } = await mountDetail();

    const field = wrapper.get(".bar-detail .date-field");
    await field.setValue("2026-09-01");
    await field.trigger("change");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({ planned_day: "2026-09-01" })
    );
    expect(wrapper.get(".bar-detail .date-trigger").text()).toBe("Tue, Sep 1, 2026");
    expect(wrapper.emitted("changed")?.[0]?.[0]).toEqual(
      expect.objectContaining({ planned_day: "2026-09-01" })
    );
  });

  it("reports the day to its host only once the session has loaded", async () => {
    const { wrapper } = await mountDetail({ embedded: true });

    expect(wrapper.emitted("update:day")).toEqual([["2026-08-23"]]);
  });

  it("goes back to the planning section", async () => {
    const { wrapper, router } = await mountDetail();

    await wrapper.get(".bar-back").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/athletes/a1?section=planning#forecasting");
  });

  it("renders bare inside the drawer", async () => {
    const { wrapper } = await mountDetail({ embedded: true });

    expect(wrapper.find(".workspace").exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit title"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save"]').exists()).toBe(false);

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find('[aria-label="Title"]').exists()).toBe(false);
    expect(wrapper.emitted("update:editing")?.at(-1)).toEqual([true]);
    expect(wrapper.emitted("update:title")?.at(-1)).toEqual(["Sweet spot"]);
  });

  it("adds the linked workout experience after completion", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
      snapshot_block_layout: [
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          duration_s: 60,
          power: { basis: "watts", value: 250 },
          cadence: { target: 90, min: null, max: null },
          resolved_watts: 250,
          pct_ftp: 0.8,
        },
      ],
    });
    const { wrapper } = await mountDetail({
      stubs: {
        WorkoutView: {
          name: "WorkoutView",
          props: {
            embeddedInPlan: { type: Boolean, default: false },
            omitOverview: { type: Boolean, default: false },
            blockLayoutOverlay: { type: Object, default: null },
            cadenceBlockLayoutOverlay: { type: Object, default: null },
          },
          template: '<div class="workout-stub" />',
        },
      },
    });

    expect(wrapper.text()).not.toContain("Completed activity");
    expect(wrapper.find(".workout-stub").exists()).toBe(true);
    const workoutView = wrapper.findComponent({ name: "WorkoutView" });
    expect(workoutView.props("embeddedInPlan")).toBe(true);
    expect(workoutView.props("omitOverview")).toBe(true);
    expect(workoutView.props("blockLayoutOverlay")).toEqual({ xs: [0, 60], ys: [250, 250] });
    expect(workoutView.props("cadenceBlockLayoutOverlay")).toEqual({
      xs: [0, 60],
      ys: [90, 90],
    });
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("30.00 km");
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("Moving Time");
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Endurance");
    expect(wrapper.get(".description .prose").html()).toContain("<strong>it</strong>");
    // Type and description stay editable; title and day stay frozen.
    expect(wrapper.find('[aria-label="Edit"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Title"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit title"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save"]').exists()).toBe(false);
    expect(wrapper.find(".bar-detail .date-trigger").exists()).toBe(false);
    expect(wrapper.get(".bar-detail .readonly").text()).toContain("Aug");
    expect(wrapper.findComponent(PlannedRouteCard).exists()).toBe(false);
    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Overview",
      "Map",
      "Block layout",
      "Power",
      "Laps analysis",
      "Heart rate",
      "Laps analysis",
      "Cadence",
      "Laps analysis",
      "Laps",
    ]);
  });

  it("saves a planned route and synchronizes its distance", async () => {
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...planned,
      planned_route: plannedRoute,
      estimated_distance_m: plannedRoute.distance_m,
    });
    const { wrapper } = await mountDetail();

    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", plannedRoute);
    await flushPromises();
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({
        planned_route: plannedRoute,
        distance_m: plannedRoute.distance_m,
      })
    );
  });

  it("keeps the latest route when saves overlap", async () => {
    const laterRoute: PlannedRoute = {
      ...plannedRoute,
      distance_m: 20000,
      points: [plannedRoute.points[0], { ...plannedRoute.points[1], distance_m: 20000 }],
    };
    let resolveFirst!: (value: PlannedWorkout) => void;
    vi.mocked(api.patchPlannedWorkout)
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveFirst = resolve;
          })
      )
      .mockResolvedValue({
        ...planned,
        planned_route: laterRoute,
        estimated_distance_m: laterRoute.distance_m,
      });
    const { wrapper } = await mountDetail();

    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", plannedRoute);
    await flushPromises();
    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", laterRoute);
    resolveFirst({
      ...planned,
      planned_route: plannedRoute,
      estimated_distance_m: plannedRoute.distance_m,
    });
    await flushPromises();

    expect(vi.mocked(api.patchPlannedWorkout).mock.calls.at(-1)).toEqual([
      "a1",
      9,
      expect.objectContaining({ planned_route: laterRoute }),
    ]);
  });

  it("clears route-derived distance when the route is removed", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      template_id: "endurance-id",
      planned_route: plannedRoute,
      estimated_distance_m: plannedRoute.distance_m,
    });
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...planned,
      template_id: "endurance-id",
      planned_route: null,
      estimated_distance_m: 30000,
    });
    const { wrapper } = await mountDetail();

    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", null);
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({
        planned_route: null,
        distance_m: 30000,
      })
    );
  });

  it("saves a completed session's layout onto the ride, not the plan", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
      snapshot_source_block_layout: {
        nodes: [
          {
            type: "step",
            end: { kind: "time", duration_s: 600 },
            power: { basis: "ftp", value: 0.7 },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
    });
    vi.mocked(api.workout).mockResolvedValue({
      workout_id: 44,
      block_layout: null,
      block_layout_overridden: false,
    } as never);
    vi.mocked(api.track).mockResolvedValue({
      points: [
        { t: 0, power: 180 },
        { t: 120, power: 220 },
      ].map((point) => ({
        ...point,
        d: null,
        lat: null,
        lng: null,
        alt: null,
        speed: null,
        hr: null,
        cadence: null,
        temp: null,
      })),
      laps: [],
      bounds: null,
      has_gps: false,
      available_metrics: ["power"],
    });
    const { wrapper } = await mountDetail();

    await wrapper.get('[aria-label="Workout"] .more').trigger("click");
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await flushPromises();
    await wrapper.get('.block-layout [aria-label="Add block"]').trigger("click");
    await wrapper
      .findAll(".block-layout .add-option")
      .find((option) => option.text() === "From measurement")!
      .trigger("click");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).not.toHaveBeenCalled();
    expect(api.patchWorkout).toHaveBeenCalledTimes(1);
    const body = vi.mocked(api.patchWorkout).mock.calls[0]!;
    expect(body[0]).toBe(44);
    expect(body[1].block_layout!.nodes).toHaveLength(2);
    expect(body[1].block_layout!.nodes[1]).toMatchObject({
      end: { kind: "time", duration_s: 120 },
      power: { basis: "watts", value: 200 },
      measurement_interval: { start_t: 0, end_t: 120 },
    });
  });

  it("saves matched description onto the plan", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
    });
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
      notes: "Still the prescription.",
    });
    const { wrapper } = await mountDetail();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Description"]').setValue("Still the prescription.");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith("a1", 9, {
      notes: "Still the prescription.",
    });
    expect(api.patchWorkout).not.toHaveBeenCalled();
  });

  it("saves a matched type change onto the plan and the ride layout", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      snapshot_source_block_layout: catalog[0]!.block_layout,
    });
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...planned,
      completed_workout_id: 44,
      template_id: "vo2-id",
      template_name: "VO2 set",
    });
    const { wrapper } = await mountDetail();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Power interval"]').trigger("click");
    await wrapper.get(".template").trigger("click");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({ template_id: "vo2-id" })
    );
    expect(api.patchWorkout).toHaveBeenCalledWith(
      44,
      expect.objectContaining({
        block_layout: expect.objectContaining({
          nodes: expect.any(Array),
        }),
      })
    );
  });

  it("renders the full ordered block layout snapshot", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      template_group: "power_interval",
      snapshot_name: "MAP repeats",
      ftp_used: 300,
      map_used: 400,
      snapshot_block_layout: [
        {
          type: "step",
          end: { kind: "time", duration_s: 300 },
          duration_s: 300,
          power: { basis: "map", value: 0.8 },
          cadence: { target: 100, min: null, max: null },
          resolved_watts: 320,
          pct_ftp: 1.07,
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 120 },
          duration_s: 120,
          power: { basis: "watts", value: 250 },
          cadence: null,
          resolved_watts: 250,
          pct_ftp: 0.83,
        },
      ],
    });
    const { wrapper } = await mountDetail();

    expect(wrapper.text()).toContain("MAP repeats");
    expect(wrapper.text()).toContain("Power interval");
    expect(wrapper.find(".block-layout").exists()).toBe(false);

    await wrapper.get('[aria-label="Workout"] .more').trigger("click");
    expect(wrapper.text()).toContain("80% MAP");
    expect(wrapper.text()).toContain("320 W");
    expect(wrapper.text()).toContain("100 rpm");
    expect(wrapper.text()).toContain("I4 · Threshold");
    expect(wrapper.text()).toContain("250 W");
  });

  it("opens the block layout from the side panel", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      snapshot_block_layout: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          duration_s: 3600,
          power: { basis: "ftp", value: 0.65 },
          cadence: null,
          resolved_watts: 195,
          pct_ftp: 0.65,
        },
      ],
    });
    const { wrapper } = await mountDetail();

    const layout = panelItem(wrapper, "Block layout");
    expect(layout.attributes("disabled")).toBeUndefined();
    expect(wrapper.find(".block-layout").exists()).toBe(false);

    await layout.trigger("click");
    await flushPromises();

    expect(wrapper.get(".block-layout h3").text()).toBe("Block layout");
  });

  it("patches an unlinked plan and emits changed", async () => {
    const snapshot = {
      ...planned,
      template_group: "endurance" as const,
      snapshot_block_layout: [
        {
          type: "step" as const,
          end: { kind: "time" as const, duration_s: 3600 },
          duration_s: 3600,
          power: { basis: "ftp" as const, value: 0.65 },
          cadence: null,
          resolved_watts: 195,
          pct_ftp: 0.65,
        },
      ],
    };
    vi.mocked(api.plannedWorkout).mockResolvedValue(snapshot);
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({ ...snapshot, snapshot_name: "Easy" });
    const { wrapper } = await mountDetail();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find('[aria-label="Workout"] [aria-label="Title"]').exists()).toBe(false);
    await wrapper.get('.bar-title [aria-label="Title"]').setValue("Easy");
    expect(wrapper.find(".ride-type .picker-list").exists()).toBe(true);
    expect(wrapper.get(".ride-type").text()).not.toContain("Easy");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith("a1", 9, {
      name: "Easy",
      notes: "Keep **it** steady.",
    });
    expect(wrapper.emitted("changed")).toHaveLength(1);
    expect(wrapper.get(".bar-title").text()).toContain("Easy");
  });

  it("falls back to the group when a plan was built without a template", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      template_id: null,
      template_name: null,
      template_group: "endurance",
      snapshot_name: "Solo ride",
    });
    const { wrapper } = await mountDetail();

    expect(wrapper.get(".bar-title").text()).toContain("Solo ride");
    expect(wrapper.get(".ride-type .type-value").text()).toBe("Endurance");
  });

  it("names an uncataloged session from the plan itself", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      template_id: "archived-id",
      template_name: "Retired ramp",
      template_group: "power_interval",
      snapshot_name: "Solo ride",
    });
    const { wrapper } = await mountDetail();

    expect(wrapper.get(".ride-type .type-value").text()).toContain("Retired ramp");
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Power interval");
    expect(wrapper.get(".ride-type .type-value").text()).not.toContain("Solo ride");
  });

  it("applies a catalog session and saves it when editing finishes", async () => {
    const snapshot: PlannedWorkout = {
      ...planned,
      template_id: "endurance-id",
      template_name: "Long ride",
      template_group: "endurance",
      snapshot_name: "Easy spin",
      snapshot_block_layout: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          duration_s: 3600,
          power: { basis: "ftp", value: 0.65 },
          cadence: null,
          resolved_watts: 195,
          pct_ftp: 0.65,
        },
      ],
    };
    vi.mocked(api.plannedWorkout).mockResolvedValue(snapshot);
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({
      ...snapshot,
      template_id: "vo2-id",
      template_name: "VO2 set",
      template_group: "power_interval",
    });
    const { wrapper } = await mountDetail({ embedded: true });

    expect(wrapper.get(".ride-type .type-value").text()).toContain("Long ride");
    expect(wrapper.get(".ride-type .type-value").text()).not.toContain("Easy spin");
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Power interval"]').trigger("click");
    await wrapper.get(".template").trigger("click");
    await flushPromises();

    expect(wrapper.get(".block-layout h3").text()).toBe("Block layout");
    expect(wrapper.text()).toContain("VO2");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({
        name: "Easy spin",
        template_id: "vo2-id",
      })
    );
  });
});
