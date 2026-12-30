import { mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent } from "vue";
import { describe, expect, it } from "vitest";
import type { AthleteFtp, AthleteMap, ThresholdEvent, ThresholdMetric } from "../lib/api";
import MenuSelect from "./MenuSelect.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ProfilePowerThresholdsCard from "./ProfilePowerThresholdsCard.vue";

const HistoryChartStub = defineComponent({
  name: "ThresholdHistoryChart",
  props: ["series", "window", "unit"],
  template: '<div class="history-chart-stub" />',
});

const anchors = { ftp: 250, map: 320, lt1: 200, lt2: 280, vt1: 180, vt2: 260 };
const historyWindow = { preset: "custom" as const, start: "2026-01-01", end: "2026-12-31" };

function mountCard(
  overrides: Partial<InstanceType<typeof ProfilePowerThresholdsCard>["$props"]> = {}
) {
  return mount(ProfilePowerThresholdsCard, {
    props: {
      powerZoneReference: "coggan",
      anchors,
      perKg: false,
      weightKg: 70,
      estimateWindow: { preset: "3m" },
      historyWindow,
      ...overrides,
    },
    global: {
      stubs: {
        ThresholdHistoryChart: HistoryChartStub,
        FtpChart: true,
        MapChart: true,
      },
    },
  });
}

function thresholdEvent(metric: ThresholdMetric, id = 1): ThresholdEvent {
  return {
    id,
    athlete_id: "a1",
    metric,
    value: 200,
    source: "manual",
    effective_on: "2026-01-01",
    created_at: "2026-01-01T10:00:00Z",
    updated_at: "2026-01-01T10:00:00Z",
  };
}

async function openDetails(wrapper: VueWrapper) {
  await wrapper.get(".more").trigger("click");
}

async function setEffectiveDate(wrapper: VueWrapper) {
  await wrapper.get('[aria-label="Power thresholds effective date"]').setValue("2026-01-15");
}

