import type { TemplateGroup, WorkoutSummary } from "./api";

/** Canonical TSS for a workout: actual once completed, planned otherwise. */
export function workoutTss(workout: WorkoutSummary): number | null {
  if (workout.tss_actual != null) return workout.tss_actual;
  return workout.completed === true ? null : workout.tss_planned;
}

export type ActivityDescriptor =
  | {
      key: `planned-${number}`;
      kind: "planned";
      athleteId: string;
      plannedId: number;
      workoutId: number | null;
      day: string;
      title: string;
      group: TemplateGroup | null;
    }
  | {
      key: `workout-${number}`;
      kind: "workout";
      athleteId: string;
      workoutId: number;
      day: string;
      title: string;
      group: TemplateGroup | null;
    }
  | {
      key: `recovery-${string}`;
      kind: "recovery";
      athleteId: string;
      date: string;
      day: string;
      title: string;
    };
