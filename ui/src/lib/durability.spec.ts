import { describe, expect, it } from "vitest";
import type { DurabilityLevel } from "./api";
import {
  durabilityLevelLabel,
  durabilityMapValue,
  durabilityMethodPoints,
  durabilityMethodValue,
  formatPercent,
  isBelowFreshThreshold,
  percentOfFresh,
  rampColors,
} from "./durability";
import { MAP_FROM_FTP_RATIO } from "./zones";

function level(
  after: number,
  points: Record<number, number>,
  ftpFields: Partial<DurabilityLevel["ftp"]> = {},
  mapPower: number | null = null
): DurabilityLevel {
  return {
    after,
    ride_count: 5,
    points: Object.entries(points).map(([duration_s, max_power]) => ({
      duration_s: Number(duration_s),
      max_power,
      best_day: null,
    })),
    ftp: {
      fit_points: [],
      ftp_20min: null,
      ftp_60min: null,
      cp2: null,
      ftp_cp2: null,
      cp3: null,
      ftp_cp3: null,
      fit_min_s: 180,
      fit_max_s: 1200,
      cp_to_ftp_ratio: MAP_FROM_FTP_RATIO,
      ...ftpFields,
    },
    map:
      mapPower == null
        ? null
        : {
            slope: -1,
            intercept: 1,
            r_squared: 1,
            residual_sd: 0,
            fit_points: [],
            candidates: [],
            map_power: mapPower,
            map_duration_s: 300,
            fit_min_s: 600,
            fit_max_s: 14400,
            candidate_min_s: 180,
            candidate_max_s: 420,
          },
  };
}

describe("durability helpers", () => {
  it("formats level labels and missing percentages", () => {
    expect(durabilityLevelLabel(0, false)).toBe("Fresh");
    expect(durabilityLevelLabel(500, false)).toBe("≥500 kJ");
    expect(durabilityLevelLabel(5, true)).toBe("≥5 kJ/kg");
    expect(formatPercent(percentOfFresh(300, 288))).toBe("96%");
    expect(formatPercent(percentOfFresh(300, null))).toBe("—");
    expect(formatPercent(percentOfFresh(null, 288))).toBe("—");
    expect(isBelowFreshThreshold(89.9)).toBe(true);
    expect(isBelowFreshThreshold(90)).toBe(false);
    expect(isBelowFreshThreshold(null)).toBe(false);
  });

  it("reads the FTP method and both MAP methods", () => {
    const row = level(500, {}, { ftp_20min: 300, ftp_60min: 316 }, 400);

    expect(durabilityMethodValue(row, "ftp_20min")).toBe(300);
    expect(durabilityMethodValue(row, "ftp_cp2")).toBeNull();
    expect(durabilityMapValue(row, "estimate", "ftp_20min")).toBe(400);
    expect(durabilityMapValue(row, "ftp", "ftp_60min")).toBeCloseTo(316 / 0.79);
    expect(durabilityMapValue(level(500, {}), "ftp", "ftp_60min")).toBeNull();
  });

  it("stops a method line where the method has no value", () => {
    const levels = [
      level(0, {}, { ftp_20min: 100, ftp_60min: 200 }, 300),
      level(500, {}, { ftp_20min: 90 }, 280),
      level(1000, {}, { ftp_20min: 80, ftp_60min: 150 }, 250),
    ];

    expect(durabilityMethodPoints(levels, "ftp_20min")).toEqual([
      { x: 0, y: 100 },
      { x: 500, y: 90 },
      { x: 1000, y: 80 },
    ]);
    expect(durabilityMethodPoints(levels, "ftp_60min")).toEqual([{ x: 0, y: 200 }]);
    expect(durabilityMethodPoints(levels, "map")).toEqual([
      { x: 0, y: 300 },
      { x: 500, y: 280 },
      { x: 1000, y: 250 },
    ]);
  });

  it("ramps colors from the brand color to dark", () => {
    expect(rampColors("#ff6600", "#0f172a", 3)).toEqual(["#ff6600", "#873f15", "#0f172a"]);
    expect(rampColors("#ff6600", "#0f172a", 1)).toEqual(["#ff6600"]);
    expect(rampColors("rgb(255, 102, 0)", "rgb(0, 0, 0)", 2)).toEqual(["#ff6600", "#000000"]);
    expect(rampColors("", "", 2)).toEqual(["transparent", "transparent"]);
  });
});
