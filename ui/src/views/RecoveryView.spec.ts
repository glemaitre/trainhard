import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it, vi } from "vitest";
import RecoveryView from "./RecoveryView.vue";
import { api, type RecoveryDay } from "../lib/api";

const day: RecoveryDay = {
  date: "2026-08-20",
  source: "polar",
  sleep_start: null,
  sleep_end: null,
  sleep_duration_s: 28800,
  sleep_score: 82.4,
  light_sleep_s: 12000,
  deep_sleep_s: 8000,
  rem_sleep_s: 7000,
  hypnogram: { "23:10": 2 },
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

async function mountView() {
  vi.spyOn(api, "recoveryDay").mockResolvedValue(day);
  vi.spyOn(api, "athlete").mockResolvedValue({
    athlete_id: "a1",
    first_name: "Ada",
    last_name: "Lovelace",
  } as never);

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: "/athletes/:athleteId/recovery/:date",
        name: "recovery-day",
        component: RecoveryView,
      },
      { path: "/athletes/:athleteId", component: { template: "<div />" } },
    ],
  });
  await router.push("/athletes/a1/recovery/2026-08-20");
  await router.isReady();

  const wrapper = mount(RecoveryView, {
    props: { athleteId: "a1", date: "2026-08-20" },
    global: { plugins: [router] },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("RecoveryView", () => {
  it("wraps the day in the workspace shell with a back control, title and date", async () => {
    const { wrapper } = await mountView();

    expect(wrapper.get(".bar-title").text()).toContain("Recovery");
    expect(wrapper.get(".bar-title-icon").classes()).toContain("fa-moon");
    expect(wrapper.get(".bar-detail").text()).toBe("Thu, Aug 20, 2026");
    expect(wrapper.get(".bar-back").attributes("aria-label")).toBe("Back");
    expect(wrapper.get("#card-overview").isVisible()).toBe(true);
  });

  it("returns to the athlete calendar from the back control", async () => {
    const { wrapper, router } = await mountView();

    await wrapper.get(".bar-back").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/athletes/a1?section=planning#forecasting");
  });
});
