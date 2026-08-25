import { describe, expect, it } from "vitest";
import type { WorkoutSummary } from "./api";
import { workoutTss } from "./activity";

function workout(values: Partial<WorkoutSummary>): WorkoutSummary {
  return values as WorkoutSummary;
}

describe("workoutTss", () => {
  it("does not substitute planned TSS for a completed workout", () => {
    expect(workoutTss(workout({ completed: true, tss_actual: null, tss_planned: 80 }))).toBeNull();
  });

  it("uses actual TSS when available and planned TSS only before completion", () => {
    expect(workoutTss(workout({ completed: true, tss_actual: 92, tss_planned: 80 }))).toBe(92);
    expect(workoutTss(workout({ completed: false, tss_actual: null, tss_planned: 80 }))).toBe(80);
  });
});
