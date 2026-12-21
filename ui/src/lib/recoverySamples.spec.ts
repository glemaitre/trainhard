import { describe, expect, it } from "vitest";
import { recoverySampleSeries } from "./recoverySamples";

describe("recoverySampleSeries", () => {
  it("converts wall-clock samples to elapsed seconds across midnight", () => {
    expect(
      recoverySampleSeries({ "00:10": 51, "23:15": 54, "23:20": 52 }, "2026-08-19T23:10:00+02:00")
    ).toEqual({
      xs: [5 * 60, 10 * 60, 60 * 60],
      ys: [54, 52, 51],
    });
  });

  it("uses the first sample as the anchor when sleep onset is unavailable", () => {
    expect(recoverySampleSeries({ "01:00": 48, "01:05": 50 }, null)).toEqual({
      xs: [0, 5 * 60],
      ys: [48, 50],
    });
  });

  it("ignores invalid times and returns an empty series without samples", () => {
    expect(recoverySampleSeries({ invalid: 10, "01:00": Number.NaN }, "23:00")).toEqual({
      xs: [],
      ys: [],
    });
    expect(recoverySampleSeries(null, null)).toEqual({ xs: [], ys: [] });
  });
});
