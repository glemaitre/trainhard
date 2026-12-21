import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import type { TimeWindow } from "../lib/timeWindow";

function mountWithWindow(modelValue: TimeWindow = { preset: "3m" }) {
  return mount(
    {
      components: { ChartLegendSelect, TimeWindowSelect },
      props: { modelValue: { type: Object, required: true } },
      emits: ["update:modelValue"],
      template: `
        <ChartLegendSelect title="Fitness–Fatigue" :range="{ start: 'May 24, 2026', end: 'Aug 22, 2026' }">
          <template #default="{ close }">
            <TimeWindowSelect
              :model-value="modelValue"
              @update:model-value="$emit('update:modelValue', $event)"
              @done="close"
            />
          </template>
        </ChartLegendSelect>
      `,
    },
    { props: { modelValue } }
  );
}

describe("TimeWindowSelect", () => {
  it("opens under a chart title and lists time-of-interest choices", async () => {
    const wrapper = mountWithWindow();

    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.text()).toContain("Fitness–Fatigue");
    // Only the dates carry the brand colour; the connecting words stay tertiary.
    expect(trigger.findAll(".date").map((date) => date.text())).toEqual([
      "May 24, 2026",
      "Aug 22, 2026",
    ]);
    await trigger.trigger("click");

    expect(wrapper.get(".heading").text()).toBe("Time of interest");
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options.map((option) => option.text())).toEqual([
      "Last month",
      "Last 3 months",
      "Last 6 months",
      "Last 12 months",
    ]);
    // The custom window is set inline through the date fields, not a menu row.
    expect(wrapper.findAll(".range input")).toHaveLength(2);
  });

  it("emits the picked preset", async () => {
    const wrapper = mountWithWindow();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.findAll('[role="menuitemradio"]')[2].trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("only emits a custom range once both dates are applied", async () => {
    const wrapper = mountWithWindow();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const [start, end] = wrapper.findAll(".range input");
    await start.setValue("2026-01-01");
    await end.setValue("2026-03-31");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();

    await wrapper.get(".apply").trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([
      { preset: "custom", start: "2026-01-01", end: "2026-03-31" },
    ]);
  });

  it("refuses a range that ends before it starts", async () => {
    const wrapper = mountWithWindow({ preset: "custom", start: "2026-03-01", end: "2026-03-31" });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.findAll(".range input")[1].setValue("2026-02-01");

    expect(wrapper.get(".apply").attributes("disabled")).toBeDefined();
  });
});
