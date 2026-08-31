import type { PlannedWorkout, PlannedWorkoutPatch, TemplateGroup, WorkoutSummary } from "./api";
import { fallbackBlockLayout } from "./blockLayout";

export type CalendarDraftPrefill = {
  group: TemplateGroup;
  patch: PlannedWorkoutPatch;
};

function hoursToSeconds(hours: number | null | undefined): number | undefined {
  if (hours == null) return undefined;
  const seconds = Math.round(hours * 3600);
  return seconds > 0 ? seconds : undefined;
}

export function plannedToDraft(planned: PlannedWorkout): CalendarDraftPrefill {
  const name = planned.snapshot_name ?? planned.template_name ?? "Planned";
  const total_duration_s = hoursToSeconds(planned.estimated_duration_h);
  const block_layout = planned.snapshot_source_block_layout
    ? (JSON.parse(JSON.stringify(planned.snapshot_source_block_layout)) as NonNullable<
        PlannedWorkoutPatch["block_layout"]
      >)
    : fallbackBlockLayout();
  return {
    group: planned.template_group ?? "endurance",
    patch: {
      name,
      ...(total_duration_s == null ? {} : { total_duration_s }),
      ...(planned.estimated_distance_m == null ? {} : { distance_m: planned.estimated_distance_m }),
      ...(planned.planned_route == null
        ? {}
        : { planned_route: JSON.parse(JSON.stringify(planned.planned_route)) }),
      block_layout,
      notes: planned.notes,
    },
  };
}

export function workoutToDraft(workout: WorkoutSummary): CalendarDraftPrefill {
  const total_duration_s = hoursToSeconds(
    workout.total_time_actual_h ?? workout.total_time_planned_h
  );
  const distance_m = workout.distance_actual_m ?? workout.distance_planned_m;
  return {
    group: workout.template_group ?? "endurance",
    patch: {
      name: workout.title || "Workout",
      ...(total_duration_s == null ? {} : { total_duration_s }),
      ...(distance_m == null ? {} : { distance_m }),
      block_layout: fallbackBlockLayout(),
      notes: null,
    },
  };
}
