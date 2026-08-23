import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  api: {
    workout: vi.fn(),
    athlete: vi.fn(),
    track: vi.fn(),
    ridePowerCurve: vi.fn(),
    athletePowerCurve: vi.fn(),
  },
}));

import {
  api,
  type AthletePowerCurve,
  type Lap,
  type RidePowerCurve,
  type Track,
  type WorkoutDetail,
} from "../lib/api";
import { clearCrumb, setCrumb, useBreadcrumb } from "../composables/useBreadcrumb";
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
  points: [],
  laps: [],
  has_gps: false,
  bounds: null,
  available_metrics: [],
};

const ridePowerCurve: RidePowerCurve = {
  workout_id: 7,
  athlete_id: "a1",
  points: [{ duration_s: 60, max_power: 400, samples_count: 1 }],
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

async function mountWorkout(options: { embedded?: boolean; workoutId?: string } = {}) {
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
    props: { workoutId, embedded: options.embedded },
    global: { plugins: [router] },
  });
  await flushPromises();
  return { wrapper, router };
}

function cardTitles(wrapper: VueWrapper): string[] {
  return wrapper.findAll(".expandable-card .title-text").map((title) => title.text());
}

function card(wrapper: VueWrapper, title: string) {
  return wrapper
    .findAll(".expandable-card")
    .find((candidate) => candidate.find(".title-text").text() === title)!;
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
  vi.mocked(api.athlete).mockRejectedValue(new Error("no athlete"));
  vi.mocked(api.track).mockResolvedValue(track);
  vi.mocked(api.ridePowerCurve).mockResolvedValue(ridePowerCurve);
  vi.mocked(api.athletePowerCurve).mockResolvedValue(athletePowerCurve);
});

afterEach(() => {
  vi.clearAllMocks();
  clearCrumb();
});

describe("WorkoutView", () => {
  it("stacks overview, power, heart rate and laps", async () => {
    const { wrapper } = await mountWorkout();

    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Laps"]);
    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot 7");
    expect(card(wrapper, "Laps").find(".lap-embedded").exists()).toBe(true);
  });

  it("wraps the cards in the workspace shell and links to them from the panel", async () => {
    const { wrapper } = await mountWorkout();

    expect(wrapper.find(".workspace").exists()).toBe(true);
    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Overview",
      "Power",
      "Heart rate",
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

  it("disables the panel links whose card is missing", async () => {
    vi.mocked(api.workout).mockResolvedValue({ ...workoutDetail(7), ride: null });
    const { wrapper } = await mountWorkout();

    const disabled = wrapper
      .findAll(".panel-item")
      .filter((item) => item.attributes("disabled") !== undefined)
      .map((item) => item.text());
    expect(disabled).toEqual(["Power", "Heart rate", "Laps"]);
  });

  it("drops the workspace shell and the title block when embedded", async () => {
    const { wrapper } = await mountWorkout({ embedded: true });

    expect(wrapper.find(".workspace").exists()).toBe(false);
    expect(wrapper.find(".panel-item").exists()).toBe(false);
    expect(wrapper.find(".bar-heading").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Sweet spot 7");
    expect(cardTitles(wrapper)).toEqual(["Overview", "Power", "Heart rate", "Laps"]);
  });

  it("shows the notes column and the summary stats in the overview body", async () => {
    const { wrapper } = await mountWorkout();
    const overview = card(wrapper, "Overview");

    expect(overview.find(".ride-title").exists()).toBe(false);
    expect(overview.find(".overview-main .notes").text()).toContain(
      "Three by twelve at threshold."
    );
    expect(overview.find(".overview-main .overview-stats .stats-inline").exists()).toBe(true);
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
    expect(overview.find(".metric-controls").exists()).toBe(false);

    await overview.find(".more").trigger("click");

    expect(overview.find(".map-block").exists()).toBe(true);
    expect(overview.find(".metric-controls").exists()).toBe(true);
  });

  it("loads both power curves over three months and switches to the distribution", async () => {
    const { wrapper } = await mountWorkout();

    expect(api.ridePowerCurve).toHaveBeenCalledWith(7);
    expect(api.athletePowerCurve).toHaveBeenCalledTimes(1);
    expect(api.athletePowerCurve).toHaveBeenCalledWith("a1", { period: "3m" });

    const power = card(wrapper, "Power");
    expect(power.find("#power-panel-curve").exists()).toBe(true);
    expect(power.find("select").exists()).toBe(false);
    expect(power.text()).not.toContain("Compare with");
    expect(power.findComponent({ name: "PowerCurveCompare" }).props("athleteLabel")).toBe(
      "Best (last 3 months)"
    );

    await clickPowerView(wrapper, "Distribution");

    expect(power.find("#power-panel-curve").exists()).toBe(false);
    expect(power.find("#power-panel-distribution").text()).toContain("No power zones");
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

    expect(
      card(wrapper, "Power").findComponent({ name: "PowerCurveCompare" }).props("ride")
    ).toMatchObject({ workout_id: ridePowerCurve.workout_id });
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
