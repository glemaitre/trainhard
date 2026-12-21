import type { TemplateGroup, WorkoutTemplate } from "./api";

export type WorkoutSessionFilterId = "group" | "duration" | "tss" | "if";

export type WorkoutSessionFilter =
  | { id: "group"; selected: TemplateGroup[] }
  | {
      id: "duration" | "tss" | "if";
      min: number | null;
      max: number | null;
    };

export function createWorkoutSessionFilter(id: WorkoutSessionFilterId): WorkoutSessionFilter {
  return id === "group" ? { id, selected: [] } : { id, min: null, max: null };
}

export function matchesWorkoutSessionFilter(
  template: WorkoutTemplate,
  filter: WorkoutSessionFilter
): boolean {
  if (filter.id === "group") {
    return filter.selected.length === 0 || filter.selected.includes(template.group);
  }

  const value =
    filter.id === "duration"
      ? template.duration_h * 3600
      : filter.id === "tss"
        ? template.tss
        : template.intensity_factor;
  return (
    (filter.min === null || value >= filter.min) && (filter.max === null || value <= filter.max)
  );
}
