import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { IF_DEFINITION, TSS_DEFINITION } from "../lib/trainingLoad";
import MetricHint from "./MetricHint.vue";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

describe("MetricHint", () => {
  it("explains TSS and IF on the info control", async () => {
    const tss = mount(MetricHint, { props: { metric: "tss" } });
    const intensity = mount(MetricHint, { props: { metric: "if" } });

    const tssButton = tss.get('[aria-label="TSS definition"]');
    await tss.get(".floating-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(TSS_DEFINITION);
    expect(tssButton.attributes("aria-describedby")).toBe(
      document.body.querySelector('[role="tooltip"]')?.id
    );

    await tss.get(".floating-tooltip").trigger("mouseleave");
    await intensity.get(".floating-tooltip").trigger("mouseenter");
    expect(intensity.find('[aria-label="IF definition"]').exists()).toBe(true);
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(IF_DEFINITION);
  });
});
