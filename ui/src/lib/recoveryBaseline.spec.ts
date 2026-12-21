import { describe, expect, it } from "vitest";
import type { RecoveryDay } from "./api";
import {
  latestRecoveryDay,
  recoveryBaseline,
  recoveryBaselines,
  recoveryDelta,
  recoveryNightCount,
} from "./recoveryBaseline";

function night(date: string, values: Partial<RecoveryDay> = {}): RecoveryDay {
  return {
    date,
    source: "polar",
    sleep_start: null,
    sleep_end: null,
    sleep_duration_s: null,
    sleep_score: null,
    light_sleep_s: null,
    deep_sleep_s: null,
    rem_sleep_s: null,
    hypnogram: null,
    nightly_recharge_status: null,
    ans_charge: null,
    hrv_avg: null,
    beat_to_beat_avg: null,
    overnight_hr_avg: null,
    breathing_rate_avg: null,
    heart_rate_samples: null,
    hrv_samples: null,
    breathing_samples: null,
    steps: null,
    calories: null,
    active_duration_s: null,
    daily_activity_score: null,
    synced_at: null,
    ...values,
  };
}

describe("recoveryBaseline", () => {
  it("averages the other nights in the window", () => {
    const days = [
      night("2026-08-17", { hrv_avg: 40 }),
      night("2026-08-18", { hrv_avg: 50 }),
      night("2026-08-19", { hrv_avg: 60 }),
      night("2026-08-20", { hrv_avg: 100 }),
    ];

    expect(recoveryBaseline(days, "hrv_avg", "2026-08-20")).toBe(50);
    expect(recoveryBaseline(days, "hrv_avg")).toBe(62.5);
  });

  it("skips nights missing the metric and waits for three of them", () => {
    const days = [
      night("2026-08-18", { hrv_avg: 40, sleep_score: 70 }),
      night("2026-08-19", { hrv_avg: 50 }),
      night("2026-08-20", { hrv_avg: 60, sleep_score: 80 }),
    ];

    expect(recoveryBaseline(days, "hrv_avg")).toBe(50);
    expect(recoveryNightCount(days, "sleep_score")).toBe(2);
    expect(recoveryBaseline(days, "sleep_score")).toBeNull();
    expect(recoveryBaselines(days)).toEqual({ hrv_avg: 50 });
  });
});

describe("recoveryDelta", () => {
  it("reads a rise as good for HRV and bad for overnight heart rate", () => {
    expect(recoveryDelta(60, 50, "hrv_avg")).toEqual({ direction: "up", tone: "good" });
    expect(recoveryDelta(40, 50, "hrv_avg")).toEqual({ direction: "down", tone: "bad" });
    expect(recoveryDelta(56, 50, "overnight_hr_avg")).toEqual({
      direction: "up",
      tone: "bad",
    });
    expect(recoveryDelta(44, 50, "breathing_rate_avg")).toEqual({
      direction: "down",
      tone: "good",
    });
  });

  it("says nothing without a baseline or on the usual level", () => {
    expect(recoveryDelta(60, null, "hrv_avg")).toBeNull();
    expect(recoveryDelta(null, 50, "hrv_avg")).toBeNull();
    expect(recoveryDelta(50, 50, "hrv_avg")).toBeNull();
  });
});

describe("latestRecoveryDay", () => {
  it("picks the most recent night whatever the order", () => {
    const days = [night("2026-08-18"), night("2026-08-20"), night("2026-08-19")];

    expect(latestRecoveryDay(days)?.date).toBe("2026-08-20");
    expect(latestRecoveryDay([])).toBeNull();
  });
});
