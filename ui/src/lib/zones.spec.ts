import { describe, expect, it } from "vitest";
import { defaultGroup, sortedZoneRows } from "./zones";
import type { ZoneGroup } from "./api";

describe("defaultGroup", () => {
  it("prefers workoutTypeId 0", () => {
    const groups: ZoneGroup[] = [
      { workoutTypeId: 2, zones: [] },
      { workoutTypeId: 0, zones: [{ minimum: 0, maximum: 100, label: "Z1" }] },
    ];
    expect(defaultGroup(groups)?.workoutTypeId).toBe(0);
  });

  it("returns null when empty", () => {
    expect(defaultGroup([])).toBeNull();
  });
});

describe("sortedZoneRows", () => {
  it("sorts by minimum without mutating the input", () => {
    const zones = [
      { minimum: 200, maximum: 250, label: "Z2" },
      { minimum: 100, maximum: 200, label: "Z1" },
    ];
    expect(sortedZoneRows(zones).map((z) => z.label)).toEqual(["Z1", "Z2"]);
    expect(zones[0].label).toBe("Z2");
  });
});
