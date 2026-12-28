import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import PowerUnitToggle from "./PowerUnitToggle.vue";

afterEach(() => {
  document.body.querySelectorAll('[role="tooltip"]').forEach((element) => element.remove());
});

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

  it("marks W/kg unavailable and shows the profile hint only in its tooltip", async () => {
    const wrapper = mount(PowerUnitToggle, {
      props: { perKg: true, weightKg: null },
    });
    const buttons = wrapper.findAll("button");

    expect(buttons[0].attributes("aria-pressed")).toBe("true");
    expect(buttons[1].attributes("aria-disabled")).toBe("true");
    expect(buttons[1].attributes("disabled")).toBeUndefined();
    expect(buttons[1].attributes("aria-label")).toBeUndefined();
    expect(wrapper.text()).not.toContain("Set your weight in the profile to use W/kg");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();

    await wrapper.get(".floating-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "Set your weight in the profile to use W/kg"
    );
    expect(buttons[1].attributes("aria-describedby")).toBe(
      document.body.querySelector('[role="tooltip"]')?.id
    );

    await wrapper.get(".floating-tooltip").trigger("mouseleave");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();

    await buttons[1].trigger("click");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "Set your weight in the profile to use W/kg"
    );
    expect(wrapper.emitted("update:perKg")).toBeUndefined();

    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    await wrapper.vm.$nextTick();
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
  });

  it("opens the unavailable explanation from keyboard focus", async () => {
    const wrapper = mount(PowerUnitToggle, {
      props: { perKg: false, weightKg: null },
    });
    const button = wrapper.findAll("button")[1];

    await button.trigger("focusin");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "Set your weight in the profile to use W/kg"
    );
    expect(button.attributes("aria-describedby")).toBe(
      document.body.querySelector('[role="tooltip"]')?.id
    );

    await button.trigger("focusout");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
  });
});
