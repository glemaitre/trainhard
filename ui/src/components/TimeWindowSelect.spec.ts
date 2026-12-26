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
          <TimeWindowSelect
            :model-value="modelValue"
            @update:model-value="$emit('update:modelValue', $event)"
          />
        </ChartLegendSelect>
      `,
    },
    { props: { modelValue } }
  );
}

async function openPanel(wrapper: ReturnType<typeof mountWithWindow>) {
  await wrapper.get("[data-dropdown-trigger]").trigger("click");
}

describe("TimeWindowSelect", () => {
  it("expands the legend title into a Date section", async () => {
    const wrapper = mountWithWindow();
    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.text()).toContain("Fitness–Fatigue");
    // Only the dates carry the brand colour; the connecting words stay tertiary.
    expect(trigger.findAll(".date").map((date) => date.text())).toEqual([
      "May 24, 2026",
      "Aug 22, 2026",
    ]);

    await openPanel(wrapper);

    expect(wrapper.get(".dropdown-panel").attributes("role")).toBeUndefined();
    expect(wrapper.get(".date-section .heading").text()).toBe("Date");
    const presets = wrapper.findAll(".segment");
    expect(presets.map((preset) => preset.text())).toEqual(["1 mo", "3 mo", "6 mo", "12 mo"]);
    expect(presets.map((preset) => preset.attributes("aria-pressed"))).toEqual([
      "false",
      "true",
      "false",
      "false",
    ]);
    expect(wrapper.findAll(".range input").map((input) => input.attributes("aria-label"))).toEqual([
      "From",
      "To",
    ]);
    expect(wrapper.find(".apply").exists()).toBe(false);
  });

  it("emits the picked preset and keeps the panel open", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    await wrapper.findAll(".segment")[2].trigger("click");

    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([{ preset: "6m" }]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.findAll(".segment")[2].attributes("aria-pressed")).toBe("true");
  });

  it("applies a custom range as soon as both dates are complete", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    const [start, end] = wrapper.findAll(".range input");
    await end.setValue("");
    await start.setValue("2026-01-01");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();

    await end.setValue("2026-03-31");
    expect(wrapper.emitted("update:modelValue")).toEqual([
      [{ preset: "custom", start: "2026-01-01", end: "2026-03-31" }],
    ]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });

  it("ignores reversed ranges, incomplete dates and a half-typed year", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    const [start, end] = wrapper.findAll(".range input");
    await end.setValue("");
    await start.setValue("2026-03-01");
    await end.setValue("2026-02-01");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();

    await start.setValue("0202-01-01");
    await end.setValue("2026-03-01");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();

    await start.setValue("2026-01-01");
    expect(wrapper.emitted("update:modelValue")).toEqual([
      [{ preset: "custom", start: "2026-01-01", end: "2026-03-01" }],
    ]);
  });

  it("shows the ride count on the right of the Date heading", () => {
    const wrapper = mount(TimeWindowSelect, {
      props: { modelValue: { preset: "3m" }, rideCount: 1 },
    });
    expect(wrapper.get(".heading-row .detail").text()).toBe("1 ride");

    const many = mount(TimeWindowSelect, {
      props: { modelValue: { preset: "3m" }, rideCount: 18 },
    });
    expect(many.get(".heading-row .detail").text()).toBe("18 rides");
  });

  it("omits the ride count when it is unknown", () => {
    const wrapper = mount(TimeWindowSelect, { props: { modelValue: { preset: "3m" } } });
    expect(wrapper.find(".detail").exists()).toBe(false);
  });
});
