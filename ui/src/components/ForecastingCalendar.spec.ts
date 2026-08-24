import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RouterLinkStub } from "@vue/test-utils";
import ForecastingCalendar from "./ForecastingCalendar.vue";
import type { PlannedWorkout, WorkoutSummary } from "../lib/api";

const planned: PlannedWorkout = {
  id: 9,
  athlete_id: "a1",
  planned_day: "2026-08-23",
  template_id: null,
  session_type_id: 1,
  completed_workout_id: null,
  estimated_tss: 80,
  estimated_duration_h: 1.5,
  estimated_distance_m: 40000,
  estimated_if: 0.8,
  ftp_used: null,
  notes: null,
  created_at: "2026-08-01T00:00:00Z",
  template_name: null,
  template_tradition: null,
  template_category: null,
  session_type_name: "Sweet spot",
};

const workout: WorkoutSummary = {
  workout_id: 44,
  workout_day: "2026-08-22",
  title: "Endurance",
  sport: "Bike",
  completed: true,
  total_time_planned_h: 2,
  total_time_actual_h: 2,
  distance_planned_m: 50000,
  distance_actual_m: 50000,
  tss_planned: 70,
  tss_actual: 70,
  elevation_gain_m: 400,
  has_file: true,
};

/** A Sunday, so the seeded weeks start on Monday 2026-08-17. */
function freezeToday() {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 7, 23));
}

async function mountCalendar(
  loaders: { loadPlanned?: ReturnType<typeof vi.fn>; loadWorkouts?: ReturnType<typeof vi.fn> } = {}
) {
  const loadPlanned = loaders.loadPlanned ?? vi.fn().mockResolvedValue([planned]);
  const loadWorkouts = loaders.loadWorkouts ?? vi.fn().mockResolvedValue([workout]);
  const wrapper = mount(ForecastingCalendar, {
    props: {
      athleteId: "a1",
      loadPlanned,
      loadWorkouts,
      loadSessionTypes: vi.fn().mockResolvedValue([]),
      deletePlanned: vi.fn(),
      createPlanned: vi.fn(),
    },
    global: { stubs: { RouterLink: RouterLinkStub } },
  });
  await flushPromises();
  return { wrapper, loadPlanned, loadWorkouts };
}

async function clickWeeks(
  wrapper: Awaited<ReturnType<typeof mountCalendar>>["wrapper"],
  label: string,
  times: number
) {
  const button = wrapper.get(`[aria-label="${label}"]`);
  for (let i = 0; i < times; i++) {
    await button.trigger("click");
    await flushPromises();
  }
}

afterEach(() => {
  vi.useRealTimers();
});

describe("ForecastingCalendar", () => {
  it("shows completed rides and unmatched plans on the seeded weeks", async () => {
    freezeToday();
    const { wrapper, loadPlanned } = await mountCalendar();

    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.text()).toContain("Endurance");
    // Four weeks back through eight ahead of the current week.
    expect(loadPlanned).toHaveBeenCalledWith("2026-07-20", "2026-10-18");
    expect(wrapper.get(".cal-title").text()).toBe("August 2026");
  });

  it("opens an entry with the chronological activity sequence", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();

    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"));
    await sweetSpot!.trigger("click");

    const [selected, activities] = wrapper.emitted("openActivity")![0] as [
      { key: string },
      { key: string }[],
    ];
    expect(selected.key).toBe("planned-9");
    expect(activities.map((activity) => activity.key)).toEqual(["workout-44", "planned-9"]);
  });

  it("steps one week per click and titles the topmost week's month", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();

    // Aug 17 -> Aug 24 -> Aug 31 -> Sep 7.
    await clickWeeks(wrapper, "Next week", 3);
    expect(wrapper.get(".cal-title").text()).toBe("September 2026");

    await clickWeeks(wrapper, "Previous week", 3);
    expect(wrapper.get(".cal-title").text()).toBe("August 2026");
  });

  it("pulls in earlier weeks when stepping past the top of the list", async () => {
    freezeToday();
    const { wrapper, loadPlanned } = await mountCalendar();
    loadPlanned.mockClear();

    // Four clicks reach the seeded first week; the fifth has to grow the list.
    await clickWeeks(wrapper, "Previous week", 5);

    expect(loadPlanned).toHaveBeenCalledWith("2026-05-25", "2026-07-19");
    expect(wrapper.get(".cal-title").text()).toBe("July 2026");
  });

  it("returns to the current week from anywhere", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();

    await clickWeeks(wrapper, "Next week", 5);
    await wrapper.get(".today-btn").trigger("click");
    await flushPromises();

    expect(wrapper.get(".cal-title").text()).toBe("August 2026");
  });

  it("reports a removed session so the forecast can catch up", async () => {
    freezeToday();
    vi.stubGlobal("confirm", () => true);
    const { wrapper, loadPlanned } = await mountCalendar();
    loadPlanned.mockClear();

    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;
    await sweetSpot.get('[aria-label="Remove planned workout"]').trigger("click");
    await flushPromises();

    expect(wrapper.props("deletePlanned")).toHaveBeenCalledWith(9);
    expect(loadPlanned).toHaveBeenCalledWith("2026-07-20", "2026-10-18");
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("remembers a dragged viewport height without touching the row height", async () => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
      removeItem: (key: string) => store.delete(key),
    });
    const { wrapper } = await mountCalendar({
      loadPlanned: vi.fn().mockResolvedValue([]),
      loadWorkouts: vi.fn().mockResolvedValue([]),
    });

    const handle = wrapper.get('[aria-label="Resize calendar height"]');
    await handle.trigger("keydown", { key: "ArrowDown" });

    expect(store.get("trainhard-plot-height:planning-calendar")).toBe("272");
    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 272px");
    // A taller viewport shows more weeks; the weeks themselves keep their size.
    expect(wrapper.get(".grid").attributes("style")).toContain("grid-auto-rows: 250px");
  });
});
