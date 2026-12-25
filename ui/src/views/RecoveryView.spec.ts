import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecoveryView from "./RecoveryView.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import { usePowerUnit } from "../composables/usePowerUnit";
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
  beat_to_beat_avg: 816,
  overnight_hr_avg: 52.4,
  breathing_rate_avg: 13.2,
  heart_rate_samples: null,
  hrv_samples: null,
  breathing_samples: null,
  steps: 8421,
  calories: 2100,
  active_duration_s: 5400,
  daily_activity_score: 80.5,
  synced_at: null,
};

/** A night in the month before the one on screen, for the rolling baseline. */
function priorNight(date: string, values: Partial<RecoveryDay>): RecoveryDay {
  return { ...day, date, ...values };
}

interface MountOptions {
  attach?: boolean;
  month?: RecoveryDay[];
}

async function mountView({ attach = false, month = [day] }: MountOptions = {}) {
  vi.spyOn(api, "recoveryDay").mockResolvedValue(day);
  vi.spyOn(api, "recoveryDays").mockResolvedValue(month);
  vi.spyOn(api, "athletePmc").mockResolvedValue({ points: [] } as never);
  vi.spyOn(api, "effectiveThresholds").mockResolvedValue({
    ftp: null,
    map: null,
    hr_max: null,
    weight_kg: null,
  });
  vi.spyOn(api, "athlete").mockResolvedValue({
    athlete_id: "a1",
    first_name: "Ada",
    last_name: "Lovelace",
    map_watts: 320,
    ftp_watts: 250,
    hr_max_bpm: null,
    weight_kg: 72.4,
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
    ...(attach ? { attachTo: document.body } : {}),
  });
  await flushPromises();
  return { wrapper, router };
}

afterEach(() => {
  usePowerUnit().perKg.value = false;
});

describe("RecoveryView", () => {
  it("passes current weight and the shared unit to workspace stats", async () => {
    usePowerUnit().perKg.value = true;
    const { wrapper } = await mountView();

    const stats = wrapper.getComponent(WorkspaceStatsPane);
    expect(stats.props("perKg")).toBe(true);
    expect(stats.props("weightKg")).toBe(72.4);
    expect(stats.text()).toContain("4.42 W/kg");
    expect(stats.text()).toContain("3.45 W/kg");
  });

  it("wraps the day in the workspace shell with a back control, title and date", async () => {
    const { wrapper } = await mountView();

    expect(wrapper.get(".bar-title").text()).toContain("Recovery");
    expect(wrapper.get(".bar-title-icon").classes()).toContain("fa-moon");
    expect(wrapper.get(".bar-detail").text()).toBe("Thu, Aug 20, 2026");
    expect(wrapper.get(".bar-back").attributes("aria-label")).toBe("Back");
    expect(wrapper.get("#card-overview").isVisible()).toBe(true);
  });

  it("lists every overview section in the panel and opens the one that is picked", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    // Attached: the panel scrolls to its target through `document`.
    const { wrapper } = await mountView({ attach: true });

    const items = wrapper.findAll(".panel-item");
    expect(items.map((item) => item.text())).toEqual([
      "Overview",
      "Sleep",
      "Heart rate",
      "Heart rate variability",
      "Breathing rate",
    ]);

    await items[4].trigger("click");
    await flushPromises();

    expect(wrapper.get("#block-overview-breathing h2").text()).toBe("Breathing rate");
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("shows last-month recovery usual levels in the key stats", async () => {
    const { wrapper } = await mountView({
      month: [
        day,
        priorNight("2026-08-19", { hrv_avg: 60 }),
        priorNight("2026-08-18", { hrv_avg: 60 }),
        priorNight("2026-08-17", { hrv_avg: 60 }),
      ],
    });

    expect(api.recoveryDays).toHaveBeenCalledWith("a1", "2026-07-23", "2026-08-20");
    const rows = wrapper.findAll(".pane.stats .row");
    const hrv = rows.find((row) => row.get("dt span").text() === "HRV");
    expect(hrv?.get("dd .value").text()).toBe("60 ms");
    expect(hrv?.find("dd .baseline").exists()).toBe(false);
  });

  it("returns to the athlete calendar from the back control", async () => {
    const { wrapper, router } = await mountView();

    await wrapper.get(".bar-back").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/athletes/a1?section=planning#forecasting");
  });
});
