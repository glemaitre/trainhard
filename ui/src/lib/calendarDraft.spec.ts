import { describe, expect, it } from "vitest";
import type { PlannedWorkout, WorkoutSummary } from "./api";
import { plannedToDraft, workoutToDraft } from "./calendarDraft";

const planned: PlannedWorkout = {
  id: 9,
  athlete_id: "a1",
  planned_day: "2026-08-23",
  template_id: "sweet-spot",
  completed_workout_id: null,
  estimated_tss: 80,
  estimated_duration_h: 1.5,
  estimated_distance_m: 40000,
  estimated_if: 0.8,
  ftp_used: null,
  map_used: null,
  notes: "Keep cadence high",
  created_at: "2026-08-01T00:00:00Z",
  template_name: "Sweet spot 2x20",
  template_category: null,
  template_group: "power_interval",
  snapshot_name: "Sweet spot",
  snapshot_source_block_layout: {
    nodes: [
      {
        type: "step",
        end: { kind: "time", duration_s: 1200 },
        power: { basis: "ftp", value: 0.88 },
        cadence: null,
      },
    ],
    duration_behavior: "fill",
    default_power: { basis: "map", value: 0.575 },
  },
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
  total_time_actual_h: 1.75,
  distance_planned_m: 50000,
  distance_actual_m: 48000,
  tss_planned: 70,
  tss_actual: 68,
  elevation_gain_m: 400,
  has_file: true,
  template_group: "endurance",
};

describe("plannedToDraft", () => {
  it("copies the snapshot as a custom draft, not a template binding", () => {
    const draft = plannedToDraft(planned);

    expect(draft.group).toBe("power_interval");
    expect(draft.patch).toEqual({
      name: "Sweet spot",
      total_duration_s: 5400,
      distance_m: 40000,
      block_layout: planned.snapshot_source_block_layout,
      notes: "Keep cadence high",
    });
    expect(draft.patch.block_layout).not.toBe(planned.snapshot_source_block_layout);
  });

  it("copies a planned route instead of dropping it", () => {
    const planned_route = {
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
    const draft = plannedToDraft({ ...planned, planned_route });

    expect(draft.patch.planned_route).toEqual(planned_route);
    expect(draft.patch.planned_route).not.toBe(planned_route);
  });

  it("falls back to an empty layout and endurance when the snapshot is thin", () => {
    const draft = plannedToDraft({
      ...planned,
      snapshot_name: null,
      template_name: null,
      template_group: null,
      estimated_distance_m: null,
      notes: null,
      snapshot_source_block_layout: null,
    });

    expect(draft.group).toBe("endurance");
    expect(draft.patch.name).toBe("Planned");
    expect(draft.patch.distance_m).toBeUndefined();
    expect(draft.patch.notes).toBeNull();
    expect(draft.patch.block_layout?.nodes).toEqual([]);
  });
});

describe("workoutToDraft", () => {
  it("prefills name, actual time and distance without inventing intervals", () => {
    const draft = workoutToDraft(workout);

    expect(draft.group).toBe("endurance");
    expect(draft.patch).toEqual({
      name: "Endurance",
      total_duration_s: 6300,
      distance_m: 48000,
      block_layout: {
        nodes: [],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      notes: null,
    });
  });

  it("uses planned metrics when the ride has no actuals", () => {
    const draft = workoutToDraft({
      ...workout,
      title: null,
      template_group: null,
      total_time_actual_h: null,
      distance_actual_m: null,
    });

    expect(draft.group).toBe("endurance");
    expect(draft.patch.name).toBe("Workout");
    expect(draft.patch.total_duration_s).toBe(7200);
    expect(draft.patch.distance_m).toBe(50000);
  });
});
