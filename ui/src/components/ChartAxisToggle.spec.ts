import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartAxisToggle from "./ChartAxisToggle.vue";

describe("ChartAxisToggle", () => {
  it("lists time and distance as radios", () => {
    const wrapper = mount(ChartAxisToggle, { props: { modelValue: "time" } });

    expect(wrapper.get("h3").text()).toBe("X-axis");
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options.map((option) => option.text())).toEqual(["Time", "Distance"]);
    expect(options[0].attributes("aria-checked")).toBe("true");
    expect(options[1].attributes("aria-checked")).toBe("false");
  });

  it("emits the chosen domain", async () => {
    const wrapper = mount(ChartAxisToggle, { props: { modelValue: "time" } });

    await wrapper.findAll('[role="menuitemradio"]')[1].trigger("click");
    expect(wrapper.emitted("update:modelValue")).toEqual([["distance"]]);
  });

  it("disables distance when the ride has none", async () => {
    const wrapper = mount(ChartAxisToggle, {
      props: { modelValue: "time", distanceDisabled: true },
    });

    const distance = wrapper.findAll('[role="menuitemradio"]')[1];
    expect(distance.attributes("disabled")).toBeDefined();
    await distance.trigger("click");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });
});
