import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PowerTargetFields from "./PowerTargetFields.vue";

describe("PowerTargetFields power units", () => {
  it("preserves unrounded watts and the typed display across unit switches", async () => {
    const wrapper = mount(PowerTargetFields, {
      props: {
        modelValue: { basis: "watts", value: 200 },
        perKg: true,
        weightKg: 72.4,
      },
    });
    const input = wrapper.get("input");

    await input.setValue("3.50");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([
      { basis: "watts", value: 253.4 },
    ]);

    await wrapper.setProps({ modelValue: { basis: "watts", value: 253.4 } });
    expect((input.element as HTMLInputElement).value).toBe("3.50");
    await input.trigger("blur");
    expect((input.element as HTMLInputElement).value).toBe("3.50");

    const emissions = wrapper.emitted("update:modelValue")?.length ?? 0;
    await wrapper.setProps({ perKg: false });
    expect((input.element as HTMLInputElement).value).toBe("253");
    expect(wrapper.emitted("update:modelValue")?.length).toBe(emissions);

    await wrapper.setProps({ perKg: true });
    expect((input.element as HTMLInputElement).value).toBe("3.50");
    expect(wrapper.emitted("update:modelValue")?.length).toBe(emissions);
    expect(wrapper.props("modelValue")).toEqual({ basis: "watts", value: 253.4 });

    const remounted = mount(PowerTargetFields, {
      props: {
        modelValue: { basis: "watts", value: 253.4 },
        perKg: true,
        weightKg: 72.4,
      },
    });
    expect((remounted.get("input").element as HTMLInputElement).value).toBe("3.50");
  });

  it("leaves percent-of-threshold inputs unchanged", async () => {
    const wrapper = mount(PowerTargetFields, {
      props: {
        modelValue: { basis: "ftp", value: 0.65 },
        perKg: true,
        weightKg: 72.4,
      },
    });
    const input = wrapper.get("input");

    expect((input.element as HTMLInputElement).value).toBe("65");
    await input.setValue("80");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([{ basis: "ftp", value: 0.8 }]);
  });
});
