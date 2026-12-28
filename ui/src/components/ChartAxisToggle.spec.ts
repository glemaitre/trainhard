import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartAxisToggle from "./ChartAxisToggle.vue";

describe("ChartAxisToggle", () => {
  it("lists time and distance as a segmented selector", () => {
    const wrapper = mount(ChartAxisToggle, { props: { modelValue: "time" } });

    expect(wrapper.get("h3").text()).toBe("X-axis");
    expect(wrapper.get('[role="group"]').attributes("aria-label")).toBe("X-axis");
    const options = wrapper.findAll("button");
    expect(options.map((option) => option.text())).toEqual(["Time", "Distance"]);
    expect(options[0].attributes("aria-pressed")).toBe("true");
    expect(options[0].classes()).toContain("active");
    expect(options[1].attributes("aria-pressed")).toBe("false");
  });

  it("emits the chosen domain", async () => {
    const wrapper = mount(ChartAxisToggle, { props: { modelValue: "time" } });

    await wrapper.findAll("button")[1].trigger("click");
    expect(wrapper.emitted("update:modelValue")).toEqual([["distance"]]);
  });

  it("disables distance when the ride has none", async () => {
    const wrapper = mount(ChartAxisToggle, {
      props: { modelValue: "time", distanceDisabled: true },
    });

    const distance = wrapper.findAll("button")[1];
    expect(distance.attributes("disabled")).toBeDefined();
    await distance.trigger("click");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });
});
