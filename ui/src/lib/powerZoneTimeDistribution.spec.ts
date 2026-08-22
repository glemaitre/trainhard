import { describe, expect, it } from "vitest";
import { computePowerZoneTimes } from "./powerZoneTimeDistribution";
import type { TrackPoint, ZoneRow } from "./api";

const zones: ZoneRow[] = [
  { minimum: 0, maximum: 150, label: "Endurance" },
  { minimum: 150, maximum: 250, label: "Tempo" },
];

function pt(t: number, power: number): TrackPoint {
  return {
    t,
    d: null,
    lat: null,
    lng: null,
    alt: null,
    speed: null,
    power,
    hr: null,
    cadence: null,
    temp: null,
  };
}

describe("computePowerZoneTimes", () => {
  it("splits consecutive samples by power zone", () => {
    const points: TrackPoint[] = [pt(0, 100), pt(10, 200), pt(25, 200)];
    const { rows, totalSeconds } = computePowerZoneTimes(points, zones);
    expect(totalSeconds).toBe(25);
    const byLabel = Object.fromEntries(rows.map((r) => [r.name, r.seconds]));
    expect(byLabel.Endurance).toBe(10);
    expect(byLabel.Tempo).toBe(15);
  });

  it("returns no rows without zones", () => {
    expect(computePowerZoneTimes([pt(0, 100)], []).rows).toEqual([]);
  });
});
