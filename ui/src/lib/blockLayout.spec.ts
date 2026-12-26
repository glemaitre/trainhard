import { describe, expect, it } from "vitest";
import {
  blockLayoutCadenceOverlay,
  blockLayoutCadenceOverlayFromLaps,
  describeBlockLayout,
  estimateBlockLayout,
  expandBlockLayout,
  extendBlockLayoutPowerOverlay,
  formatPowerTarget,
  blockLayoutCompliance,
  blockLayoutOverlay,
  blockLayoutOverlayFromLaps,
  blockLayoutShade,
  movedLayoutIndex,
  moveLayoutNode,
  normalizePowerTarget,
  timeStep,
  powerTargetLabel,
} from "./blockLayout";
import type { BlockLayout } from "./api";

const recipe: BlockLayout = {
  nodes: [timeStep(600, "ftp", 1.0), timeStep(300, "ftp", 0.5)],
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
          timeStep(600, "ftp", 1.0),
          {
            type: "step",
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
    expect(steps.map((step) => step.duration_s)).toEqual([600, 300, 300]);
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
      duration_s: 3600,
    });
    expect(steps[0].resolved_watts).toBeCloseTo(230);
  });

  it("removes legacy free-power blocks", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep(3600, "free", null)],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { totalDurationS: 3600 }
    );
    expect(steps).toHaveLength(1);
    expect(steps[0].power).toMatchObject({ basis: "map", value: 0.575 });
  });

  it("accepts legacy remaining_target as default_power", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep(600, "ftp", 1.0)],
        duration_behavior: "fill",
        remaining_target: { basis: "ftp", value: 0.55 },
      },
      { totalDurationS: 900 }
    );
    expect(steps[1].power).toMatchObject({ basis: "ftp", value: 0.55 });
  });

  it("replaces legacy repeat and free defaults with 57.5% MAP", () => {
    const steps = expandBlockLayout(
      {
        nodes: [timeStep(600, "ftp", 1.0)],
        duration_behavior: "repeat",
        default_power: { basis: "free", value: null },
      },
      { totalDurationS: 900 }
    );
    expect(steps[1].power).toMatchObject({ basis: "map", value: 0.575 });
  });
});

