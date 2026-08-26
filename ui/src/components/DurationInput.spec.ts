import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import DurationInput from "./DurationInput.vue";

function factory(
  modelValue: number | null,
  extra: { min?: number; max?: number; required?: boolean; disabled?: boolean } = {}
) {
  const wrapper = mount(DurationInput, {
    attachTo: document.body,
    props: {
      modelValue,
      ariaLabel: "Workout duration",
      ...extra,
      "onUpdate:modelValue": async (value: number | null) => {
        await wrapper.setProps({ modelValue: value });
      },
    },
  });
  return wrapper;
}

function segment(wrapper: ReturnType<typeof factory>, name: string) {
  return wrapper.get(`[aria-label="Workout duration ${name}"]`);
}

describe("DurationInput", () => {
  afterEach(() => {
    document.body.replaceChildren();
  });

  it("formats seconds as fixed hour, minute, and second segments", () => {
    const wrapper = factory(3723);

    expect((segment(wrapper, "hours").element as HTMLInputElement).value).toBe("01");
    expect((segment(wrapper, "minutes").element as HTMLInputElement).value).toBe("02");
    expect((segment(wrapper, "seconds").element as HTMLInputElement).value).toBe("03");
  });

  it("shows placeholders for an optional null duration", () => {
    const wrapper = factory(null);

    expect(segment(wrapper, "hours").attributes("placeholder")).toBe("00");
    expect(segment(wrapper, "minutes").attributes("placeholder")).toBe("00");
    expect(segment(wrapper, "seconds").attributes("placeholder")).toBe("00");
    expect((segment(wrapper, "hours").element as HTMLInputElement).value).toBe("");
  });

  it("emits recomposed seconds after editing a complete segment", async () => {
    const wrapper = factory(3600);

    await segment(wrapper, "minutes").setValue("05");

    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([3900]);
  });

  it("filters non-digits from a segment", async () => {
    const wrapper = factory(3600);

    await segment(wrapper, "minutes").setValue("a5");

    expect((segment(wrapper, "minutes").element as HTMLInputElement).value).toBe("05");
    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([3900]);
  });

  it("clamps minute and second segments on blur", async () => {
    const wrapper = factory(3600);

    await segment(wrapper, "minutes").setValue("75");
    await segment(wrapper, "minutes").trigger("blur");

    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([7140]);
    expect((segment(wrapper, "minutes").element as HTMLInputElement).value).toBe("59");
  });

  it("clamps the combined duration to its configured bounds", async () => {
    const wrapper = factory(60, { min: 60, max: 3600 });

    await segment(wrapper, "hours").setValue("02");
    await segment(wrapper, "hours").trigger("blur");

    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([3600]);
    expect((segment(wrapper, "hours").element as HTMLInputElement).value).toBe("01");
  });

  it("highlights only the focused segment", async () => {
    const wrapper = factory(3600);

    await segment(wrapper, "minutes").trigger("focus");

    expect(segment(wrapper, "minutes").classes()).toContain("active");
    expect(segment(wrapper, "hours").classes()).not.toContain("active");
  });

  it("exposes required and disabled states on every segment", () => {
    const wrapper = factory(60, { required: true, disabled: true });

    for (const name of ["hours", "minutes", "seconds"]) {
      expect(segment(wrapper, name).attributes("required")).toBeDefined();
      expect(segment(wrapper, name).attributes("disabled")).toBeDefined();
    }
  });

  it("keeps a required null duration empty on blur", async () => {
    const wrapper = factory(null, { min: 1, required: true });

    await segment(wrapper, "hours").trigger("blur");

    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
    expect((segment(wrapper, "hours").element as HTMLInputElement).value).toBe("");
  });

  it("emits null when every optional segment is cleared", async () => {
    const wrapper = factory(3600);

    for (const name of ["hours", "minutes", "seconds"]) {
      await segment(wrapper, name).setValue("");
    }
    await segment(wrapper, "seconds").trigger("blur");

    expect(wrapper.emitted("update:modelValue")?.at(-1)).toEqual([null]);
  });
});
