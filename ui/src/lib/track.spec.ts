import { describe, expect, it } from "vitest";
import type { TrackPoint } from "./api";
import {
  distanceAtTime,
  forwardFill,
  interpolateAt,
  prepareTrackSeries,
  rollingMean,
  timeAtDistance,
} from "./track";

function pt(t: number, d: number | null): TrackPoint {
  return {
    t,
    d,
    lat: null,
    lng: null,
    alt: null,
    speed: null,
    power: null,
    hr: null,
    cadence: null,
    temp: null,
  };
}

describe("forwardFill", () => {
  it("carries the last known sample and starts at 0", () => {
    expect(forwardFill([null, 10, null, 40])).toEqual([0, 10, 10, 40]);
  });
});

describe("interpolateAt", () => {
  it("interpolates between samples and clamps to the ends", () => {
    expect(interpolateAt([0, 10, 20], [0, 100, 200], 5)).toBe(50);
    expect(interpolateAt([0, 10], [0, 100], -1)).toBe(0);
    expect(interpolateAt([0, 10], [0, 100], 11)).toBe(100);
  });

  it("uses the earlier sample on a plateau", () => {
    expect(interpolateAt([0, 10, 10, 20], [0, 50, 80, 100], 10)).toBe(50);
  });
});

describe("prepareTrackSeries", () => {
  it("builds aligned columns and forward-fills distance once", () => {
    const series = prepareTrackSeries([pt(0, 0), pt(10, null), pt(20, 200)]);
    expect(series.times).toEqual([0, 10, 20]);
    expect(series.distanceSamples).toEqual([0, null, 200]);
    expect(series.distances).toEqual([0, 0, 200]);
    expect(series.hasDistance).toBe(true);
  });
});

describe("rollingMean", () => {
  it("averages trailing 5s and 30s windows over 1 Hz samples", () => {
    const xs = Array.from({ length: 10 }, (_, i) => i);
    const ys = xs.map((value) => value * 10);

    expect(rollingMean(xs, ys, 1)).toEqual(ys);
    expect(rollingMean(xs, ys, 5)).toEqual([0, 5, 10, 15, 20, 30, 40, 50, 60, 70]);
    expect(rollingMean(xs, ys, 30)).toEqual([0, 5, 10, 15, 20, 25, 30, 35, 40, 45]);
  });

  it("preserves null dropouts instead of smearing the previous sample", () => {
    expect(rollingMean([0, 1, 2, 3], [10, null, null, 20], 5)).toEqual([10, null, null, 15]);
    expect(rollingMean([0, 1, 2], [10, null, 20], 2)).toEqual([10, null, 20]);
  });

  it("normalizes non-finite samples to null for every window", () => {
    expect(rollingMean([0, 1, 2], [10, Number.NaN, 20], 1)).toEqual([10, null, 20]);
    expect(rollingMean([0, 1, 2], [10, Number.NaN, 20], 5)).toEqual([10, null, 15]);
  });

  it("does not include a sample just outside the window due to float timestamps", () => {
    expect(rollingMean([0, 1, 2, 3, 4, 5.1], [10, 10, 10, 10, 10, 20], 5)).toEqual([
      10, 10, 10, 10, 10, 12,
    ]);
  });
});

describe("distanceAtTime / timeAtDistance", () => {
  const points = [pt(0, 0), pt(10, 100), pt(20, null), pt(30, 300)];

  it("maps time onto forward-filled distance", () => {
    expect(distanceAtTime(points, 5)).toBe(50);
    expect(distanceAtTime(points, 20)).toBe(100);
    expect(distanceAtTime(points, 25)).toBe(200);
  });

  it("inverts that mapping so a cursor can stay in seconds", () => {
    expect(timeAtDistance(points, 50)).toBe(5);
    expect(timeAtDistance(points, 200)).toBe(25);
  });
});
