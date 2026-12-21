import { describe, expect, it } from "vitest";
import type { TrackPoint } from "./api";
import {
  distanceAtTime,
  forwardFill,
  interpolateAt,
  prepareTrackSeries,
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
