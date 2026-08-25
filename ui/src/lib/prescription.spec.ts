import { describe, expect, it } from "vitest";
import {
  estimatePrescription,
  expandPrescription,
  prescriptionCompliance,
  timeStep,
} from "./prescription";
import type { WorkoutPrescription } from "./api";

const recipe: WorkoutPrescription = {
  nodes: [timeStep("Work", 600, "ftp", 1.0), timeStep("Rest", 300, "ftp", 0.5)],
  duration_behavior: "fill",
  remaining_target: { basis: "ftp", value: 0.6 },
};

describe("expandPrescription", () => {
  it("uses the midpoint of a power band for TSS", () => {
    const steps = expandPrescription(
      {
        nodes: [
          {
            type: "step",
            label: "Band",
            end: { kind: "time", duration_s: 3600 },
            power: { basis: "ftp", value: null, min: 0.8, max: 1.0 },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        remaining_target: { basis: "free", value: null },
      },
      { ftpWatts: 250 }
    );
    expect(steps[0].pct_ftp).toBeCloseTo(0.9);
    expect(steps[0].resolved_watts).toBeCloseTo(225);
    expect(estimatePrescription(steps).tss).toBeCloseTo(81);
  });

  it("averages a ramp", () => {
    const steps = expandPrescription({
      nodes: [
        {
          type: "step",
          label: "Ramp",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.5, min: null, max: null },
          power_end: { basis: "ftp", value: 1.0, min: null, max: null },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    });
    expect(steps[0].pct_ftp).toBeCloseTo(0.75);
  });

  it("turns distance into duration at the assumed speed", () => {
    const steps = expandPrescription({
      nodes: [
        {
          type: "step",
          label: "5 km",
          end: { kind: "distance", distance_m: 7500 },
          power: { basis: "ftp", value: 0.7, min: null, max: null },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    });
    expect(steps[0].duration_s).toBe(1000);
  });

  it("fills open steps from leftover session time", () => {
    const steps = expandPrescription(
      {
        nodes: [
          timeStep("Work", 600, "ftp", 1.0),
          {
            type: "step",
            label: "Until the roundabout",
            end: { kind: "open" },
            power: { basis: "ftp", value: 0.65, min: null, max: null },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        remaining_target: { basis: "free", value: null },
      },
      { totalDurationS: 1200 }
    );
    expect(steps.map((step) => step.duration_s)).toEqual([600, 600]);
  });
});

describe("prescriptionCompliance", () => {
  it("scores samples that sit inside the watt band", () => {
    const steps = expandPrescription(recipe, { ftpWatts: 200, totalDurationS: 900 });
    const hit = prescriptionCompliance(steps, [
      {
        t: 10,
        d: null,
        lat: null,
        lng: null,
        alt: null,
        speed: null,
        power: 200,
        hr: null,
        cadence: null,
        temp: null,
      },
      {
        t: 700,
        d: null,
        lat: null,
        lng: null,
        alt: null,
        speed: null,
        power: 200,
        hr: null,
        cadence: null,
        temp: null,
      },
    ]);
    expect(hit).toBe(0.5);
  });
});
