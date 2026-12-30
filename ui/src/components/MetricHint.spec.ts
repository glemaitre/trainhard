import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import {
  CP_DEFINITION,
  FTP_DEFINITION,
  K_DEFINITION,
  LT1_DEFINITION,
  LT2_DEFINITION,
  MAP_DEFINITION,
  VT1_DEFINITION,
  VT2_DEFINITION,
  W_PRIME_DEFINITION,
} from "../lib/powerMetrics";
import {
  FATIGUE_DEFINITION,
  FITNESS_DEFINITION,
  FORM_DEFINITION,
  IF_DEFINITION,
  TSS_DEFINITION,
} from "../lib/trainingLoad";
import { HR_MAX_DEFINITION, LTHR_DEFINITION } from "../lib/heartRate";
import {
  ANS_CHARGE_DEFINITION,
  BEAT_TO_BEAT_DEFINITION,
  BREATHING_RATE_DEFINITION,
  HRV_DEFINITION,
  NIGHTLY_RECHARGE_DEFINITION,
  OVERNIGHT_HR_DEFINITION,
  SLEEP_SCORE_DEFINITION,
} from "../lib/recoveryMetrics";
import MetricHint from "./MetricHint.vue";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

describe("MetricHint", () => {
  it("explains training-load and power metrics on the info control", async () => {
    const cases = [
      { metric: "tss" as const, label: "TSS definition", hint: TSS_DEFINITION },
      { metric: "if" as const, label: "IF definition", hint: IF_DEFINITION },
      { metric: "fitness" as const, label: "Fitness definition", hint: FITNESS_DEFINITION },
      { metric: "fatigue" as const, label: "Fatigue definition", hint: FATIGUE_DEFINITION },
      { metric: "form" as const, label: "Form definition", hint: FORM_DEFINITION },
      { metric: "ftp" as const, label: "FTP definition", hint: FTP_DEFINITION },
      { metric: "map" as const, label: "MAP definition", hint: MAP_DEFINITION },
      { metric: "lt1" as const, label: "LT1 definition", hint: LT1_DEFINITION },
      { metric: "lt2" as const, label: "LT2 definition", hint: LT2_DEFINITION },
      { metric: "vt1" as const, label: "VT1 definition", hint: VT1_DEFINITION },
      { metric: "vt2" as const, label: "VT2 definition", hint: VT2_DEFINITION },
      { metric: "lthr" as const, label: "LTHR definition", hint: LTHR_DEFINITION },
      { metric: "hrmax" as const, label: "HRmax definition", hint: HR_MAX_DEFINITION },
      { metric: "cp" as const, label: "CP definition", hint: CP_DEFINITION },
      { metric: "wprime" as const, label: "W′ definition", hint: W_PRIME_DEFINITION },
      { metric: "k" as const, label: "k definition", hint: K_DEFINITION },
      {
        metric: "sleepscore" as const,
        label: "Sleep score definition",
        hint: SLEEP_SCORE_DEFINITION,
      },
      {
        metric: "nightlyrecharge" as const,
        label: "Nightly Recharge definition",
        hint: NIGHTLY_RECHARGE_DEFINITION,
      },
      { metric: "anscharge" as const, label: "ANS charge definition", hint: ANS_CHARGE_DEFINITION },
      { metric: "hrv" as const, label: "HRV definition", hint: HRV_DEFINITION },
      {
        metric: "beattobeat" as const,
        label: "Beat-to-beat definition",
        hint: BEAT_TO_BEAT_DEFINITION,
      },
      {
        metric: "overnighthr" as const,
        label: "Overnight HR definition",
        hint: OVERNIGHT_HR_DEFINITION,
      },
      {
        metric: "breathing" as const,
        label: "Breathing definition",
        hint: BREATHING_RATE_DEFINITION,
      },
    ];

    for (const { metric, label, hint } of cases) {
      const wrapper = mount(MetricHint, { props: { metric } });
      expect(wrapper.find(`[aria-label="${label}"]`).exists()).toBe(true);
      await wrapper.get(".floating-tooltip").trigger("mouseenter");
      expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(hint);
      wrapper.unmount();
    }
  });

  it("adds a note under the definition when one is given", async () => {
    const wrapper = mount(MetricHint, {
      props: { metric: "ftp", note: "Set on Jul 1, 2026" },
    });

    await wrapper.get(".floating-tooltip").trigger("mouseenter");

    const tooltip = document.body.querySelector('[role="tooltip"]');
    expect(tooltip?.querySelector(".definition")?.textContent).toBe(FTP_DEFINITION);
    expect(tooltip?.querySelector(".note")?.textContent).toBe("Set on Jul 1, 2026");
  });

  it("keeps the plain definition when no note is given", async () => {
    const wrapper = mount(MetricHint, { props: { metric: "ftp" } });

    await wrapper.get(".floating-tooltip").trigger("mouseenter");

    const tooltip = document.body.querySelector('[role="tooltip"]');
    expect(tooltip?.querySelector(".note")).toBeNull();
    expect(tooltip?.textContent).toBe(FTP_DEFINITION);
  });
});
