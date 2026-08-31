import { describe, expect, it } from "vitest";
import { metricWindowStats } from "./metricWindowStats";

describe("metricWindowStats", () => {
  it("summarizes the full series when no range is set", () => {
    const stats = metricWindowStats([0, 1, 2, 3], [10, 20, 30, 40], null);

    expect(stats).toEqual({
      min: 10,
      max: 40,
      mean: 25,
      median: 25,
      std: Math.sqrt(125),
      durationS: 3,
    });
  });

  it("clips to the selected window and skips gaps", () => {
    const stats = metricWindowStats([0, 10, 20, 30], [100, null, 200, 300], {
      start: 10,
      end: 30,
    });

    expect(stats.min).toBe(200);
    expect(stats.max).toBe(300);
    expect(stats.mean).toBe(250);
    expect(stats.median).toBe(250);
    expect(stats.durationS).toBe(20);
  });
});
