import { describe, expect, it } from "vitest";
import {
  afterWorkToLevel,
  clampAfterWorkToMax,
  effortLevels,
  effortQueryParams,
  levelToAfterWork,
  snapAfterWork,
  thinEffortLabelIndices,
} from "./effort";

describe("effort levels", () => {
  it("builds discrete kJ and kJ/kg levels up to max work", () => {
    expect(effortLevels(2300, false)).toEqual([0, 500, 1000, 1500, 2000]);
    expect(effortLevels(23, true)).toEqual([0, 5, 10, 15, 20]);
    expect(effortLevels(0, false)).toEqual([0]);
    expect(effortLevels(null, true)).toEqual([0]);
  });

  it("snaps afterWork between kJ and kJ/kg using the weight", () => {
    expect(levelToAfterWork(1500, false, 72.4)).toBe(1500);
    expect(levelToAfterWork(15, true, 72.4)).toBe(1086);
    expect(afterWorkToLevel(1086, true, 72.4)).toBe(15);

    // 1,500 kJ is 20.7 kJ/kg, snapped to the nearest 5 kJ/kg level.
    expect(snapAfterWork(1500, true, 72.4)).toBe(1448);
    // Back to watts: 1,448 kJ snaps to the nearest 500 kJ level.
    expect(snapAfterWork(1448, false, 72.4)).toBe(1500);
    expect(snapAfterWork(1448, true, null)).toBe(0);
  });

  it("clamps a level down to the window max work", () => {
    expect(clampAfterWorkToMax(1500, 1200, false, 72.4)).toBe(1000);
    expect(clampAfterWorkToMax(1500, 2000, false, 72.4)).toBeNull();
    expect(clampAfterWorkToMax(0, 0, false, 72.4)).toBeNull();
  });

  it("sends the work unit parameter, including zero kJ/kg for the scale", () => {
    expect(effortQueryParams(0, false)).toEqual({});
    expect(effortQueryParams(1500, false)).toEqual({ afterKj: 1500 });
    expect(effortQueryParams(0, true)).toEqual({ afterKjPerKg: 0 });
    expect(effortQueryParams(15, true)).toEqual({ afterKjPerKg: 15 });
  });

  it("thins labels to first, last, selected plus evenly spaced others", () => {
    expect([...thinEffortLabelIndices(4, 2)].sort((a, b) => a - b)).toEqual([0, 1, 2, 3]);

    const labels = [...thinEffortLabelIndices(11, 3)].sort((a, b) => a - b);
    expect(labels).toContain(0);
    expect(labels).toContain(10);
    expect(labels).toContain(3);
    expect(labels.length).toBeLessThanOrEqual(5);
    expect(labels).toEqual([0, 3, 7, 10]);

    const end = [...thinEffortLabelIndices(13, 12)].sort((a, b) => a - b);
    expect(end).toContain(12);
    expect(end.length).toBeLessThanOrEqual(5);
  });
});
