import { describe, expect, it } from "vitest";
import { fmtChartDistance, fmtChartTime } from "./metrics";

describe("fmtChartTime", () => {
  it("uses minutes until an hour has elapsed", () => {
    expect(fmtChartTime(0)).toBe("0m");
    expect(fmtChartTime(90)).toBe("1m");
    expect(fmtChartTime(3600)).toBe("1:00");
  });
});

describe("fmtChartDistance", () => {
  it("labels metres as compact kilometres", () => {
    expect(fmtChartDistance(0)).toBe("0.0 km");
    expect(fmtChartDistance(1250)).toBe("1.3 km");
    expect(fmtChartDistance(12500)).toBe("13 km");
  });
});
