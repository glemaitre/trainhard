import { flushPromises, mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { Line } from "vue-chartjs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PhysiologyCapacityCard from "./PhysiologyCapacityCard.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import type { LabTestCreatePayload, PhysiologyModel } from "../lib/api";
import { todayIso } from "../lib/timeWindow";
import { labTestFixtures, makePhysiologyFixture } from "../views/components/physiologyFixtures";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options"],
      template: "<div />",
    }),
  };
});

const themeTokens = [
  "--data-grid",
  "--data-brand",
  "--data-sky",
  "--data-sky-muted",
  "--data-purple",
  "--data-purple-muted",
  "--data-negative",
  "--data-negative-fill-soft",
  "--data-ink",
];

function mountCard(
  level: 1 | 2 | 3 = 1,
  overrides: Partial<InstanceType<typeof PhysiologyCapacityCard>["$props"]> = {}
) {
  return mount(PhysiologyCapacityCard, {
    props: {
      model: makePhysiologyFixture(level),
      labTests: labTestFixtures,
      window: { preset: "1y" },
      perKg: false,
      weightKg: 72,
      ...overrides,
    },
  });
}

async function expand(wrapper: ReturnType<typeof mountCard>) {
  await wrapper.get(".more").trigger("click");
  await nextTick();
}

async function fillLactateRows(wrapper: ReturnType<typeof mountCard>) {
  for (let index = 0; index < 3; index += 1) {
    await wrapper
      .get(`[aria-label="Lactate stage ${index + 1} power W"]`)
      .setValue(String(100 + index * 50));
    await wrapper
      .get(`[aria-label="Lactate stage ${index + 1} lactate mmol/L"]`)
      .setValue(String(1 + index * 0.5));
  }
}

async function fillCpetRows(wrapper: ReturnType<typeof mountCard>) {
  for (let index = 0; index < 2; index += 1) {
    await wrapper
      .get(`[aria-label="CPET stage ${index + 1} power W"]`)
      .setValue(String(100 + index * 100));
    await wrapper
      .get(`[aria-label="CPET stage ${index + 1} VO₂ mL/min"]`)
      .setValue(String(1500 + index * 1000));
  }
}

