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
  overnight_hr_avg: 52.4,
  breathing_rate_avg: 13.2,
  steps: 8421,
  calories: 2100,
  active_duration_s: 5400,
  daily_activity_score: 80.5,
  synced_at: null,
};

describe("RecoveryDayCards", () => {
  it("shows recharge metrics in overview and keeps the hypnogram behind See more", async () => {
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
    expect(wrapper.findAll(".overview-stats .stat-big")).toHaveLength(4);
    expect(wrapper.find('[aria-label="ANS charge definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="HRV definition"]').exists()).toBe(true);
    expect(wrapper.find(".hypnogram").exists()).toBe(false);
    expect(wrapper.find("#block-overview-sleep").exists()).toBe(false);

    await wrapper.get(".more").trigger("click");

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
  });
});
