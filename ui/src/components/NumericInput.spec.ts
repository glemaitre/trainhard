import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import NumericInput from "./NumericInput.vue";

function factory(
  modelValue: number | null,
  extra: { min?: number; max?: number; integer?: boolean; digits?: number; required?: boolean } = {}
) {
  const wrapper = mount(NumericInput, {
    attachTo: document.body,
    props: {
      modelValue,
      ...extra,
      "onUpdate:modelValue": async (value: number | null) => {
        await wrapper.setProps({ modelValue: value });
      },
    },
  });
  return wrapper;
}

function hintText(): string | null {
  return document.body.querySelector('[role="status"]')?.textContent ?? null;
}

describe("NumericInput", () => {
  afterEach(() => {
    document.body.replaceChildren();
    vi.useRealTimers();
  });

  it("emits a parsed value as the user types a complete number", async () => {
    const wrapper = factory(null, { integer: true, min: 0 });
    await wrapper.get("input").setValue("34");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([34]);
  });

  it("emits null for an empty optional field on blur", async () => {
    const wrapper = factory(12, { integer: true, min: 0 });
    await wrapper.get("input").setValue("");
    await wrapper.get("input").trigger("blur");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([null]);
  });

  it("reverts an empty required field to the last committed value", async () => {
    const wrapper = factory(12, { integer: true, required: true });
    await wrapper.get("input").setValue("");
    await wrapper.get("input").trigger("blur");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("12");
  });

  it("strips letters while typing and shows a warning", async () => {
    const wrapper = factory(40, { integer: true, min: 0 });
    await wrapper.get("input").setValue("12a3");
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("123");
    expect(hintText()).toBe("This field accepts numbers only.");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([123]);
  });

  it("blocks letter keys before they appear and shows a warning", async () => {
    const wrapper = factory(40, { integer: true, min: 0 });
    await wrapper.get("input").trigger("keydown", { key: "a" });
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("40");
    expect(hintText()).toBe("This field accepts numbers only.");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("strips a decimal point from integer fields and warns", async () => {
    const wrapper = factory(40, { integer: true });
    await wrapper.get("input").setValue("4.5");
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("45");
    expect(hintText()).toBe("This field accepts whole numbers only.");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([45]);
  });

  it("hides the warning after a short delay", async () => {
    vi.useFakeTimers();
    const wrapper = factory(40, { integer: true, min: 0 });
    await wrapper.get("input").trigger("keydown", { key: "x" });
    expect(hintText()).toBe("This field accepts numbers only.");
    await vi.advanceTimersByTimeAsync(2500);
    expect(hintText()).toBeNull();
  });

  it("clamps out-of-range values on blur", async () => {
    const wrapper = factory(80, { integer: true, min: 50, max: 100 });
    await wrapper.get("input").setValue("5");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    await wrapper.get("input").trigger("blur");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([50]);
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("50");
  });

  it("names the accepted range as soon as the maximum is passed", async () => {
    const wrapper = factory(80, { integer: true, min: 50, max: 100 });

    await wrapper.get("input").setValue("120");
    expect(hintText()).toBe("This field accepts values from 50 to 100.");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("drops the range warning once the value is back in range", async () => {
    const wrapper = factory(80, { integer: true, min: 50, max: 100 });

    await wrapper.get("input").setValue("120");
    expect(hintText()).not.toBeNull();
    await wrapper.get("input").setValue("90");
    expect(hintText()).toBeNull();
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([90]);
  });

  it("explains a value clamped up to the minimum on blur", async () => {
    const wrapper = factory(80, { integer: true, min: 50, max: 100 });

    await wrapper.get("input").setValue("5");
    expect(hintText()).toBeNull();
    await wrapper.get("input").trigger("blur");
    expect(hintText()).toBe("This field accepts values from 50 to 100.");
  });

  it("states a lone maximum without inventing a floor", async () => {
    const wrapper = factory(9.5, { max: 9999.9 });
    await wrapper.get("input").setValue("12345");
    expect(hintText()).toBe("This field accepts values of 9999.9 or less.");
  });

  it("states a lone minimum without inventing a ceiling", async () => {
    const wrapper = factory(80, { integer: true, min: 50 });
    await wrapper.get("input").setValue("5");
    await wrapper.get("input").trigger("blur");
    expect(hintText()).toBe("This field accepts values of 50 or more.");
  });

  it("stays quiet while typing when the field has no range", async () => {
    const wrapper = factory(40, { integer: true });
    await wrapper.get("input").setValue("123456");
    expect(hintText()).toBeNull();
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([123456]);
  });

  it("formats committed values with the requested digits", async () => {
    const wrapper = factory(3.5, { digits: 2 });
    const input = wrapper.get("input");

    expect((input.element as HTMLInputElement).value).toBe("3.50");
    await input.setValue("3.456");
    await input.trigger("blur");
    expect((input.element as HTMLInputElement).value).toBe("3.46");
  });

  it("keeps an in-progress decimal until blur", async () => {
    const wrapper = factory(1.2);
    await wrapper.get("input").setValue("3.");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    await wrapper.get("input").trigger("blur");
    expect((wrapper.get("input").element as HTMLInputElement).value).toBe("1.2");
  });
});
