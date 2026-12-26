import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import { timeWindowBounds, type TimeWindow } from "../lib/timeWindow";

/** A parent that accepts the emitted window, like the real legend users. */
function mountWithWindow(initial: TimeWindow = { preset: "3m" }) {
  return mount({
    components: { ChartLegendSelect, TimeWindowSelect },
    data: () => ({ value: initial as TimeWindow }),
    template: `
        <ChartLegendSelect title="Fitness–Fatigue" :range="{ start: 'May 24, 2026', end: 'Aug 22, 2026' }">
          <TimeWindowSelect v-model="value" />
        </ChartLegendSelect>
      `,
  });
}

/** A parent that ignores the emission, so the choice is rejected. */
function mountRejecting(modelValue: TimeWindow = { preset: "3m" }) {
  const wrapper = mount(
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
  return wrapper;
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

    expect(wrapper.get(".dropdown-panel").attributes("role")).toBe("group");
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

  it("applies the picked preset and keeps the panel open", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    await wrapper.findAll(".segment")[2].trigger("click");

    expect(wrapper.vm.value).toEqual({ preset: "6m" });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.findAll(".segment")[2].attributes("aria-pressed")).toBe("true");
  });

  it("applies a custom range as soon as both dates are complete", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    const [start, end] = wrapper.findAll(".range input");
    await end.setValue("");
    await start.setValue("2026-01-01");
    expect(wrapper.vm.value).toEqual({ preset: "3m" });

    await end.setValue("2026-03-31");
    expect(wrapper.vm.value).toEqual({ preset: "custom", start: "2026-01-01", end: "2026-03-31" });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });

  it("waits for Enter or blur while a date is typed", async () => {
    const bounds = timeWindowBounds({ preset: "3m" });
    const wrapper = mountWithWindow();
    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");

    await start.trigger("keydown", { key: "2" });
    await start.setValue("2026-01-01");
    expect(wrapper.vm.value).toEqual({ preset: "3m" });

    await start.trigger("keydown", { key: "Enter" });
    expect(wrapper.vm.value).toEqual({
      preset: "custom",
      start: "2026-01-01",
      end: bounds.end,
    });

    await start.trigger("keydown", { key: "1" });
    await start.setValue("2026-02-02");
    expect((wrapper.vm.value as TimeWindow).start).toBe("2026-01-01");
    await start.trigger("blur");
    expect((wrapper.vm.value as TimeWindow).start).toBe("2026-02-02");
  });

  it("applies a calendar pick at once because it sends no key press", async () => {
    const bounds = timeWindowBounds({ preset: "3m" });
    const wrapper = mountWithWindow();
    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");

    await start.setValue("2026-01-01");
    expect(wrapper.vm.value).toEqual({
      preset: "custom",
      start: "2026-01-01",
      end: bounds.end,
    });
  });

  it("ignores reversed ranges, incomplete dates and a half-typed year", async () => {
    const wrapper = mountWithWindow();

    await openPanel(wrapper);
    const [start, end] = wrapper.findAll(".range input");
    await end.setValue("");
    await start.setValue("2026-03-01");
    await end.setValue("2026-02-01");
    expect(wrapper.vm.value).toEqual({ preset: "3m" });

    await start.setValue("0202-01-01");
    await end.setValue("2026-03-01");
    expect(wrapper.vm.value).toEqual({ preset: "3m" });

    await start.setValue("2026-01-01");
    expect(wrapper.vm.value).toEqual({ preset: "custom", start: "2026-01-01", end: "2026-03-01" });
  });

  it("does nothing when an unedited date field is left or gets Enter", async () => {
    const wrapper = mountRejecting();

    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");
    await start.trigger("blur");
    await start.trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    expect(wrapper.findAll(".segment").map((preset) => preset.attributes("aria-pressed"))).toEqual([
      "false",
      "true",
      "false",
      "false",
    ]);
  });

  it("does nothing when an edited date is restored before leaving the field", async () => {
    const bounds = timeWindowBounds({ preset: "3m" });
    const wrapper = mountRejecting();

    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");
    await start.trigger("keydown", { key: "2" });
    await start.setValue("2026-01-01");
    await start.setValue(bounds.start);
    await start.trigger("blur");

    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    expect(wrapper.findAll(".segment")[1].attributes("aria-pressed")).toBe("true");
  });

  it("applies a typed date on an outside click and discards it on Escape", async () => {
    const bounds = timeWindowBounds({ preset: "3m" });
    const wrapper = mountWithWindow();
    document.body.appendChild(wrapper.element);
    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");
    (start.element as HTMLInputElement).focus();

    await start.trigger("keydown", { key: "0" });
    await start.setValue("2026-01-01");
    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    await nextTick();
    expect(wrapper.vm.value).toEqual({
      preset: "custom",
      start: "2026-01-01",
      end: bounds.end,
    });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);

    await openPanel(wrapper);
    const [nextStart] = wrapper.findAll(".range input");
    (nextStart.element as HTMLInputElement).focus();
    await nextStart.trigger("keydown", { key: "0" });
    await nextStart.setValue("2026-02-02");
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await nextTick();
    expect((wrapper.vm.value as TimeWindow).start).toBe("2026-01-01");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
    wrapper.unmount();
  });

  it("does not keep a rejected date choice selected", async () => {
    const wrapper = mountRejecting();
    const before = timeWindowBounds({ preset: "3m" });

    await openPanel(wrapper);
    const [start] = wrapper.findAll(".range input");
    expect((start.element as HTMLInputElement).value).toBe(before.start);

    await wrapper.findAll(".segment")[2].trigger("click");
    await nextTick();

    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([{ preset: "6m" }]);
    const presets = wrapper.findAll(".segment");
    expect(presets.map((preset) => preset.attributes("aria-pressed"))).toEqual([
      "false",
      "true",
      "false",
      "false",
    ]);
    expect((start.element as HTMLInputElement).value).toBe(before.start);
  });

  it("does not keep a rejected custom range selected", async () => {
    const wrapper = mountRejecting();
    const before = timeWindowBounds({ preset: "3m" });

    await openPanel(wrapper);
    const [start, end] = wrapper.findAll(".range input");
    await end.setValue("");
    await start.setValue("2026-01-01");
    await end.setValue("2026-03-31");
    await nextTick();

    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([
      { preset: "custom", start: "2026-01-01", end: "2026-03-31" },
    ]);
    expect((start.element as HTMLInputElement).value).toBe(before.start);
    expect((end.element as HTMLInputElement).value).toBe(before.end);
    expect(wrapper.findAll(".segment")[1].attributes("aria-pressed")).toBe("true");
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
