import { mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent } from "vue";
import { describe, expect, it } from "vitest";
import type { ThresholdEvent, ThresholdMetric } from "../lib/api";
import MenuSelect from "./MenuSelect.vue";
import ProfileHrThresholdsCard from "./ProfileHrThresholdsCard.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

const HistoryChartStub = defineComponent({
  name: "ThresholdHistoryChart",
  props: ["series", "window", "unit"],
  template: '<div class="history-chart-stub" />',
});

const anchors = {
  hrMax: 190,
  lthr: 170,
  lt1Hr: 150,
  lt2Hr: 180,
  vt1Hr: 145,
  vt2Hr: 175,
};
const historyWindow = { preset: "custom" as const, start: "2026-01-01", end: "2026-12-31" };

function mountCard(
  overrides: Partial<InstanceType<typeof ProfileHrThresholdsCard>["$props"]> = {}
) {
  return mount(ProfileHrThresholdsCard, {
    props: {
      hrZoneReference: "esie",
      anchors,
      storedHrSource: "window_3m",
      observedHrMax: 190,
      observedBestDay: "2026-01-01",
      estimateWindow: { preset: "3m" },
      historyWindow,
      hrDistributionSeconds: [],
      ...overrides,
    },
    global: {
      stubs: {
        ThresholdHistoryChart: HistoryChartStub,
        HrZoneDistribution: true,
      },
    },
  });
}

function menuByLabel(wrapper: VueWrapper, label: string) {
  const menu = wrapper
    .findAllComponents(MenuSelect)
    .find((item) => item.props("ariaLabel") === label);
  if (!menu) throw new Error(`Missing menu: ${label}`);
  return menu;
}

