import { describe, expect, it } from "vitest";
import {
  defaultGroup,
  fmtZonePower,
  heartRateZoneRowsFromMax,
  POWER_ZONE_ROWS,
  powerZoneRowsFromMap,
  sortedZoneRows,
  zoneWattBounds,
} from "./zones";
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

describe("date-effective absolute zones", () => {
  it("builds Grappe power zones from MAP", () => {
    const rows = powerZoneRowsFromMap(400);
    expect(rows).toHaveLength(7);
    expect(rows[0]).toMatchObject({ minimum: 0, maximum: 200 });
    expect(rows[6]).toMatchObject({ minimum: 720, maximum: 0 });
  });

  it("builds the five significant ESIE heart-rate zones from HRmax", () => {
    const rows = heartRateZoneRowsFromMax(200);
    expect(rows).toHaveLength(5);
    expect(rows[0]).toMatchObject({ minimum: 0, maximum: 150 });
    expect(rows[4]).toMatchObject({ minimum: 192, maximum: 200 });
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

describe("Coggan and Grappe specs", () => {
  it("defines seven paired zones", () => {
    expect(POWER_ZONE_ROWS.map((r) => r.coggan.key)).toEqual([
      "Z1",
      "Z2",
      "Z3",
      "Z4",
      "Z5",
      "Z6",
      "Z7",
    ]);
    expect(POWER_ZONE_ROWS.map((r) => r.grappe.key)).toEqual([
      "I1",
      "I2",
      "I3",
      "I4",
      "I5",
      "I6",
      "I7",
    ]);
  });

  it("converts percent bounds to watts or watts per kilogram", () => {
    const tempo = POWER_ZONE_ROWS[2].coggan;
    expect(zoneWattBounds(tempo, 250).min).toBeCloseTo(0.76 * 250);
    expect(zoneWattBounds(tempo, 250).max).toBeCloseTo(0.9 * 250);
    expect(fmtZonePower(tempo, 250)).toBe("190–225 W");
    expect(fmtZonePower(POWER_ZONE_ROWS[0].coggan, 250)).toBe("<138 W");
    expect(fmtZonePower(tempo, 250, true, 50)).toBe("3.80–4.50 W/kg");
  });
});
