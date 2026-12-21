import { describe, expect, it } from "vitest";
import { compareCatalogTemplates } from "./templateGroups";

describe("compareCatalogTemplates", () => {
  it("orders endurance families then duration then TSS", () => {
    const rows = [
      { name: "Rhythm - Long", group: "endurance" as const, default_duration_s: 7200, tss: 80 },
      {
        name: "Supra-critical Endurance",
        group: "endurance" as const,
        default_duration_s: 14400,
        tss: 200,
      },
      {
        name: "Base Endurance - Long",
        group: "endurance" as const,
        default_duration_s: 10800,
        tss: 120,
      },
      { name: "Recovery", group: "endurance" as const, default_duration_s: 3600, tss: 20 },
      {
        name: "Critical Endurance - Short",
        group: "endurance" as const,
        default_duration_s: 7200,
        tss: 90,
      },
      {
        name: "Rhythm Interval - Short",
        group: "endurance" as const,
        default_duration_s: 5400,
        tss: 50,
      },
      {
        name: "Base Endurance - Short",
        group: "endurance" as const,
        default_duration_s: 7200,
        tss: 80,
      },
      {
        name: "Critical Endurance - Long",
        group: "endurance" as const,
        default_duration_s: 10800,
        tss: 140,
      },
      { name: "Rhythm - Short", group: "endurance" as const, default_duration_s: 5400, tss: 60 },
    ];
    expect([...rows].sort(compareCatalogTemplates).map((row) => row.name)).toEqual([
      "Recovery",
      "Base Endurance - Short",
      "Base Endurance - Long",
      "Critical Endurance - Short",
      "Critical Endurance - Long",
      "Supra-critical Endurance",
      "Rhythm Interval - Short",
      "Rhythm - Short",
      "Rhythm - Long",
    ]);
  });
});