function thresholdEvent(metric: ThresholdMetric, id = 1): ThresholdEvent {
  return {
    id,
    athlete_id: "a1",
    metric,
    value: 170,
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
  await wrapper.get('[aria-label="HR thresholds effective date"]').setValue("2026-01-15");
}

describe("ProfileHrThresholdsCard", () => {
  it("emits convention changes and auto-expands an unset convention", async () => {
    const wrapper = mountCard({ anchors: { ...anchors, vt1Hr: null, vt2Hr: null } });
    await wrapper.get("#hr-ref-ventilatory").trigger("click");
    expect(wrapper.emitted("update:hrZoneReference")?.[0]).toEqual(["ventilatory"]);
    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("true");

    await wrapper.setProps({ hrZoneReference: "ventilatory" });
    expect(wrapper.text()).toContain("Setup needed");
    expect(wrapper.get("#hr-panel-zones").text()).toContain("Open See more");
  });

  it.each([
    { reference: "esie" as const, labels: ["HRmax"] },
    { reference: "coggan" as const, labels: ["LTHR"] },
    { reference: "lactate" as const, labels: ["LT1 HR", "LT2 HR"] },
    { reference: "ventilatory" as const, labels: ["VT1 HR", "VT2 HR"] },
  ])(
    "toggles $reference zones and history with the active series",
    async ({ reference, labels }) => {
      const wrapper = mountCard({ hrZoneReference: reference });
      await wrapper.get("#hr-view-history").trigger("click");
      const chart = wrapper.getComponent(HistoryChartStub);
      expect(chart.props("series").map((series: { label: string }) => series.label)).toEqual(
        labels
      );
      expect(chart.props("unit")).toBe("bpm");
      chart.vm.$emit("update:window", { preset: "6m" });
      await wrapper.vm.$nextTick();
      expect(wrapper.emitted("update:historyWindow")?.[0]).toEqual([{ preset: "6m" }]);

      await wrapper.get("#hr-view-zones").trigger("click");
      expect(wrapper.find(".history-chart-stub").exists()).toBe(false);
    }
  );

  it("saves observed HRmax alone in ESIE with the selected window and best day", async () => {
    const wrapper = mountCard({ observedHrMax: 185 });
    await openDetails(wrapper);
    expect(wrapper.text()).toContain("Observed max");
    expect(wrapper.text()).toContain("2026");

    await wrapper.get('[aria-label="Time of interest"]').trigger("click");
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:estimateWindow")?.[0]).toEqual([{ preset: "6m" }]);

    await wrapper.setProps({ estimateWindow: { preset: "6m" } });
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        hr_max_bpm: 185,
        hr_source: "window_6m",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves manual HRmax alone in ESIE", async () => {
    const wrapper = mountCard({ storedHrSource: "manual" });
    await openDetails(wrapper);
    expect(wrapper.find("#hr-history-table").exists()).toBe(false);
    await wrapper.get('[aria-label="Manual HRmax (bpm)"]').setValue("192");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        hr_max_bpm: 192,
        hr_source: "manual",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves LTHR without overwriting an unchanged HRmax", async () => {
    const wrapper = mountCard({
      hrZoneReference: "coggan",
      observedHrMax: 185,
      storedHrSource: "window_1y",
    });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="LTHR (bpm)"]').setValue("175");
    menuByLabel(wrapper, "LTHR method").vm.$emit("update:modelValue", "lthr_30min");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        lthr_bpm: 175,
        lthr_source: "lthr_30min",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves lactate HR anchors without including a different observed HRmax", async () => {
    const wrapper = mountCard({
      hrZoneReference: "lactate",
      observedHrMax: 185,
      storedHrSource: "window_1y",
    });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="LT1 HR (bpm)"]').setValue("155");
    await wrapper.get('[aria-label="LT2 HR (bpm)"]').setValue("185");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        lt1_hr_bpm: 155,
        lt1_hr_source: "manual",
        lt2_hr_bpm: 185,
        lt2_hr_source: "manual",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves manual HRmax alone on an unset ventilatory convention", async () => {
    const wrapper = mountCard({
      hrZoneReference: "ventilatory",
      anchors: { ...anchors, vt1Hr: null, vt2Hr: null },
      storedHrSource: "manual",
    });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="Manual HRmax (bpm)"]').setValue("192");
    expect(wrapper.find(".field-error").exists()).toBe(false);
    expect(wrapper.get(".save").attributes("disabled")).toBeUndefined();
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        hr_max_bpm: 192,
        hr_source: "manual",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves manual HRmax together with lactate HR anchors", async () => {
    const wrapper = mountCard({ hrZoneReference: "lactate", storedHrSource: "manual" });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="Manual HRmax (bpm)"]').setValue("192");
    await wrapper.get('[aria-label="LT1 HR (bpm)"]').setValue("155");
    await wrapper.get('[aria-label="LT2 HR (bpm)"]').setValue("185");
    menuByLabel(wrapper, "Lactate HR protocol").vm.$emit("update:modelValue", "lactate_mod_dmax");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        hr_max_bpm: 192,
        hr_source: "manual",
        lt1_hr_bpm: 155,
        lt1_hr_source: "lactate_mod_dmax",
        lt2_hr_bpm: 185,
        lt2_hr_source: "lactate_mod_dmax",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it("saves ventilatory HR anchors without sending an unchanged HRmax", async () => {
    const wrapper = mountCard({ hrZoneReference: "ventilatory" });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="VT1 HR (bpm)"]').setValue("150");
    await wrapper.get('[aria-label="VT2 HR (bpm)"]').setValue("180");
    menuByLabel(wrapper, "Ventilatory HR protocol").vm.$emit("update:modelValue", "cpet_step");
    await setEffectiveDate(wrapper);
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        vt1_hr_bpm: 150,
        vt1_hr_source: "cpet_step",
        vt2_hr_bpm: 180,
        vt2_hr_source: "cpet_step",
        threshold_effective_on: "2026-01-15",
      },
    ]);
  });

  it.each([
    {
      reference: "lactate" as const,
      first: "LT1 HR (bpm)",
      second: "LT2 HR (bpm)",
      error: "LT1 HR must be less than LT2 HR.",
    },
    {
      reference: "ventilatory" as const,
      first: "VT1 HR (bpm)",
      second: "VT2 HR (bpm)",
      error: "VT1 HR must be less than VT2 HR.",
    },
  ])("rejects inverted $reference anchors", async ({ reference, first, second, error }) => {
    const wrapper = mountCard({ hrZoneReference: reference, storedHrSource: "manual" });
    await openDetails(wrapper);
    await wrapper.get('[aria-label="Manual HRmax (bpm)"]').setValue("192");
    await wrapper.get(`[aria-label="${first}"]`).setValue("190");
    await wrapper.get(`[aria-label="${second}"]`).setValue("180");
    expect(wrapper.get('[role="alert"]').text()).toBe(error);
    expect(wrapper.get(".save").attributes("disabled")).toBeDefined();
  });

  it("does not emit an invalid null manual HRmax", async () => {
    const wrapper = mountCard({
      anchors: { ...anchors, hrMax: null },
      storedHrSource: "manual",
      observedHrMax: null,
    });
    await openDetails(wrapper);
    expect(wrapper.get(".save").attributes("disabled")).toBeDefined();
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")).toBeUndefined();
  });

  it("shows history table only when the History tab is active and emits pagination/deletion", async () => {
    const hrEvent = thresholdEvent("hr_max", 1);
    const lt1Event = thresholdEvent("lt1_hr", 2);
    const wrapper = mountCard({
      hrZoneReference: "lactate",
      history: {
        hr_max: { items: [hrEvent], total: 12, page: 1, page_size: 10 },
        lt1_hr: { items: [lt1Event], total: 12, page: 1, page_size: 10 },
      },
    });
    expect(wrapper.get("#hr-view-history").text()).toBe("History");
    await openDetails(wrapper);
    expect(wrapper.find("#block-hr-max").exists()).toBe(true);
    expect(wrapper.find("#block-heart-rate-history").exists()).toBe(false);

    await wrapper.get("#hr-view-history").trigger("click");
    expect(wrapper.find("#block-hr-max").exists()).toBe(false);
    expect(wrapper.find("#block-heart-rate-history").exists()).toBe(true);
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("history-page")?.[0]).toEqual(["hr_max", 2]);
    await wrapper.get("#hr-history-lt1_hr").trigger("click");
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("history-page")?.[1]).toEqual(["lt1_hr", 2]);
    await wrapper.get('button[aria-label^="Delete LT1 HR entry"]').trigger("click");
    expect(wrapper.emitted("delete-history")?.[0]).toEqual([lt1Event]);
  });
});
