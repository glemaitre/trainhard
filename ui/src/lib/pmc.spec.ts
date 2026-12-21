import { afterEach, describe, expect, it, vi } from "vitest";
import type { PmcPoint } from "./api";
import { currentPmcPoint } from "./pmc";

function point(day: string, ctl: number): PmcPoint {
  return { day, tss: 0, ctl, atl: 0, tsb: 0 };
}

describe("currentPmcPoint", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("returns null without points", () => {
    expect(currentPmcPoint(undefined)).toBeNull();
    expect(currentPmcPoint([])).toBeNull();
  });

  it("picks the last point at or before today, skipping the forecast tail", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 7, 31));

    const picked = currentPmcPoint([
      point("2026-08-30", 40),
      point("2026-08-31", 41),
      point("2026-09-05", 38),
    ]);

    expect(picked?.day).toBe("2026-08-31");
    expect(picked?.ctl).toBe(41);
  });

  it("returns null when every point is in the future", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 7, 31));

    expect(currentPmcPoint([point("2026-09-01", 40)])).toBeNull();
  });
});
