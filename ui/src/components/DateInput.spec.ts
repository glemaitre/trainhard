import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import DateInput from "./DateInput.vue";

describe("DateInput", () => {
  it("shows the formatted date and opens the calendar on the current value", async () => {
    const wrapper = mount(DateInput, {
      props: { modelValue: "2026-08-23", label: "Sun, Aug 23, 2026", ariaLabel: "Workout date" },
    });
    const trigger = wrapper.get(".date-trigger");
    const field = wrapper.get<HTMLInputElement>(".date-field");
    const showPicker = vi.fn();
    Object.assign(field.element, { showPicker });

    expect(trigger.text()).toBe("Sun, Aug 23, 2026");
    expect(trigger.attributes("aria-label")).toBe("Workout date, Sun, Aug 23, 2026");

    await trigger.trigger("click");

    expect(field.element.value).toBe("2026-08-23");
    expect(showPicker).toHaveBeenCalledTimes(1);
  });

  it("publishes the date picked in the calendar", async () => {
    const wrapper = mount(DateInput, {
      props: { modelValue: "2026-08-23", label: "Sun, Aug 23, 2026" },
    });
    const field = wrapper.get<HTMLInputElement>(".date-field");

    await field.setValue("2026-09-01");
    await field.trigger("change");

    expect(wrapper.emitted("update:modelValue")).toEqual([["2026-09-01"]]);
  });

  it("ignores a cleared date", async () => {
    const wrapper = mount(DateInput, {
      props: { modelValue: "2026-08-23", label: "Sun, Aug 23, 2026" },
    });
    const field = wrapper.get<HTMLInputElement>(".date-field");

    await field.setValue("");
    await field.trigger("change");

    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("shows the formatted date as plain text when it cannot be edited", () => {
    const wrapper = mount(DateInput, {
      props: { modelValue: "2026-08-23", label: "Sun, Aug 23, 2026", disabled: true },
    });

    expect(wrapper.find(".date-trigger").exists()).toBe(false);
    expect(wrapper.get(".date-input.readonly").text()).toBe("Sun, Aug 23, 2026");
  });
});
