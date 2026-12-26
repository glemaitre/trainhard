import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import HrZoneDistribution from "./HrZoneDistribution.vue";
import HrZonesTable from "./HrZonesTable.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import ProfileHrCard from "./ProfileHrCard.vue";

const windows: PowerCurveWindow[] = [
  { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
];

/** Seconds per 1 bpm bin: 600 s at 120 bpm (I1) and 300 s at 180 bpm (I5 of 188). */
function hrDistribution(): number[] {
  const seconds = new Array(250).fill(0);
  seconds[120] = 600;
  seconds[180] = 300;
  return seconds;
}

function mountCard(overrides: Partial<InstanceType<typeof ProfileHrCard>["$props"]> = {}) {
  return mount(ProfileHrCard, {
    props: {
      storedHrMax: 188,
      storedHrSource: "window_3m",
      thresholdsUpdatedAt: "2026-08-01T10:00:00Z",
      observedHrMax: 188,
      observedBestDay: "2026-07-12",
      observedLoading: false,
      observedError: null,
      estimateWindow: { preset: "3m" },
      hrCurveWindows: windows,
      hrCurveChartWindows: [
        {
          id: "pcw-1",
          label: "Last 3 months",
          colorToken: "--data-brand",
          points: [
            {
              duration_s: 60,
              max_hr: 185,
              p50: null,
              p90: null,
              p95: null,
              p99: null,
              best_day: "2026-07-12",
              samples_count: 1,
              ride_count: 1,
            },
          ],
        },
      ],
      hrCurveLegendSeries: [
        {
          color: "var(--data-brand)",
          range: { start: "May 24, 2026", end: "Aug 22, 2026" },
        },
      ],
      hrCurveRideCounts: { "pcw-1": 3 },
      hrCurveHasChart: true,
      hrCurveLoading: false,
      hrCurveError: null,
      hrDistributionSeconds: hrDistribution(),
      hrDistributionLoading: false,
      hrDistributionError: null,
      ...overrides,
    },
  });
}

describe("ProfileHrCard", () => {
  it("defaults to the heart-rate curve with a saved HRmax badge", () => {
    const wrapper = mountCard();

    expect(wrapper.get(".title-text").text()).toContain("Heart rate");
    expect(wrapper.get("#hr-view-curve").attributes("aria-selected")).toBe("true");
    expect(wrapper.get("#hr-view-zones").attributes("aria-selected")).toBe("false");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(true);
    expect(wrapper.findComponent(PowerCurveCompare).props("unit")).toBe("bpm");
    expect(wrapper.get(".pills").text()).toContain("HRmax 188 bpm");
    expect(wrapper.find(".resize-handle").exists()).toBe(true);
  });

  it("opens its details on demand, exposing threshold and history anchors", async () => {
    const wrapper = mountCard();

    expect(wrapper.find("#block-hr-max").exists()).toBe(false);

    wrapper.vm.expand();
    await nextTick();

    const section = wrapper.get("#block-hr-max");
    expect(section.attributes("data-block-key")).toBe("hr-max");
    expect(section.get("h2").text()).toBe("Set HRmax");
    expect(wrapper.get("#block-heart-rate-history").get("h2").text()).toBe("History");
    expect(wrapper.emitted("expanded")).toEqual([[true]]);
  });

  it("shows observed and set dates on one line", async () => {
    const wrapper = mountCard();

    await wrapper.get(".more").trigger("click");
    const meta = wrapper.get(".threshold-meta").text();
    expect(meta).toMatch(/Observed on/);
    expect(meta).toMatch(/Set on/);
    expect(meta).not.toMatch(/rides/);
    expect(wrapper.findAll(".threshold-meta .threshold-date")).toHaveLength(2);
  });

  it("puts the zone distribution beside the HRmax card and save button", async () => {
    const wrapper = mountCard();

    await wrapper.get(".more").trigger("click");

    const distribution = wrapper.findComponent(HrZoneDistribution);
    expect(distribution.exists()).toBe(true);
    // Zones follow the value about to be saved, not the stored one.
    expect(distribution.props("hrMax")).toBe(188);
    expect(distribution.props("secondsPerBpm")[120]).toBe(600);
    const columns = wrapper.get(".sources").element.children;
    expect(columns).toHaveLength(2);
    expect(columns[1].querySelector(".threshold")).not.toBeNull();
    expect(columns[1].querySelector(".save-row")).not.toBeNull();
    expect(columns[1].querySelector(".save")).not.toBeNull();
  });

  it("switches to Grappe zones without a duplicate HRmax summary or resize handle", async () => {
    const wrapper = mountCard();

    await wrapper.get("#hr-view-zones").trigger("click");

    expect(wrapper.get("#hr-view-zones").attributes("aria-selected")).toBe("true");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(false);
    expect(wrapper.findComponent(HrZonesTable).exists()).toBe(true);
    expect(wrapper.get("#hr-panel-zones").text()).toMatch(/I1|I2/);
    expect(wrapper.find("#hr-panel-zones .anchor-row").exists()).toBe(false);
    expect(wrapper.find(".resize-handle").exists()).toBe(false);
  });

  it("shows a persistent missing-value badge warning how to set HRmax", () => {
    const wrapper = mountCard({ storedHrMax: null, storedHrSource: null });

    expect(wrapper.get(".pills").text()).toContain("HRmax not set");
    expect(wrapper.findAll(".pill.ghost")).toHaveLength(1);
    expect(wrapper.get(".pills .warn").attributes("title")).toContain("HRmax is not set");
    expect(mountCard().findAll(".pills .warn")).toHaveLength(0);
  });

  it("keeps curve window controls available when no curve can be drawn", async () => {
    const wrapper = mountCard({
      hrCurveChartWindows: [],
      hrCurveHasChart: false,
    });

    expect(wrapper.get("[data-dropdown-trigger]").text()).toContain("Mean Max Heart Rate");
    expect(wrapper.text()).toContain("No rides with heart-rate data in this window.");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(true);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get(".add").trigger("click");
    expect(wrapper.emitted("update:hrCurveWindows")?.[0]?.[0]).toHaveLength(2);
  });

  it("keeps the legend panel open across an empty result and a date choice", async () => {
    const wrapper = mountCard();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.findAll(".curve-title")).toHaveLength(1);
    expect(wrapper.findComponent({ name: "EffortSlider" }).exists()).toBe(false);

    await wrapper.findAll(".segment")[2].trigger("click");
    expect(wrapper.emitted("update:hrCurveWindows")?.[0]?.[0]).toEqual([
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);

    await wrapper.setProps({
      hrCurveChartWindows: [],
      hrCurveHasChart: false,
      hrCurveLoading: false,
      hrCurveError: null,
    });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.get(".chart-placeholder").text()).toBe(
      "No rides with heart-rate data in this window."
    );

    await wrapper.setProps({ hrCurveError: "Heart-rate curve failed" });
    expect(wrapper.get(".chart-placeholder").text()).toBe("Heart-rate curve failed");
    expect(wrapper.get(".chart-placeholder").classes()).toContain("error");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });

  it("saves the observed max for the current time of interest", async () => {
    const wrapper = mountCard({
      storedHrMax: null,
      storedHrSource: null,
      thresholdsUpdatedAt: null,
      hrCurveChartWindows: [],
      hrCurveHasChart: false,
    });

    await wrapper.get(".more").trigger("click");
    expect(wrapper.text()).toContain("Set HRmax");
    expect(wrapper.find('[aria-label^="using the following method"]').exists()).toBe(false);
    expect(wrapper.get(".threshold-meta").text()).toMatch(/Observed on/);
    expect(wrapper.get(".threshold-meta").text()).toMatch(/Never set|Not saved yet/);
    expect(wrapper.get(".threshold-meta").text()).not.toMatch(/rides/);
    expect(wrapper.get(".threshold-meta .threshold-date").text().length).toBeGreaterThan(0);

    await wrapper.get('.thresholds [aria-label="Time of interest"]').trigger("click");
    await wrapper.findAll(".thresholds .segment")[2].trigger("click");
    expect(wrapper.emitted("update:estimateWindow")?.[0]).toEqual([{ preset: "6m" }]);
    expect(wrapper.find(".thresholds .dropdown-panel").exists()).toBe(true);

    const save = wrapper.get(".sources .save");
    expect(save.attributes("disabled")).toBeUndefined();
    await wrapper.get('input[aria-label="HRmax effective date"]').setValue("2026-07-12");
    await save.trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        hr_max_bpm: 188,
        hr_source: "window_3m",
        threshold_effective_on: "2026-07-12",
      },
    ]);
  });
});
