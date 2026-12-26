import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PowerUnitToggle from "./PowerUnitToggle.vue";

describe("PowerUnitToggle", () => {
  it("emits the selected unit and marks it active", async () => {
    const wrapper = mount(PowerUnitToggle, {
      props: { perKg: false, weightKg: 72.4 },
    });
    const buttons = wrapper.findAll("button");

    await buttons[1].trigger("click");
    expect(wrapper.emitted("update:perKg")?.[0]).toEqual([true]);

    await wrapper.setProps({ perKg: true });
    expect(buttons[0].attributes("aria-pressed")).toBe("false");
    expect(buttons[1].attributes("aria-pressed")).toBe("true");

    await buttons[0].trigger("click");
    expect(wrapper.emitted("update:perKg")?.[1]).toEqual([false]);
  });

  it("disables W/kg with the profile hint when weight is missing", async () => {
    const wrapper = mount(PowerUnitToggle, {
      props: { perKg: true, weightKg: null },
    });
    const buttons = wrapper.findAll("button");

    expect(buttons[0].attributes("aria-pressed")).toBe("true");
    expect(buttons[1].attributes("disabled")).toBeDefined();
    expect(wrapper.text()).toContain("Set your weight in the profile to use W/kg");

    await buttons[1].trigger("click");
    expect(wrapper.emitted("update:perKg")).toBeUndefined();
  });
});
