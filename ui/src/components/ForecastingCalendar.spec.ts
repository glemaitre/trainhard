import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi, type Mock } from "vitest";
import { RouterLinkStub } from "@vue/test-utils";
import ForecastingCalendar from "./ForecastingCalendar.vue";
import type { PlannedWorkout, WorkoutSummary, WorkoutTemplate } from "../lib/api";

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
  template_group: null,
};

const template: WorkoutTemplate = {
  id: "endurance",
  template_id: "endurance",
  name: "Endurance session",
  group: "endurance",
  category: "Endurance",
  environment: "unspecified",
  description: "Steady",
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
  intensity_factor: 0.65,
  tss: 42,
};

/** A Sunday, so the seeded weeks start on Monday 2026-08-17. */
function freezeToday() {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 7, 23));
}

const wrappers: ReturnType<typeof mount>[] = [];

async function mountCalendar(
  loaders: {
    loadPlanned?: Mock;
    loadPlannedDetail?: Mock;
    loadWorkouts?: Mock;
    loadRecovery?: Mock;
    deletePlanned?: Mock;
    deleteWorkout?: Mock;
    unlinkPlanned?: Mock;
  } = {}
) {
  const loadPlanned = loaders.loadPlanned ?? vi.fn().mockResolvedValue([planned]);
  const loadWorkouts = loaders.loadWorkouts ?? vi.fn().mockResolvedValue([workout]);
  const loadRecovery = loaders.loadRecovery ?? vi.fn().mockResolvedValue([]);
  const deletePlanned = loaders.deletePlanned ?? vi.fn();
  const deleteWorkout = loaders.deleteWorkout ?? vi.fn();
  const unlinkPlanned = loaders.unlinkPlanned ?? vi.fn();
  const wrapper = mount(ForecastingCalendar, {
    props: {
      athleteId: "a1",
      loadPlanned,
      ...(loaders.loadPlannedDetail ? { loadPlannedDetail: loaders.loadPlannedDetail } : {}),
      loadWorkouts,
      loadRecovery,
      loadTemplates: vi.fn().mockResolvedValue([]),
      deletePlanned,
      deleteWorkout,
      unlinkPlanned,
      createPlanned: vi.fn(),
    },
    global: { stubs: { RouterLink: RouterLinkStub } },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  await flushPromises();
  return { wrapper, loadPlanned, loadWorkouts, deletePlanned, deleteWorkout, unlinkPlanned };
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

async function chooseEntryAction(
  entry: { get: (selector: string) => { trigger: (event: string) => Promise<unknown> } },
  action: string
) {
  await entry.get('[aria-label="More actions"]').trigger("click");
  await flushPromises();
  const item = [...document.body.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')].find(
    (button) =>
      button.getAttribute("aria-label") === action || button.textContent?.trim() === action
  );
  item?.click();
  await flushPromises();
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
  document.body.querySelectorAll(".confirm-dialog").forEach((node) => node.remove());
  vi.restoreAllMocks();
  vi.useRealTimers();
});

function stubNarrowViewport(narrow: boolean) {
  vi.spyOn(window, "matchMedia").mockImplementation(
    (media: string) =>
      ({
        matches: narrow,
        media,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList
  );
}

describe("ForecastingCalendar", () => {
  it("shows completed rides and unmatched plans on the seeded weeks", async () => {
    freezeToday();
    const { wrapper, loadPlanned } = await mountCalendar();

    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.text()).toContain("Endurance");
    expect(wrapper.find(".cell-load").exists()).toBe(false);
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

  it("picks the month holding most visible days when a week straddles a boundary", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();

    // Aug 31 -> Sep 6 starts in August but has six September days.
    await clickWeeks(wrapper, "Next week", 2);
    expect(wrapper.get(".cal-title").text()).toBe("September 2026");
  });

  it("stops a stepped week clear of the pinned weekday row", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();
    const scroller = wrapper.get(".grid-scroll").element;
    const offsets: number[] = [];
    Object.defineProperty(scroller, "scrollTop", {
      configurable: true,
      get: () => offsets.at(-1) ?? 0,
      set: (value: number) => offsets.push(value),
    });

    await clickWeeks(wrapper, "Next week", 1);

    // Row six of the seeded list, so the 26px weekday row stays above the day
    // numbers: 1px gap, four empty weeks, then the week holding both sessions.
    expect(offsets.at(-1)).toBe(1 + 4 * 64 + 104);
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
    const { wrapper, loadPlanned, deletePlanned } = await mountCalendar();
    loadPlanned.mockClear();

    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;
    await chooseEntryAction(sweetSpot, "Remove planned workout");

    expect(document.body.querySelector('[aria-label="Remove workout"]')?.textContent).toContain(
      'Are you sure you want to remove "Sweet spot"?'
    );
    document.body.querySelector<HTMLButtonElement>(".confirm-dialog .confirm")?.click();
    await flushPromises();

    expect(deletePlanned).toHaveBeenCalledWith(9);
    expect(loadPlanned).toHaveBeenCalledWith("2026-07-20", "2026-10-18");
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("leaves a planned session in place when the remove dialog is cancelled", async () => {
    freezeToday();
    const { wrapper, deletePlanned } = await mountCalendar();

    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;
    await chooseEntryAction(sweetSpot, "Remove planned workout");
    document.body.querySelector<HTMLButtonElement>(".confirm-dialog .ghost")?.click();
    await flushPromises();

    expect(deletePlanned).not.toHaveBeenCalled();
    expect(wrapper.emitted("changed")).toBeUndefined();
    expect(document.body.querySelector('[aria-label="Remove workout"]')).toBeNull();
  });

  it("removes an unplanned ride after confirmation", async () => {
    freezeToday();
    const { wrapper, loadWorkouts, deleteWorkout, deletePlanned } = await mountCalendar();
    loadWorkouts.mockClear();

    const endurance = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Endurance"))!;
    await chooseEntryAction(endurance, "Remove completed workout");
    document.body.querySelector<HTMLButtonElement>(".confirm-dialog .confirm")?.click();
    await flushPromises();

    expect(deleteWorkout).toHaveBeenCalledWith(44);
    expect(deletePlanned).not.toHaveBeenCalled();
    expect(loadWorkouts).toHaveBeenCalledWith("2026-07-20", "2026-10-18");
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("unlinks a completed-as-planned chip without deleting the ride", async () => {
    freezeToday();
    const unlinkPlanned = vi.fn();
    const deleteWorkout = vi.fn();
    const deletePlanned = vi.fn();
    const { wrapper } = await mountCalendar({
      loadPlanned: vi.fn().mockResolvedValue([
        {
          ...planned,
          planned_day: "2026-08-22",
          completed_workout_id: 44,
        },
      ]),
      unlinkPlanned,
      deleteWorkout,
      deletePlanned,
    });

    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;
    expect(sweetSpot.classes()).toContain("matched");
    await chooseEntryAction(sweetSpot, "Unlink planned workout");
    expect(document.body.querySelector('[aria-label="Remove workout"]')?.textContent).toContain(
      'Unlink "Sweet spot" from the completed ride?'
    );
    document.body.querySelector<HTMLButtonElement>(".confirm-dialog .confirm")?.click();
    await flushPromises();

    expect(unlinkPlanned).toHaveBeenCalledWith(9);
    expect(deleteWorkout).not.toHaveBeenCalled();
    expect(deletePlanned).not.toHaveBeenCalled();
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("duplicates a planned session into the add-workout drawer", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();
    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;

    await chooseEntryAction(sweetSpot, "Duplicate");

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Sun, Aug 23, 2026"
    );
    expect(document.body.querySelector('[aria-label="Workout"]')?.textContent).toContain(
      "Sweet spot"
    );
    expect(document.body.querySelector('[aria-label="Workout summary"]')?.textContent).toContain(
      "1h30"
    );
    expect(document.body.querySelector(".group-trigger.active")).toBeNull();
  });

  it("duplicates a planned route from the session detail", async () => {
    freezeToday();
    const plannedRoute = {
      version: 1 as const,
      waypoints: [
        { lat: 46, lng: 7 },
        { lat: 46.1, lng: 7.1 },
      ],
      points: [
        { lat: 46, lng: 7, distance_m: 0, elevation_m: 500 },
        { lat: 46.1, lng: 7.1, distance_m: 15000, elevation_m: 550 },
      ],
      distance_m: 15000,
      ascent_m: 50,
      descent_m: 0,
    };
    const loadPlannedDetail = vi
      .fn()
      .mockResolvedValue({ ...planned, planned_route: plannedRoute });
    const { wrapper } = await mountCalendar({ loadPlannedDetail });
    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;

    await chooseEntryAction(sweetSpot, "Duplicate");
    await flushPromises();

    expect(loadPlannedDetail).toHaveBeenCalledWith(9);
    expect(wrapper.findComponent({ name: "PlannedRouteCard" }).props("modelValue")).toEqual(
      plannedRoute
    );
  });

  it("duplicates an unplanned ride with recorded time and distance only", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();
    const endurance = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Endurance"))!;

    await chooseEntryAction(endurance, "Duplicate");

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Sat, Aug 22, 2026"
    );
    const workout = document.body.querySelector('[aria-label="Workout"]')!;
    expect(workout.textContent).toContain("Endurance");
    expect(document.body.querySelector('[aria-label="Workout summary"]')?.textContent).toContain(
      "2h00"
    );
    expect(document.body.querySelector('[aria-label="Workout summary"] .block-layout')).toBeNull();
  });

  it("duplicates a matched plan from its snapshot, not the ride", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar({
      loadPlanned: vi.fn().mockResolvedValue([
        {
          ...planned,
          planned_day: "2026-08-22",
          completed_workout_id: 44,
          snapshot_source_block_layout: template.block_layout,
        },
      ]),
    });
    const sweetSpot = wrapper
      .findAll(".entry")
      .find((entry) => entry.text().includes("Sweet spot"))!;
    expect(sweetSpot.classes()).toContain("matched");

    await chooseEntryAction(sweetSpot, "Duplicate");

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Sat, Aug 22, 2026"
    );
    expect(document.body.querySelector('[aria-label="Workout"]')?.textContent).toContain(
      "Sweet spot"
    );
    expect(document.body.querySelector(".block-layout h3")?.textContent).toBe("Block layout");
  });

  it("creates from a workout template then refreshes the visible span", async () => {
    freezeToday();
    const createPlanned = vi.fn().mockResolvedValue(undefined);
    const { wrapper, loadPlanned } = await mountCalendar();
    await wrapper.setProps({
      loadTemplates: vi.fn().mockResolvedValue([template]),
      createPlanned,
    });
    loadPlanned.mockClear();
    await wrapper.get('[aria-label="Add workout on 2026-08-24"]').trigger("click");
    await flushPromises();
    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Mon, Aug 24, 2026"
    );
    document.body.querySelector<HTMLButtonElement>(".picker-list .group-trigger")?.click();
    await flushPromises();
    document.body.querySelector<HTMLButtonElement>(".template")?.click();
    await flushPromises();
    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({
        planned_day: "2026-08-24",
        template_id: "endurance",
        name: "Endurance session",
      })
    );
    expect(loadPlanned).toHaveBeenCalledWith("2026-07-20", "2026-10-18");
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });

  it("adds only from the day's slot, leaving the rest of the day inert", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();
    const slot = wrapper.get('[aria-label="Add workout on 2026-08-24"]');
    const cell = wrapper
      .findAll(".cell")
      .find((candidate) => candidate.element.contains(slot.element))!;

    await cell.trigger("click");
    await cell.get(".cell-head").trigger("click");
    await flushPromises();
    expect(document.body.querySelector('[role="dialog"]')).toBeNull();

    await slot.trigger("click");
    await flushPromises();
    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Mon, Aug 24, 2026"
    );
  });

  it("passes template groups to calendar entries", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar({
      loadPlanned: vi
        .fn()
        .mockResolvedValue([
          { ...planned, template_group: "cadence_force", snapshot_name: "Cadence" },
        ]),
    });
    const entry = wrapper
      .findAll(".entry")
      .find((candidate) => candidate.text().includes("Cadence"))!;

    expect(entry.get(".group-dot").attributes("style")).toContain(
      "background: var(--workout-group-cadence-force)"
    );
  });

  it("colours an unmatched ride from its tagged session group", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar({
      loadPlanned: vi.fn().mockResolvedValue([]),
      loadWorkouts: vi
        .fn()
        .mockResolvedValue([
          { ...workout, template_group: "power_interval", title: "Maximal Aerobic Power — Short" },
        ]),
    });
    const entry = wrapper
      .findAll(".entry")
      .find((candidate) => candidate.text().includes("Maximal Aerobic Power"))!;

    expect(entry.classes()).toContain("actual");
    expect(entry.get(".group-dot").attributes("style")).toContain(
      "background: var(--workout-group-power-interval)"
    );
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
    expect(wrapper.get(".grid").attributes("style")).toContain(
      `grid-template-rows: 26px ${Array(13).fill("63px").join(" ")}`
    );
  });

  it("stacks one column of days with weekday names on narrow screens", async () => {
    freezeToday();
    stubNarrowViewport(true);
    const { wrapper } = await mountCalendar();

    const rows = wrapper.get(".grid").attributes("style") ?? "";
    expect(rows).not.toContain("26px");
    // The agenda starts at the anchor week, so the top week matches the title.
    expect(wrapper.get(".cal-title").text()).toBe("August 2026");
    expect(wrapper.find('[aria-label="Add workout on 2026-08-17"]').exists()).toBe(true);
    // 9 weeks from the anchor week x 7 stacked days; empty days are 65px (24px add slot target).
    expect(rows).toContain(Array(4).fill("65px").join(" "));
    const weekdays = wrapper.findAll(".cell-weekday").map((span) => span.text());
    expect(weekdays.slice(0, 7)).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    expect(weekdays).toHaveLength(9 * 7);
  });

  it("sizes each week by its busiest day", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar();

    // Weeks with nothing on them hold a day number and the add slot; the week
    // of Aug 17 carries one session on Saturday and another on Sunday.
    expect(wrapper.get(".grid").attributes("style")).toContain(
      `grid-template-rows: 26px ${Array(4).fill("63px").join(" ")} 103px ${Array(8)
        .fill("63px")
        .join(" ")}`
    );
  });

  it("caps a crowded day at three entries and scrolls the rest", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar({
      loadPlanned: vi
        .fn()
        .mockResolvedValue(
          Array.from({ length: 5 }, (_, i) => ({ ...planned, id: 100 + i, snapshot_name: `S${i}` }))
        ),
    });

    // Three entries plus the slot, no matter how many sessions the day holds.
    expect(wrapper.get(".grid").attributes("style")).toContain(
      `grid-template-rows: 26px ${Array(4).fill("63px").join(" ")} 187px`
    );

    const slot = wrapper.get('[aria-label="Add workout on 2026-08-23"]');
    const cell = wrapper
      .findAll(".cell")
      .find((candidate) => candidate.element.contains(slot.element))!;
    const chips = cell.get(".chips");

    expect(chips.findAll(".entry")).toHaveLength(5);
    // The slot sits outside the scroller, so a crowded day can still be added to.
    expect(chips.element.contains(slot.element)).toBe(false);
    expect(slot.element.parentElement).toBe(cell.element);
  });

  it("shows a Nightly Recharge battery on the date row without hiding training", async () => {
    freezeToday();
    const loadRecovery = vi.fn().mockResolvedValue([
      {
        date: "2026-08-23",
        source: "polar",
        sleep_start: null,
        sleep_end: null,
        sleep_duration_s: 28800,
        sleep_score: 80,
        light_sleep_s: null,
        deep_sleep_s: null,
        rem_sleep_s: null,
        hypnogram: null,
        nightly_recharge_status: 3,
        ans_charge: null,
        hrv_avg: 40,
        beat_to_beat_avg: 800,
        overnight_hr_avg: null,
        breathing_rate_avg: null,
        heart_rate_samples: null,
        hrv_samples: null,
        breathing_samples: null,
        steps: 8000,
        calories: null,
        active_duration_s: null,
        daily_activity_score: null,
        synced_at: null,
      },
    ]);
    const { wrapper } = await mountCalendar({ loadRecovery });
    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.find(".add-slot").exists()).toBe(true);
    const battery = wrapper.get('[aria-label="Nightly Recharge: compromised (3 of 6)"]');
    await battery.trigger("click");
    await flushPromises();
    expect(wrapper.emitted("openActivity")?.[0]?.[0]).toEqual(
      expect.objectContaining({ kind: "recovery", date: "2026-08-23", athleteId: "a1" })
    );
  });

  it("shows an empty battery when a day has no Nightly Recharge status", async () => {
    freezeToday();
    const { wrapper } = await mountCalendar({
      loadRecovery: vi.fn().mockResolvedValue([
        {
          date: "2026-08-23",
          source: "polar",
          sleep_start: null,
          sleep_end: null,
          sleep_duration_s: 28800,
          sleep_score: 80,
          light_sleep_s: null,
          deep_sleep_s: null,
          rem_sleep_s: null,
          hypnogram: null,
          nightly_recharge_status: null,
          ans_charge: null,
          hrv_avg: null,
          beat_to_beat_avg: null,
          overnight_hr_avg: null,
          breathing_rate_avg: null,
          heart_rate_samples: null,
          hrv_samples: null,
          breathing_samples: null,
          steps: 8000,
          calories: null,
          active_duration_s: null,
          daily_activity_score: null,
          synced_at: null,
        },
      ]),
    });
    const battery = wrapper.get('[aria-label="Nightly Recharge: unavailable"]');
    expect(battery.classes()).toContain("missing");
    expect(battery.get(".mark").text()).toBe("!");
    expect(wrapper.find(".add-slot").exists()).toBe(true);
  });
});
