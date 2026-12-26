import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

describe("ChartLegendSelect", () => {
  it("puts a single range on the title row", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: { title: "Fitness–Fatigue", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
    });

    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.text()).toContain("Fitness–Fatigue");
    expect(trigger.findAll(".date").map((date) => date.text())).toEqual([
      "May 24, 2026",
      "Aug 22, 2026",
    ]);
    expect(trigger.find(".series").exists()).toBe(false);
  });

  it("stacks coloured windows under the metric title", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Mean Max Power",
        series: [
          { color: "var(--data-brand)", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
          { color: "var(--data-sky)", range: { start: "Aug 22, 2025", end: "Aug 22, 2026" } },
        ],
      },
    });

    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.get(".head").text()).toContain("Mean Max Power");
    expect(trigger.get(".head").text()).not.toContain("from");
    const rows = trigger.findAll(".series");
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain("May 24, 2026");
    expect(rows[1].text()).toContain("Aug 22, 2025");
  });

  it("shows an effort chip on legend rows", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Mean Max Power",
        series: [
          {
            color: "var(--data-brand)",
            range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
            chip: "≥1,000 kJ",
          },
        ],
      },
    });

    expect(wrapper.get("[data-dropdown-trigger] .series .chip").text()).toBe("≥1,000 kJ");
  });

  it("keeps the info control out of the trigger and on the title row", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: { title: "Fitness–Fatigue", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
      slots: {
        info: `
          <FloatingTooltip text="Model details">
            <button type="button" class="model-info-button" aria-label="Model details">
              <i class="fa-solid fa-circle-info"></i>
            </button>
          </FloatingTooltip>
        `,
      },
      global: { components: { FloatingTooltip } },
    });

    expect(wrapper.get(".info .model-info-button").attributes("aria-label")).toBe("Model details");
    expect(wrapper.get(".info").findComponent(FloatingTooltip).props("text")).toBe("Model details");
    expect(wrapper.get("[data-dropdown-trigger]").find(".model-info-button").exists()).toBe(false);
  });
});