describe("describeBlockLayout", () => {
  it("formats complete Markdown for steps and nested repeats", () => {
    const description = describeBlockLayout({
      nodes: [
        {
          type: "step",
          end: { kind: "distance", distance_m: 5000, expected_duration_s: 600 },
          power: { basis: "ftp", value: 0.5 },
          power_end: { basis: "ftp", value: 0.8 },
          cadence: { target: null, min: 80, max: 90 },
          hr: { target: 150, min: null, max: null },
        },
        {
          type: "repeat",
          count: 2,
          nodes: [
            {
              type: "repeat",
              count: 3,
              nodes: [
                {
                  type: "step",
                  end: { kind: "open" },
                  power: { basis: "watts", value: 400 },
                  cadence: null,
                },
              ],
            },
          ],
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    });

    expect(description.summary).toBe(
      "5 km Z1 · Recovery · 50% FTP → 80% FTP · @ 80–90 rpm · HR 150 bpm → " +
        "2× (3× (Open 400 W))"
    );
    expect(description.markdown).toBe(
      [
        "- **Z1 · Recovery** — 5 km; power 50% FTP → 80% FTP; expected 10m; " +
          "cadence 80–90 rpm; heart rate 150 bpm",
        "- **Repeat 2×**",
        "  - **Repeat 3×**",
        "    - **400 W** — Open",
        "- **Default power** — 57.5% MAP",
      ].join("\n")
    );
  });

  it("names a watts step from its Grappe zone when MAP is known", () => {
    const description = describeBlockLayout(
      {
        nodes: [timeStep(600, "watts", 400)],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { mapWatts: 400 }
    );

    expect(description.summary).toBe("10m I5 · PMA / VO₂max · 400 W");
    expect(description.markdown).toBe(
      [
        "- **I5 · PMA / VO₂max** — 10m; power 400 W",
        "- **Default power** — 57.5% MAP · 230 W",
      ].join("\n")
    );
  });

  it("names every bullet from its zone without repeating the summary line", () => {
    const description = describeBlockLayout({
      nodes: [timeStep(3600, "map", 0.45, { cadence: { target: 90, min: null, max: null } })],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    });

    expect(description.summary).toBe("60m I1 · Recovery · 45% MAP · @ 90 rpm");
    expect(description.markdown).toBe(
      [
        "- **I1 · Recovery** — 60m; power 45% MAP; cadence 90 rpm",
        "- **Default power** — 57.5% MAP",
      ].join("\n")
    );
    expect(description.markdown).not.toContain(description.summary);
  });

  it("describes layouts without structured blocks", () => {
    expect(
      describeBlockLayout({
        nodes: [],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      })
    ).toEqual({
      summary: "No structured blocks",
      markdown: "- **Default power** — 57.5% MAP",
    });
  });
});

describe("power target units", () => {
  it("formats absolute and resolved power with the current weight", () => {
    expect(formatPowerTarget({ basis: "watts", value: 253.4 }, null, null, true, 72.4)).toBe(
      "3.50 W/kg"
    );
    expect(formatPowerTarget({ basis: "ftp", value: 0.95 }, 300, 400, true, 72.4)).toBe(
      "95% FTP · 3.94 W/kg"
    );
    expect(powerTargetLabel({ basis: "watts", value: 253.4 }, null, null, true, 72.4)).toBe(
      "3.50 W/kg"
    );
  });

  it("uses the same units in layout summaries and Markdown", () => {
    const description = describeBlockLayout(
      {
        nodes: [timeStep(600, "ftp", 0.95)],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
      { ftpWatts: 300, mapWatts: 400, perKg: true, weightKg: 72.4 }
    );

    expect(description.summary).toContain("95% FTP · 3.94 W/kg");
    expect(description.markdown).toContain("power 95% FTP · 3.94 W/kg");
    expect(description.markdown).toContain("Default power** — 57.5% MAP · 3.18 W/kg");
  });
});

describe("powerTargetLabel", () => {
  it("labels watts from Grappe when MAP is set", () => {
    expect(powerTargetLabel({ basis: "watts", value: 240 }, 300, 400)).toBe(
      "I2 · Fundamental Endurance"
    );
  });

  it("estimates MAP from FTP when MAP is missing", () => {
    expect(powerTargetLabel({ basis: "watts", value: 240 }, 300, null)).toBe(
      "I2 · Fundamental Endurance"
    );
  });

  it("keeps a watt string when no threshold is available", () => {
    expect(powerTargetLabel({ basis: "watts", value: 240 })).toBe("240 W");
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

describe("blockLayoutOverlay", () => {
  it("shifts the profile when the layout does not start at t=0", () => {
    const steps = expandBlockLayout(recipe, { ftpWatts: 200 });
    expect(blockLayoutOverlay(steps, 15).xs[0]).toBe(15);
  });

  it("extends the default target before and after an aligned profile", () => {
    expect(
      extendBlockLayoutPowerOverlay({ xs: [30, 40, 40, 50], ys: [200, 200, 100, 100] }, 120, 80)
    ).toEqual({
      xs: [0, 30, 30, 40, 40, 50, 50, 80],
      ys: [120, 120, 200, 200, 100, 100, 120, 120],
    });
  });
});

describe("blockLayoutCadenceOverlay", () => {
  it("uses targets, range midpoints, missing values, and the alignment offset", () => {
    const steps = expandBlockLayout({
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 10 },
          power: { basis: "ftp", value: 0.8 },
          cadence: { target: 95, min: null, max: null },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 20 },
          power: { basis: "ftp", value: 0.6 },
          cadence: { target: null, min: 70, max: 80 },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 5 },
          power: { basis: "ftp", value: 0.5 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "ftp", value: 0.5 },
    });

    expect(blockLayoutCadenceOverlay(steps, 30)).toEqual({
      xs: [30, 40, 40, 60, 60, 65],
      ys: [95, 95, 75, 75, null, null],
    });
  });
});

describe("blockLayoutOverlayFromLaps", () => {
  it("draws prescribed watts on detected window times", () => {
    const steps = expandBlockLayout(recipe, { ftpWatts: 200 });
    expect(
      blockLayoutOverlayFromLaps(
        [
          { start_t: 0, end_t: 40, step_group: null },
          { start_t: 40, end_t: 700, step_group: 0 },
          { start_t: 700, end_t: 940, step_group: 1 },
        ],
        steps
      )
    ).toEqual({
      xs: [40, 700, 700, 940],
      ys: [200, 200, 100, 100],
    });
  });
});

describe("blockLayoutCadenceOverlayFromLaps", () => {
  it("uses detected window times for cadence targets", () => {
    const steps = expandBlockLayout({
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 0.8 },
          cadence: { target: 95, min: null, max: null },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 60 },
          power: { basis: "ftp", value: 0.6 },
          cadence: { target: 70, min: null, max: null },
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "ftp", value: 0.5 },
    });
    expect(
      blockLayoutCadenceOverlayFromLaps(
        [
          { start_t: 10, end_t: 80, step_group: 0 },
          { start_t: 80, end_t: 130, step_group: 1 },
        ],
        steps
      )
    ).toEqual({
      xs: [10, 80, 80, 130],
      ys: [95, 95, 70, 70],
    });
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

  it("scores only samples inside a shifted layout window", () => {
    const steps = expandBlockLayout(recipe, { ftpWatts: 200 });
    const hit = blockLayoutCompliance(
      steps,
      [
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
          t: 610,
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
      ],
      600
    );
    expect(hit).toBe(1);
  });
});

describe("moveLayoutNode", () => {
  it("moves a middle item before the first", () => {
    expect(moveLayoutNode(["a", "b", "c"], 1, 0)).toEqual(["b", "a", "c"]);
  });

  it("moves the first item to the end", () => {
    expect(moveLayoutNode(["a", "b", "c"], 0, 3)).toEqual(["b", "c", "a"]);
  });

  it("is a no-op when the insertion index is the item or the next slot", () => {
    const nodes = ["a", "b", "c"];
    expect(moveLayoutNode(nodes, 1, 1)).toBe(nodes);
    expect(moveLayoutNode(nodes, 1, 2)).toBe(nodes);
  });

  it("clamps an out-of-range insertion index", () => {
    expect(moveLayoutNode(["a", "b"], 0, 99)).toEqual(["b", "a"]);
    expect(moveLayoutNode(["a", "b"], 1, -3)).toEqual(["b", "a"]);
  });

  it("maps a tracked index through the same move", () => {
    expect(movedLayoutIndex(2, 2, 0, 3)).toBe(0);
    expect(movedLayoutIndex(0, 2, 0, 3)).toBe(1);
    expect(movedLayoutIndex(1, 0, 3, 3)).toBe(0);
  });
});
