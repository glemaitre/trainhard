import { describe, expect, it } from "vitest";
import { meanMaxCurve } from "./meanMax";

describe("meanMaxCurve", () => {
  it("returns the plateau value for a constant series", () => {
    const samples = Array.from({ length: 10 }, (_, i) => ({ t: i, v: 90 }));
    expect(meanMaxCurve(samples, [1, 5])).toEqual([
      { duration_s: 1, max_value: 90 },
      { duration_s: 5, max_value: 90 },
    ]);
  });

  it("picks the best window when the series spikes", () => {
    const samples = [
      { t: 0, v: 10 },
      { t: 1, v: 10 },
      { t: 2, v: 100 },
      { t: 3, v: 100 },
      { t: 4, v: 10 },
    ];
    const one = meanMaxCurve(samples, [1]);
    const two = meanMaxCurve(samples, [2]);
    expect(one[0].max_value).toBe(100);
    expect(two[0].max_value).toBe(100);
  });

  it("returns nothing without samples", () => {
    expect(meanMaxCurve([])).toEqual([]);
  });
});