describe("PhysiologyCapacityCard", () => {
  beforeEach(() => {
    themeTokens.forEach((token, index) => {
      document.documentElement.style.setProperty(token, `#00000${index}`);
    });
  });

  afterEach(() => {
    themeTokens.forEach((token) => document.documentElement.style.removeProperty(token));
  });

  it.each([
    [1, "Level 1 · Power-only", "warning"],
    [2, "Level 2 · Threshold-anchored", "info"],
    [3, "Level 3 · Lab-calibrated", "positive"],
  ] as const)("renders level %i capacity and calibration", (level, label, style) => {
    const wrapper = mountCard(level);
    expect(wrapper.get(".calibration-badge").text()).toBe(label);
    expect(wrapper.get(".calibration-badge").classes()).toContain(style);
    expect(wrapper.findAll(".capacity-box")).toHaveLength(5);
    expect(wrapper.findAllComponents(Line)).toHaveLength(2);
    expect(wrapper.findAll(".coaching tbody tr")).toHaveLength(7);
  });

  it("scales capacity boxes and both charts when W/kg is selected", () => {
    const wrapper = mountCard(1, { perKg: true });
    expect(wrapper.get(".capacity-box .primary").text()).toContain("13.89 W/kg");
    expect(wrapper.get(".capacity-box .secondary").text()).toContain("83.33 J/kg");

    const charts = wrapper.findAllComponents(Line);
    type Dataset = { label?: string; data: Array<{ x: number; y: number }> };
    const decomposition = charts[0].props("data").datasets as Dataset[];
    const total = decomposition.find((dataset) => dataset.label === "Total fitted");
    expect(total).toBeDefined();
    expect(total!.data[0]!.y).toBeCloseTo(900 / 72);
    const durability = charts[1].props("data").datasets as Dataset[];
    expect(durability[0]!.data[0]!.y).toBeCloseTo(400 / 72);
    const options = charts[0].props("options") as {
      scales: { y: { title: { text: string } } };
    };
    expect(options.scales.y.title.text).toBe("Power (W/kg)");
  });

  it("uses cumulative stack coordinates and raw slice tooltip values", () => {
    const wrapper = mountCard();
    type Dataset = {
      label?: string;
      data: Array<{ x: number; y: number; rawValue?: number }>;
    };
    const datasets = wrapper.getComponent(Line).props("data").datasets as Dataset[];
    const aerobic = datasets.find((dataset) => dataset.label === "Aerobic")!;
    const lactic = datasets.find((dataset) => dataset.label === "Lactic")!;
    const alactic = datasets.find((dataset) => dataset.label === "Alactic")!;

    expect(lactic.data[0]!.y).toBeCloseTo(aerobic.data[0]!.y + 200);
    expect(alactic.data[0]!.y).toBeCloseTo(lactic.data[0]!.y + 695);
    expect(alactic.data[0]!.y).toBeCloseTo(900);
    expect(lactic.data[0]!.rawValue).toBe(200);
    expect(alactic.data[0]!.rawValue).toBe(695);

    const options = wrapper.getComponent(Line).props("options") as {
      plugins: { tooltip: { callbacks: { label: (context: unknown) => string } } };
    };
    const label = options.plugins.tooltip.callbacks.label;
    expect(
      label({ dataset: { label: "Lactic" }, parsed: { y: 205 }, raw: { rawValue: 200 } })
    ).toBe("Lactic: 200 W");
    expect(
      label({ dataset: { label: "Alactic" }, parsed: { y: 900 }, raw: { rawValue: 695 } })
    ).toBe("Alactic: 695 W");
    expect(label({ dataset: { label: "Total fitted" }, parsed: { y: 900 }, raw: { y: 900 } })).toBe(
      "Total fitted: 900 W"
    );
  });

  it("shows unavailable state and unique non-blocking warnings", () => {
    const model: PhysiologyModel = {
      ...makePhysiologyFixture(1),
      available: false,
      profile: null,
      warnings: ["First warning", "First warning", "Second warning"],
    };
    const wrapper = mountCard(1, { model });
    expect(wrapper.text()).toContain("No capacity model is available for this window.");
    expect(wrapper.findAll(".model-notice li")).toHaveLength(2);
    expect(wrapper.find(".capacity-grid").exists()).toBe(false);
  });

  it("emits the complete apply-thresholds payload", async () => {
    const wrapper = mountCard(2);
    await wrapper.get(".apply").trigger("click");
    expect(wrapper.emitted("apply-thresholds")?.[0]).toEqual([
      {
        ftp_watts: 288,
        ftp_source: "manual",
        map_watts: 360,
        map_source: "manual",
        lt1_watts: 240,
        lt1_watts_source: "manual",
        lt2_watts: 288,
        lt2_watts_source: "manual",
        threshold_effective_on: todayIso(),
      },
    ]);
  });

  it("omits LT1 when rounding would invert the threshold pair", async () => {
    const model = makePhysiologyFixture(2);
    model.profile!.lt1.value = 288.4;
    model.profile!.lt2.value = 288.2;
    const wrapper = mountCard(2, { model });
    await wrapper.get(".apply").trigger("click");
    const payload = wrapper.emitted("apply-thresholds")?.[0]?.[0] as Record<string, unknown>;
    expect(payload.lt1_watts).toBeUndefined();
    expect(payload.lt1_watts_source).toBeUndefined();
    expect(payload.lt2_watts).toBe(288);
  });

  it("creates a valid lactate step test and resets the draft", async () => {
    const wrapper = mountCard();
    await expand(wrapper);
    await fillLactateRows(wrapper);
    await wrapper.get("form").trigger("submit");

    const payload = wrapper.emitted("create-lab-test")?.[0]?.[0] as LabTestCreatePayload;
    expect(payload.test_type).toBe("lactate_step");
    expect(payload.stages).toHaveLength(3);
    expect(payload.stages[0]).toMatchObject({
      power_watts: 100,
      lactate_mmol_l: 1,
      duration_s: 180,
    });
    expect(payload.sprint_duration_s).toBe(15);
    expect(payload.tested_on).toBe(todayIso());
    expect(
      (wrapper.get('[aria-label="Lactate stage 1 power W"]').element as HTMLInputElement).value
    ).toBe("");
  });

  it("normalizes cleared inputs and validates only the active lab tab", async () => {
    const wrapper = mountCard();
    await expand(wrapper);
    await wrapper.get("#lab-type-cpet").trigger("click");
    await wrapper.get('[aria-label="VO₂max (mL/min)"]').setValue("-5");
    await wrapper.get("#lab-type-lactate").trigger("click");
    await fillLactateRows(wrapper);
    await wrapper.get('[aria-label="Lactate stage 1 HR bpm"]').setValue("");
    await wrapper.get('[aria-label="Sprint power W"]').setValue("");
    await wrapper.get('[aria-label="ΔLactate mmol/L"]').setValue("");
    await wrapper.get("form").trigger("submit");

    const payload = wrapper.emitted("create-lab-test")?.[0]?.[0] as LabTestCreatePayload;
    expect(payload.test_type).toBe("lactate_step");
    expect(payload.stages).toHaveLength(3);
    expect(payload.stages[0]!.hr_bpm).toBeNull();
    expect(payload.sprint_power_watts).toBeNull();
    expect(payload.sprint_delta_lactate_mmol_l).toBeNull();
    expect(wrapper.find(".lab-form .error").exists()).toBe(false);
  });

  it("creates a valid CPET test", async () => {
    const wrapper = mountCard();
    await expand(wrapper);
    await wrapper.get("#lab-type-cpet").trigger("click");
    await fillCpetRows(wrapper);
    await wrapper.get('[aria-label="VO₂max (mL/min)"]').setValue("4200");
    await wrapper.get("form").trigger("submit");

    const payload = wrapper.emitted("create-lab-test")?.[0]?.[0] as LabTestCreatePayload;
    expect(payload.test_type).toBe("cpet");
    expect(payload.stages).toHaveLength(2);
    expect(payload.vo2_max_ml_min).toBe(4200);
    expect(payload.sprint_delta_lactate_mmol_l).toBeUndefined();
  });

  it("blocks insufficient and out-of-bounds lab tests", async () => {
    const wrapper = mountCard();
    await expand(wrapper);
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("create-lab-test")).toBeUndefined();
    expect(wrapper.get(".lab-form .error").text()).toContain("at least 3 valid lactate stages");

    await wrapper.get('[aria-label="Lactate stage 1 power W"]').setValue("-5");
    await wrapper.get('[aria-label="Lactate stage 1 lactate mmol/L"]').setValue("2");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("create-lab-test")).toBeUndefined();
    expect(wrapper.get(".lab-form .error").text()).toContain("bounds");

    await wrapper.get("#lab-type-cpet").trigger("click");
    await wrapper.get('[aria-label="CPET stage 1 power W"]').setValue("100");
    await wrapper.get('[aria-label="CPET stage 1 VO₂ mL/min"]').setValue("1500");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("create-lab-test")).toBeUndefined();
    expect(wrapper.get(".lab-form .error").text()).toContain("at least 2 valid CPET stages");
  });

  it("emits lab deletion and time-window changes", async () => {
    const wrapper = mountCard();
    await expand(wrapper);
    await wrapper.get('[aria-label="Delete lab test 1"]').trigger("click");
    expect(wrapper.emitted("delete-lab-test")?.[0]).toEqual([labTestFixtures[0]]);

    await wrapper.get('[aria-label="Time of interest"]').trigger("click");
    await nextTick();
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await nextTick();
    expect(wrapper.emitted("update:window")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("exposes expand for sidebar navigation", async () => {
    const wrapper = mountCard();
    wrapper.vm.expand();
    await flushPromises();
    expect(wrapper.find(".lab-form").exists()).toBe(true);
    expect(wrapper.find("#block-lab-tests").exists()).toBe(true);
    expect(wrapper.get("#block-lab-tests").attributes("data-block-key")).toBe("lab-tests");
  });
});
