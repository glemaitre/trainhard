import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import HrZoneDistribution from "./HrZoneDistribution.vue";
import HrZonesTable from "./HrZonesTable.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import ProfileHrCard from "./ProfileHrCard.vue";

const windows: PowerCurveWindow[] = [
  { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
];
const anchors = {
  hrMax: 188,
  lthr: 170,
  lt1Hr: 150,
  lt2Hr: 180,
  vt1Hr: 145,
  vt2Hr: 175,
};

function mountCard(overrides: Partial<InstanceType<typeof ProfileHrCard>["$props"]> = {}) {
  return mount(ProfileHrCard, {
    props: {
      hrZoneReference: "esie",
      anchors,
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
      ...overrides,
    },
  });
}

describe("ProfileHrCard", () => {
  it("defaults to a read-only heart-rate curve with no editor", () => {
    const wrapper = mountCard();
    expect(wrapper.get(".title-text").text()).toContain("Heart rate");
    expect(wrapper.get("#hr-view-curve").attributes("aria-selected")).toBe("true");
    expect(wrapper.findComponent(PowerCurveCompare).props("unit")).toBe("bpm");
    expect(wrapper.find(".pills").exists()).toBe(false);
    expect(wrapper.find(".more").exists()).toBe(false);
    expect(wrapper.findComponent(HrZoneDistribution).exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Edit in Profile");
  });

  it.each([
    { reference: "esie" as const, key: "I1", rows: 7 },
    { reference: "coggan" as const, key: "Z1", rows: 5 },
    { reference: "lactate" as const, key: "Z1", rows: 5 },
    { reference: "ventilatory" as const, key: "Z1", rows: 5 },
  ])("renders the active $reference convention", async ({ reference, key, rows }) => {
    const wrapper = mountCard({ hrZoneReference: reference });
    await wrapper.get("#hr-view-zones").trigger("click");
    const table = wrapper.getComponent(HrZonesTable);
    expect(table.props("reference")).toBe(reference);
    expect(table.props("anchors")).toEqual(anchors);
    expect(wrapper.findAll("#hr-panel-zones tbody tr")).toHaveLength(rows);
    expect(wrapper.get("#hr-panel-zones").text()).toContain(key);
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("falls back to ESIE when a non-ESIE convention is unset", async () => {
    const wrapper = mountCard({ hrZoneReference: "coggan", anchors: { hrMax: 188 } });
    await wrapper.get("#hr-view-zones").trigger("click");
    expect(wrapper.getComponent(HrZonesTable).props("reference")).toBe("esie");
  });

  it("shows an empty state without cross-links when no HR convention is configured", async () => {
    const wrapper = mountCard({ anchors: {} });
    await wrapper.get("#hr-view-zones").trigger("click");
    expect(wrapper.get("#hr-panel-zones").text()).toBe("No heart-rate thresholds configured.");
    expect(wrapper.text()).not.toContain("Edit in Profile");
  });

  it("keeps curve window controls available when no curve can be drawn", async () => {
    const wrapper = mountCard({ hrCurveChartWindows: [], hrCurveHasChart: false });
    expect(wrapper.get("[data-dropdown-trigger]").text()).toContain("Mean Max Heart Rate");
    expect(wrapper.text()).toContain("No rides with heart-rate data in this window.");

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get(".add").trigger("click");
    expect(wrapper.emitted("update:hrCurveWindows")?.[0]?.[0]).toHaveLength(2);
  });

  it("keeps the legend panel open across an empty result and a date choice", async () => {
    const wrapper = mountCard();
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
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
});
