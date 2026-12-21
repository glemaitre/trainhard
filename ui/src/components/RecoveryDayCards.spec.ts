import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RecoveryDayCards from "./RecoveryDayCards.vue";
import type { RecoveryDay } from "../lib/api";

const day: RecoveryDay = {
  date: "2026-08-20",
  source: "polar",
  sleep_start: "2026-08-19T23:10:00+02:00",
  sleep_end: "2026-08-20T07:10:00+02:00",
  sleep_duration_s: 28800,
  sleep_score: 82.4,
  light_sleep_s: 12000,
  deep_sleep_s: 8000,
  rem_sleep_s: 7000,
  hypnogram: { "23:10": 2, "00:10": 4, "02:40": 3, "06:40": 1 },
  nightly_recharge_status: 3,
  ans_charge: 1.7,
  hrv_avg: 48.3,
  beat_to_beat_avg: 816,
  overnight_hr_avg: 52.4,
  breathing_rate_avg: 13.2,
  heart_rate_samples: { "23:15": 54, "23:20": 52, "23:25": 51 },
  hrv_samples: { "23:40": 45, "23:45": 48, "23:50": 50 },
  breathing_samples: { "23:40": 13.4, "23:45": 13.2, "23:50": 13.1 },
  steps: 8421,
  calories: 2100,
  active_duration_s: 5400,
  daily_activity_score: 80.5,
  synced_at: null,
};

describe("RecoveryDayCards", () => {
  it("shows recharge metrics in overview with the sleep detail already unfolded", () => {
    const wrapper = mount(RecoveryDayCards, { props: { day } });
    expect(wrapper.text()).toContain("Sleep score");
    expect(wrapper.text()).toContain("82.4");
    expect(wrapper.text()).toContain("1.7");
    expect(wrapper.text()).toContain("48.3 ms");
    expect(wrapper.text()).toContain("52.4 bpm");
    expect(wrapper.text()).toContain("13.2 /min");
    expect(wrapper.find('[aria-label="Nightly Recharge: compromised (3 of 6)"]').exists()).toBe(
      true
    );
    expect(wrapper.get(".overview-stats").attributes("aria-label")).toBe("Recovery summary");
    expect(wrapper.findAll(".gauges .metric-gauge")).toHaveLength(2);
    expect(wrapper.findAll(".overview-stats .stat-big")).toHaveLength(5);
    expect(wrapper.text()).toContain("816 ms");
    expect(wrapper.find('[aria-label="Beat-to-beat definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="ANS charge definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="HRV definition"]').exists()).toBe(true);
    expect(wrapper.get(".more .text").text()).toBe("See less");

    expect(wrapper.get("#block-overview-sleep h2").text()).toBe("Sleep");
    expect(wrapper.findAll(".hypnogram .stage")).toHaveLength(4);
    expect(wrapper.get(".hypnogram .axis").text()).toContain("23:10");
    expect(wrapper.get(".hypnogram .axis").text()).toContain("07:10");
    expect(wrapper.findAll(".stages tr")).toHaveLength(1);
    expect(wrapper.findAll(".stages td")).toHaveLength(4);
    expect(wrapper.findAll(".swatch.light, .swatch.deep, .swatch.rem, .swatch.awake")).toHaveLength(
      4
    );
    expect(wrapper.get(".stages").text()).toContain("Light");
    expect(wrapper.get(".stages").text()).toContain("Deep");
    expect(wrapper.get(".stages").text()).toContain("REM");
    expect(wrapper.get(".stages").text()).toContain("Awake");
    expect(wrapper.get(".stages").text()).toContain("30:00");
    expect(wrapper.findAllComponents({ name: "MetricChart" })).toHaveLength(3);
    expect(wrapper.findAll(".overview-section .resize-handle")).toHaveLength(3);
    expect(wrapper.get("#block-overview-heart-rate h2").text()).toBe("Heart rate");
    expect(wrapper.get("#block-overview-hrv h2").text()).toBe("Heart rate variability");
    expect(wrapper.get("#block-overview-breathing h2").text()).toBe("Breathing rate");
  });

  it("brackets the usual level behind each stat and points at the direction", () => {
    const wrapper = mount(RecoveryDayCards, {
      props: {
        day,
        baselines: {
          sleep_score: 78,
          hrv_avg: 51,
          overnight_hr_avg: 52.4,
          sleep_duration_s: 25200,
        },
      },
    });

    const sleep = wrapper.findAll(".overview-stats .stat-big")[0];
    expect(sleep.get(".baseline").text()).toBe("(7h00)");
    expect(sleep.get(".delta").classes()).toEqual(expect.arrayContaining(["fa-caret-up", "good"]));

    // HRV under its usual level reads badly; a heart rate on it says nothing.
    const hrv = wrapper.findAll(".overview-stats .stat-big")[1];
    expect(hrv.get(".baseline").text()).toBe("(51)");
    expect(hrv.get(".delta").classes()).toEqual(expect.arrayContaining(["fa-caret-down", "bad"]));
    const overnightHr = wrapper.findAll(".overview-stats .stat-big")[3];
    expect(overnightHr.get(".baseline").text()).toBe("(52)");
    expect(overnightHr.find(".delta").exists()).toBe(false);

    // Beat-to-beat has no baseline yet, so it stays a bare number.
    expect(wrapper.findAll(".overview-stats .stat-big")[2].find(".baseline").exists()).toBe(false);

    const sleepScoreGauge = wrapper.findAll(".gauges .metric-gauge")[0];
    expect(sleepScoreGauge.get(".baseline").text()).toBe("(78)");
    expect(wrapper.findAll(".gauges .metric-gauge")[1].find(".baseline").exists()).toBe(false);
  });

  it("leaves the brackets out until a baseline is known", () => {
    const wrapper = mount(RecoveryDayCards, { props: { day } });

    expect(wrapper.find(".baseline").exists()).toBe(false);
    expect(wrapper.find(".delta").exists()).toBe(false);
  });

  it("shows an empty state for unavailable overnight series", () => {
    const wrapper = mount(RecoveryDayCards, {
      props: {
        day: {
          ...day,
          heart_rate_samples: null,
          hrv_samples: null,
          breathing_samples: null,
        },
      },
    });

    expect(wrapper.findAllComponents({ name: "MetricChart" })).toHaveLength(0);
    expect(wrapper.findAll(".overview-section .empty")).toHaveLength(3);
  });
});
