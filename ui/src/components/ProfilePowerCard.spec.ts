import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ProfilePowerCard from "./ProfilePowerCard.vue";
import ZonesTable from "./ZonesTable.vue";

const windows: PowerCurveWindow[] = [
  { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
];
const anchors = { ftp: 250, map: 320, lt1: 200, lt2: 280, vt1: 180, vt2: 260 };

function mountCard(overrides: Partial<InstanceType<typeof ProfilePowerCard>["$props"]> = {}) {
  return mount(ProfilePowerCard, {
    props: {
      powerZoneReference: "esie",
      anchors,
      perKg: false,
      weightKg: 72.4,
      powerCurveWindows: windows,
      powerCurveChartWindows: [
        {
          id: "pcw-1",
          label: "Last 3 months",
          colorToken: "--data-brand",
          points: [
            {
              duration_s: 60,
              max_power: 400,
              p50: null,
              p90: null,
              p95: null,
              p99: null,
              best_day: "2026-08-01",
              samples_count: 1,
              ride_count: 1,
            },
          ],
        },
      ],
      powerCurveLegendSeries: [
        {
          color: "var(--data-brand)",
          range: { start: "May 24, 2026", end: "Aug 22, 2026" },
        },
      ],
      powerCurveRideCounts: { "pcw-1": 3 },
      powerCurveHasChart: true,
      powerCurveLoading: false,
      powerCurveError: null,
      durabilityData: null,
      durabilityWindow: { preset: "3m" },
      durabilityLoading: false,
      durabilityError: null,
      ...overrides,
    },
  });
}

describe("ProfilePowerCard", () => {
  it("defaults to a read-only curve with the resolved ESIE anchor and no editor", () => {
    const wrapper = mountCard();
    const curve = wrapper.getComponent(PowerCurveCompare);

    expect(wrapper.get(".title-text").text()).toContain("Power");
    expect(wrapper.get("#power-view-curve").attributes("aria-selected")).toBe("true");
    expect(wrapper.find(".pills").exists()).toBe(false);
    expect(curve.props("anchors")).toEqual(anchors);
    expect(curve.props("weightKg")).toBe(72.4);
    expect(curve.props("defaultZoneReference")).toBe("esie");
    expect(curve.props("zoneDisplay")).toBe("esie");
    expect(wrapper.find(".more").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Edit in Profile");
  });

  it("uses the shared power unit in active zones", async () => {
    const wrapper = mountCard({ powerZoneReference: "coggan", perKg: true, weightKg: 50 });

    await wrapper.get("#power-view-zones").trigger("click");
    expect(wrapper.get("#power-panel-zones").text()).toContain("3.80–4.50 W/kg");
    await wrapper.getComponent(PowerUnitToggle).findAll("button")[0].trigger("click");
    expect(wrapper.emitted("update:perKg")?.[0]).toEqual([false]);
  });

  it("keeps watts when per-kg is requested without a weight", async () => {
    const wrapper = mountCard({ powerZoneReference: "coggan", perKg: true, weightKg: null });
    expect(wrapper.getComponent(PowerUnitToggle).props("perKg")).toBe(false);
    await wrapper.get("#power-view-zones").trigger("click");
    expect(wrapper.get("#power-panel-zones").text()).toContain("190–225 W");
  });

  it.each([
    { reference: "coggan" as const, key: "Z1", rows: 7 },
    { reference: "esie" as const, key: "I1", rows: 7 },
    { reference: "lactate" as const, key: "Z1", rows: 6 },
    { reference: "ventilatory" as const, key: "Z1", rows: 6 },
  ])("renders the active $reference convention", async ({ reference, key, rows }) => {
    const wrapper = mountCard({ powerZoneReference: reference });
    await wrapper.get("#power-view-zones").trigger("click");
    const table = wrapper.getComponent(ZonesTable);
    expect(table.props("reference")).toBe(reference);
    expect(table.props("anchors")).toEqual(anchors);
    expect(wrapper.findAll("#power-panel-zones tbody tr")).toHaveLength(rows);
    expect(wrapper.get("#power-panel-zones").text()).toContain(key);
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("silently falls back when the preferred convention is unset", async () => {
    const wrapper = mountCard({
      powerZoneReference: "esie",
      anchors: { ftp: 250 },
    });
    expect(wrapper.getComponent(PowerCurveCompare).props("defaultZoneReference")).toBe("coggan");
    await wrapper.get("#power-view-zones").trigger("click");
    expect(wrapper.getComponent(ZonesTable).props("reference")).toBe("coggan");
  });

  it("shows a muted empty state without cross-links when no convention is configured", async () => {
    const wrapper = mountCard({ anchors: {} });
    await wrapper.get("#power-view-zones").trigger("click");
    expect(wrapper.get("#power-panel-zones").text()).toBe("No power thresholds configured.");
    expect(wrapper.text()).not.toContain("Edit in Profile");
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("offers a Durability tab whose legend changes the time window", async () => {
    const wrapper = mountCard();
    expect(wrapper.findAll("[role='tab']").map((tab) => tab.text())).toEqual([
      "Curve",
      "Durability",
      "Zones",
    ]);

    await wrapper.get("#power-view-durability").trigger("click");
    expect(wrapper.emitted("view-change")?.[0]).toEqual(["durability"]);
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(false);
    await wrapper.get('#power-panel-durability button[aria-label="Durability"]').trigger("click");
    await wrapper
      .findAll("#power-panel-durability .date-section .segment")
      .find((item) => item.text() === "6 mo")!
      .trigger("click");
    expect(wrapper.emitted("update:durabilityWindow")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("keeps curve window controls available when no curve can be drawn", async () => {
    const wrapper = mountCard({ powerCurveChartWindows: [], powerCurveHasChart: false });
    expect(wrapper.get("[data-dropdown-trigger]").text()).toContain("Mean Max Power");
    expect(wrapper.text()).toContain("No rides with power data in this window.");

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get(".add").trigger("click");
    expect(wrapper.emitted("update:powerCurveWindows")?.[0]?.[0]).toHaveLength(2);
  });

  it("keeps the legend panel open across an empty result, an error and a date choice", async () => {
    const wrapper = mountCard();
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const panel = wrapper.get(".dropdown-panel");
    expect(panel.attributes("role")).toBe("group");

    await panel.findAll(".segment")[1].trigger("click");
    await panel.findAll(".segment")[2].trigger("click");
    expect(wrapper.emitted("update:powerCurveWindows")?.[1]?.[0]).toEqual([
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);

    await wrapper.setProps({
      powerCurveChartWindows: [],
      powerCurveHasChart: false,
      powerCurveLoading: false,
      powerCurveError: null,
    });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.get(".chart-placeholder").text()).toBe(
      "No rides with power data in this window."
    );

    await wrapper.setProps({ powerCurveError: "Curve request failed" });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.get(".chart-placeholder").text()).toBe("Curve request failed");
  });

  it("shows a failed refresh beside remaining curves", async () => {
    const wrapper = mountCard({
      powerCurveError: "from Jun 29, 2026 to Dec 26, 2026: Curve request failed",
    });
    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.find(".chart-placeholder").exists()).toBe(false);
    expect(wrapper.get(".chart-notice").text()).toBe(
      "from Jun 29, 2026 to Dec 26, 2026: Curve request failed"
    );
  });
});
