import { describe, expect, it } from "vitest";
import {
  estimateBlockLayout,
  expandBlockLayout,
  blockLayoutCompliance,
  blockLayoutShade,
  normalizePowerTarget,
  timeStep,
} from "./blockLayout";
import type { BlockLayout } from "./api";

const recipe: BlockLayout = {
  nodes: [timeStep("Work", 600, "ftp", 1.0), timeStep("Rest", 300, "ftp", 0.5)],
  duration_behavior: "fill",
  default_power: { basis: "ftp", value: 0.6 },
};

describe("expandBlockLayout", () => {
  it("collapses a legacy power band to its midpoint", () => {
    expect(normalizePowerTarget({ basis: "ftp", value: null, min: 0.8, max: 1.0 })).toEqual({
      basis: "ftp",
      value: 0.9,
    });
  });

  it("uses a point power target for TSS", () => {
    const steps = expandBlockLayout(
      {
        nodes: [
          {
            type: "step",
            label: "Threshold",
            end: { kind: "time", duration_s: 3600 },
            power: { basis: "ftp", value: 0.9 },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { ftpWatts: 250 }
    );
    expect(steps[0].pct_ftp).toBeCloseTo(0.9);
    expect(steps[0].resolved_watts).toBeCloseTo(225);
    expect(estimateBlockLayout(steps).tss).toBeCloseTo(81);
  });

  it("averages a ramp", () => {
    const steps = expandBlockLayout({
      nodes: [
        {
          type: "step",
          label: "Ramp",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.5 },
          power_end: { basis: "ftp", value: 1.0 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    });
    expect(steps[0].pct_ftp).toBeCloseTo(0.75);
  });

  it("turns distance into duration at the assumed speed", () => {
    const steps = expandBlockLayout({
      nodes: [
        {
          type: "step",
          label: "5 km",
          end: { kind: "distance", distance_m: 7500 },
          power: { basis: "ftp", value: 0.7 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    });
    expect(steps[0].duration_s).toBe(1000);
  });

  it("fills open steps from leftover session time", () => {
    const steps = expandBlockLayout(
      {
        nodes: [
          timeStep("Work", 600, "ftp", 1.0),
          {
            type: "step",
            label: "Until the roundabout",
            end: { kind: "open" },
            power: { basis: "ftp", value: 0.65 },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { totalDurationS: 1200 }
    );
    expect(steps.map((step) => step.duration_s)).toEqual([600, 600]);
  });

  it("fills leftover session time with default power", () => {
    const steps = expandBlockLayout(recipe, { ftpWatts: 200, totalDurationS: 1200 });
    expect(steps.map((step) => [step.label, step.duration_s])).toEqual([
      ["Work", 600],
      ["Rest", 300],
      ["Default power", 300],
    ]);
    expect(steps[2].pct_ftp).toBeCloseTo(0.6);
    expect(steps[2].resolved_watts).toBeCloseTo(120);
  });

  it("uses default power for the full duration when there are no blocks", () => {
    const steps = expandBlockLayout(
      {
        nodes: [],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { ftpWatts: 300, mapWatts: 400, totalDurationS: 3600 }
    );
    expect(steps).toHaveLength(1);
    expect(steps[0]).toMatchObject({
      label: "Default power",
      duration_s: 3600,
    });
    expect(steps[0].resolved_watts).toBeCloseTo(230);
  });

  it("removes legacy free-power blocks", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep("Free", 3600, "free", null)],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { totalDurationS: 3600 }
    );
    expect(steps).toHaveLength(1);
    expect(steps[0].label).toBe("Default power");
  });

  it("accepts legacy remaining_target as default_power", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep("Work", 600, "ftp", 1.0)],
        duration_behavior: "fill",
        remaining_target: { basis: "ftp", value: 0.55 },
      },
      { totalDurationS: 900 }
    );
    expect(steps[1].label).toBe("Default power");
    expect(steps[1].power).toMatchObject({ basis: "ftp", value: 0.55 });
  });

  it("replaces legacy repeat and free defaults with 57.5% MAP", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep("Work", 600, "ftp", 1.0)],
        duration_behavior: "repeat",
        default_power: { basis: "free", value: null },
      },
      { totalDurationS: 900 }
    );
    expect(steps[1].power).toMatchObject({ basis: "map", value: 0.575 });
  });
});

describe("blockLayoutShade", () => {
  it("separates the endurance intensities an old wide scale flattened", () => {
    // 10% of FTP apart, the spacing typical of endurance steps.
    expect(blockLayoutShade(0.65) - blockLayoutShade(0.55)).toBeGreaterThan(0.09);
  });

  it("clamps outside the window so shades stay comparable across sessions", () => {
    expect(blockLayoutShade(0.2)).toBe(blockLayoutShade(0.4));
    expect(blockLayoutShade(1.2)).toBe(1);
    expect(blockLayoutShade(1.6)).toBe(1);
  });
});

describe("blockLayoutCompliance", () => {
  it("scores samples that sit inside the watt band", () => {
    const steps = expandBlockLayout(recipe, { ftpWatts: 200, totalDurationS: 900 });
    const hit = blockLayoutCompliance(steps, [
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
