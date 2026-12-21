import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import FloatingTooltip from "./FloatingTooltip.vue";
import PlotHintLegend from "./PlotHintLegend.vue";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

describe("PlotHintLegend", () => {
  it("uses the shared floating tooltip for an optional plot hint", async () => {
    const wrapper = mount(PlotHintLegend, {
      props: { title: "Power", hint: "Average power for each interval." },
    });

    expect(wrapper.findComponent(FloatingTooltip).props("placement")).toBe("bottom-end");
    await wrapper.get(".legend-info").trigger("mouseenter");

    const tooltip = document.body.querySelector<HTMLElement>('[role="tooltip"]');
    expect(tooltip?.textContent).toBe("Average power for each interval.");
    expect(wrapper.get('[aria-label="Power help"]').attributes("aria-describedby")).toBe(
      tooltip?.id
    );
  });

  it("omits the info control when there is no hint", () => {
    const wrapper = mount(PlotHintLegend, { props: { title: "Power" } });

    expect(wrapper.findComponent(FloatingTooltip).exists()).toBe(false);
  });
});
