import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import EffortSlider from "./EffortSlider.vue";

const levels = [0, 500, 1000, 1500, 2000, 2500];

function mountSlider(props: Record<string, unknown> = {}) {
  return mount(EffortSlider, {
    props: {
      modelValue: 1000,
      levels,
      maxValue: 1500,
      ...props,
    },
  });
}

describe("EffortSlider", () => {
  it("shows the selected value in the curve color and Fresh at zero", async () => {
    const wrapper = mountSlider();
    const slider = wrapper.get('[role="slider"]');
    expect(slider.attributes("aria-valuenow")).toBe("1000");
    expect(slider.attributes("aria-valuetext")).toBe("≥1,000 kJ before the effort");
    expect(slider.attributes("aria-valuemax")).toBe("1500");
    expect(wrapper.get(".caption").text()).toBe("1,000 kJ");
    expect(wrapper.get(".caption").attributes("style")).toContain("color");

    await wrapper.setProps({ modelValue: 0 });
    expect(wrapper.get(".caption").text()).toBe("Fresh");
    expect(wrapper.get('[role="slider"]').attributes("aria-valuetext")).toBe("Fresh");
  });

  it("thins labels but keeps a tick for every level", () => {
    const wrapper = mountSlider({ levels: [0, 500, 1000, 1500, 2000, 2500, 3000] });
    expect(wrapper.findAll(".tick")).toHaveLength(7);
    const labels = wrapper.findAll(".tick-label").map((label) => label.text());
    expect(labels[0]).toBe("Fresh");
    expect(labels).toContain("1,000");
    expect(labels[labels.length - 1]).toBe("3,000");
    expect(labels.length).toBeLessThanOrEqual(5);
  });

  it("moves with arrow keys, Home and End, stopping at the hatched edge", async () => {
    const wrapper = mountSlider({ modelValue: 0 });
    const slider = wrapper.get('[role="slider"]');

    await slider.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([500]);
    await wrapper.setProps({ modelValue: 500 });
    await slider.trigger("keydown", { key: "End" });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([1500]);
    await wrapper.setProps({ modelValue: 1500 });
    await slider.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([1500]);
    expect(wrapper.emitted("update:modelValue")).toHaveLength(2);
    await slider.trigger("keydown", { key: "Home" });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([0]);
  });

  it("snaps pointer clicks and drags to reachable levels only", async () => {
    const wrapper = mountSlider({ modelValue: 0 });
    const slider = wrapper.get('[role="slider"]');
    const scale = wrapper.get(".scale");
    scale.element.getBoundingClientRect = () =>
      ({ left: 0, width: 500, top: 0, height: 36, right: 500, bottom: 36 }) as DOMRect;

    await slider.trigger("pointerdown", { button: 0, clientX: 200, pointerId: 1 });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([1000]);

    await wrapper.setProps({ modelValue: 1000 });
    await slider.trigger("pointermove", { clientX: 500, pointerId: 1 });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([1500]);
    await slider.trigger("pointerup", { pointerId: 1 });

    await slider.trigger("pointerdown", { button: 0, clientX: 450, pointerId: 2 });
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([1500]);
  });

  it("disables pointer and keyboard input with a hint", async () => {
    const wrapper = mountSlider({
      modelValue: 500,
      disabled: true,
      hint: "Clear the selected range to set an effort level",
    });
    const slider = wrapper.get('[role="slider"]');
    expect(slider.attributes("aria-disabled")).toBe("true");
    expect(slider.attributes("tabindex")).toBe("-1");
    expect(wrapper.text()).toContain("Clear the selected range to set an effort level");

    await slider.trigger("keydown", { key: "ArrowRight" });
    await slider.trigger("pointerdown", { button: 0, clientX: 200, pointerId: 1 });
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });
});