describe("ProfilePowerThresholdsCard", () => {
  it("emits convention changes and auto-expands an unset convention", async () => {
    const wrapper = mountCard({ anchors: { ...anchors, vt1: null, vt2: null } });
    await wrapper.get("#power-ref-ventilatory").trigger("click");
    expect(wrapper.emitted("update:powerZoneReference")?.[0]).toEqual(["ventilatory"]);
    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("true");

    await wrapper.setProps({ powerZoneReference: "ventilatory" });
    expect(wrapper.text()).toContain("Setup needed");
    expect(wrapper.get("#power-panel-zones").text()).toContain("Open See more");
  });

  it.each(["lactate", "ventilatory"] as const)(
    "shows %s domains and toggles between zones and history",
    async (reference) => {
      const wrapper = mountCard({ powerZoneReference: reference });
      expect(wrapper.find(".domain-bar").exists()).toBe(true);

      await wrapper.get("#power-view-history").trigger("click");
      expect(wrapper.find(".history-chart-stub").exists()).toBe(true);
      expect(wrapper.find(".domain-bar").exists()).toBe(false);
      wrapper.getComponent(HistoryChartStub).vm.$emit("update:window", { preset: "6m" });
      await wrapper.vm.$nextTick();
      expect(wrapper.emitted("update:historyWindow")?.[0]).toEqual([{ preset: "6m" }]);

      await wrapper.get("#power-view-zones").trigger("click");
      expect(wrapper.find(".domain-bar").exists()).toBe(true);
    }
  );

  it("emits power-unit changes", async () => {
    const wrapper = mountCard();
    wrapper.getComponent(PowerUnitToggle).vm.$emit("update:perKg", true);
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:perKg")?.[0]).toEqual([true]);
  });

  it("saves Coggan FTP from an estimation method with all legacy methods available", async () => {
    const ftpData = {
      ftp_20min: 260,
      ftp_60min: 270,
      ftp_cp2: 280,
      ftp_cp3: 290,
      fit_points: [],
    } as unknown as AthleteFtp;
    const wrapper = mountCard({ ftpData, ftpChartData: ftpData });
    await openDetails(wrapper);
    const menu = wrapper.findAllComponents(MenuSelect)[0];
    const labels = menu.props("options").map((option: { label: string }) => option.label);
    expect(labels.some((label: string) => label.includes("20-min × 0.95"))).toBe(true);
    expect(labels.some((label: string) => label.includes("60-min direct"))).toBe(true);
    expect(labels.some((label: string) => label.includes("CP (2-param)"))).toBe(true);
    expect(labels.some((label: string) => label.includes("CP (3-param Morton)"))).toBe(true);
    expect(labels.some((label: string) => label.includes("MAP × 0.79"))).toBe(true);
    expect(labels.some((label: string) => label.includes("TrainingPeaks"))).toBe(true);
    expect(labels).toContain("Manual override…");

    menu.vm.$emit("update:modelValue", "ftp_20min");
    await wrapper.vm.$nextTick();
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        ftp_watts: 260,
        ftp_source: "ftp_20min",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves ESIE MAP from Pinot & Grappe", async () => {
    const mapData = { map_power: 340, fit_points: [] } as unknown as AthleteMap;
    const wrapper = mountCard({
      powerZoneReference: "esie",
      mapData,
      mapChartData: mapData,
      storedMapSource: "estimate",
    });
    await openDetails(wrapper);
    expect(wrapper.text()).toContain("Pinot & Grappe");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        map_watts: 340,
        map_source: "estimate",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves lactate anchors with protocol and FTP=LT2 checked by default", async () => {
    const wrapper = mountCard({ powerZoneReference: "lactate" });
    await openDetails(wrapper);
    const checkbox = wrapper.get('input[type="checkbox"]');
    expect((checkbox.element as HTMLInputElement).checked).toBe(true);

    wrapper.findAllComponents(MenuSelect)[0].vm.$emit("update:modelValue", "lactate_mod_dmax");
    await wrapper.get('[aria-label="LT1 power (W)"]').setValue("210");
    await wrapper.get('[aria-label="LT2 power (W)"]').setValue("300");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        lt1_watts: 210,
        lt1_watts_source: "lactate_mod_dmax",
        lt2_watts: 300,
        lt2_watts_source: "lactate_mod_dmax",
        ftp_watts: 300,
        ftp_source: "manual",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves ventilatory anchors without FTP by default and opts in atomically", async () => {
    const wrapper = mountCard({ powerZoneReference: "ventilatory" });
    await openDetails(wrapper);
    const checkbox = wrapper.get('input[type="checkbox"]');
    expect((checkbox.element as HTMLInputElement).checked).toBe(false);

    wrapper.findAllComponents(MenuSelect)[0].vm.$emit("update:modelValue", "cpet_ramp");
    await wrapper.get('[aria-label="VT1 power (W)"]').setValue("190");
    await wrapper.get('[aria-label="VT2 power (W)"]').setValue("270");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        vt1_watts: 190,
        vt1_watts_source: "cpet_ramp",
        vt2_watts: 270,
        vt2_watts_source: "cpet_ramp",
        threshold_effective_on: "2026-01-15",
      },
    ]);

    await checkbox.setValue(true);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[1]?.[0]).toMatchObject({
      ftp_watts: 270,
      ftp_source: "manual",
    });
  });

  it("disables Save and explains inverted lactate anchors", async () => {
    const wrapper = mountCard({ powerZoneReference: "lactate" });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="LT1 power (W)"]').setValue("300");
    await wrapper.get('[aria-label="LT2 power (W)"]').setValue("280");
    expect(wrapper.get('[role="alert"]').text()).toBe("LT1 must be less than LT2.");
    expect(wrapper.get(".save").attributes("disabled")).toBeDefined();
  });

  it("shows history table only when the History tab is active and emits pagination/deletion", async () => {
    const lt1Event = thresholdEvent("lt1_watts", 1);
    const lt2Event = thresholdEvent("lt2_watts", 2);
    const wrapper = mountCard({
      powerZoneReference: "lactate",
      history: {
        lt1_watts: { items: [lt1Event], total: 12, page: 1, page_size: 10 },
        lt2_watts: { items: [lt2Event], total: 12, page: 1, page_size: 10 },
      },
    });
    expect(wrapper.get("#power-view-history").text()).toBe("History");
    await openDetails(wrapper);
    expect(wrapper.find("#block-power-estimate").exists()).toBe(true);
    expect(wrapper.find("#block-power-history").exists()).toBe(false);

    await wrapper.get("#power-view-history").trigger("click");
    expect(wrapper.find("#block-power-estimate").exists()).toBe(false);
    expect(wrapper.find("#block-power-history").exists()).toBe(true);
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("history-page")?.[0]).toEqual(["lt1_watts", 2]);
    await wrapper.get('button[aria-label^="Delete LT1 entry"]').trigger("click");
    expect(wrapper.emitted("delete-history")?.[0]).toEqual([lt1Event]);

    await wrapper.get("#power-history-lt2_watts").trigger("click");
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("history-page")?.[1]).toEqual(["lt2_watts", 2]);
    await wrapper.get('button[aria-label^="Delete LT2 entry"]').trigger("click");
    expect(wrapper.emitted("delete-history")?.[1]).toEqual([lt2Event]);
  });
});
