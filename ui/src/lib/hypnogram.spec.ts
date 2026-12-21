import { describe, expect, it } from "vitest";
import { buildHypnogram, SLEEP_STAGES, stageDurationS } from "./hypnogram";

describe("buildHypnogram", () => {
  it("returns null without entries", () => {
    expect(buildHypnogram(null, null, null)).toBeNull();
    expect(buildHypnogram({}, "2026-08-19T23:00:00+02:00", null)).toBeNull();
  });

  it("sizes segments by duration and wraps past midnight", () => {
    const night = buildHypnogram(
      { "23:00:00": 3, "00:00:00": 4, "01:00:00": 2 },
      "2026-08-19T23:00:00+02:00",
      "2026-08-20T02:00:00+02:00"
    );

    expect(night?.totalS).toBe(3 * 3600);
    expect(night?.segments).toEqual([
      { stage: 3, label: "Light", startS: 0, durationS: 3600, startLabel: "23:00" },
      { stage: 4, label: "Deep", startS: 3600, durationS: 3600, startLabel: "00:00" },
      { stage: 2, label: "REM", startS: 7200, durationS: 3600, startLabel: "01:00" },
    ]);
    expect(night?.startLabel).toBe("23:00");
    expect(night?.endLabel).toBe("02:00");
  });

  it("marks whole hours between onset and wake", () => {
    const night = buildHypnogram(
      { "23:20": 3, "00:40": 4 },
      "2026-08-19T23:20:00+02:00",
      "2026-08-20T01:10:00+02:00"
    );

    expect(night?.ticks).toEqual([
      { atS: 40 * 60, label: "00:00" },
      { atS: 100 * 60, label: "01:00" },
    ]);
  });

  it("falls back to the first entry and a trailing gap when sleep bounds are missing", () => {
    const night = buildHypnogram({ "22:00": 3, "22:30": 4 }, null, null);

    expect(night?.startLabel).toBe("22:00");
    expect(night?.endLabel).toBe("23:00");
    expect(night?.segments.at(-1)?.durationS).toBe(30 * 60);
  });
});

describe("stageDurationS", () => {
  it("sums a stage across the night", () => {
    const night = buildHypnogram(
      { "23:00": 3, "23:30": 1, "00:00": 4, "01:00": 1 },
      "2026-08-19T23:00:00+02:00",
      "2026-08-20T02:00:00+02:00"
    );

    expect(stageDurationS(night, SLEEP_STAGES.awake)).toBe(90 * 60);
    expect(stageDurationS(night, SLEEP_STAGES.light)).toBe(30 * 60);
    expect(stageDurationS(null, SLEEP_STAGES.awake)).toBeNull();
  });
});
