import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { RecoveryDay } from "../lib/api";
import type { TimeWindow } from "../lib/timeWindow";
import ProfileRecoveryCard from "./ProfileRecoveryCard.vue";

function night(date: string, values: Partial<RecoveryDay> = {}): RecoveryDay {
  return { date, source: "polar", ...values } as RecoveryDay;
}

function mountCard(days: RecoveryDay[], window: TimeWindow = { preset: "1m" }) {
  return mount(ProfileRecoveryCard, { props: { days, window } });
}

describe("ProfileRecoveryCard", () => {
  it("averages every metric over the window and counts the nights behind it", () => {
    const wrapper = mountCard([
      night("2026-08-18", { sleep_score: 80, hrv_avg: 50, sleep_duration_s: 25200 }),
      night("2026-08-19", { sleep_score: 84, hrv_avg: 52, sleep_duration_s: 28800 }),
      night("2026-08-20", { sleep_score: 82, hrv_avg: 54 }),
    ]);

    const rows = wrapper
      .findAll("tbody tr")
      .map((row) => row.findAll("th, td").map((c) => c.text()));
    expect(rows).toContainEqual(["Sleep score", "82", "3"]);
    expect(rows).toContainEqual(["HRV", "52 ms", "3"]);
    // Two nights is below the three a usual level needs, so no average yet.
    expect(rows).toContainEqual(["Sleep", "—", "2"]);
    expect(rows).toContainEqual(["Beat-to-beat", "—", "0"]);
  });

  it("says so when the window holds no night", () => {
    const wrapper = mountCard([]);

    expect(wrapper.find("table").exists()).toBe(false);
    expect(wrapper.get(".state-line").text()).toContain("No recovery nights");
  });

  it("picks the window from its header", async () => {
    const wrapper = mountCard([]);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.findAll(".segment")[1].trigger("click");

    expect(wrapper.emitted("update:window")?.[0]).toEqual([{ preset: "3m" }]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });
});
