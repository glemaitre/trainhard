import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import { defaultPowerCurveWindows, type PowerCurveWindow } from "../lib/powerCurveWindows";

function mountWindows(windows: PowerCurveWindow[] = defaultPowerCurveWindows()) {
  return mount(PowerCurveWindows, { props: { modelValue: windows } });
}

describe("PowerCurveWindows", () => {
  it("names each curve by its date range and keeps the editor folded", () => {
    const wrapper = mountWindows();

    expect(wrapper.get(".heading").text()).toBe("Curves");
    const range = wrapper.get(".range");
    expect(range.findAll(".date")).toHaveLength(2);
    expect(range.attributes("aria-expanded")).toBe("false");
    expect(wrapper.findComponent({ name: "TimeWindowSelect" }).exists()).toBe(false);
  });

  it("unfolds the time window editor from the range row", async () => {
    const wrapper = mountWindows();

    await wrapper.get(".range").trigger("click");
    expect(wrapper.get(".range").attributes("aria-expanded")).toBe("true");
    expect(wrapper.findComponent({ name: "TimeWindowSelect" }).exists()).toBe(true);

    await wrapper.findAll('[role="menuitemradio"]')[1].trigger("click");
    const emitted = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(emitted[0].window).toEqual({ preset: "6m" });
  });

  it("always shows the remove cross, disabled while a single curve is left", async () => {
    const wrapper = mountWindows();

    const only = wrapper.get('[aria-label^="Remove curve"]');
    expect(only.attributes("disabled")).toBeDefined();

    await wrapper.get(".add").trigger("click");
    const added = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(added.map((item) => item.window.preset)).toEqual(["3m", "6m"]);

    await wrapper.setProps({ modelValue: added });
    const crosses = wrapper.findAll('[aria-label^="Remove curve"]');
    expect(crosses).toHaveLength(2);
    expect(crosses[0].attributes("disabled")).toBeUndefined();

    await crosses[1].trigger("click");
    const removed = wrapper.emitted("update:modelValue")?.[1]?.[0] as PowerCurveWindow[];
    expect(removed.map((item) => item.window.preset)).toEqual(["3m"]);
  });

  it("keeps a fixed ride first while all comparison curves remain removable", async () => {
    const wrapper = mount(PowerCurveWindows, {
      props: {
        modelValue: defaultPowerCurveWindows(),
        fixedCurve: {
          label: "This ride",
          color: "--data-brand",
          range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        },
        reservedColors: ["--data-brand"],
      },
    });

    expect(wrapper.findAll(".curve")[0].classes()).toContain("fixed");
    expect(wrapper.findAll(".curve")[0].text()).toContain("This ride");
    expect(wrapper.get('[aria-label^="Remove curve"]').attributes("disabled")).toBeUndefined();

    await wrapper.get('[aria-label^="Remove curve"]').trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([[]]);
  });

  it("hides add once six windows are present", () => {
    const windows: PowerCurveWindow[] = [
      { id: "a", window: { preset: "3m" }, color: "--data-brand" },
      { id: "b", window: { preset: "6m" }, color: "--data-sky" },
      { id: "c", window: { preset: "1y" }, color: "--data-purple" },
      {
        id: "d",
        window: { preset: "custom", start: "2025-01-01", end: "2025-02-01" },
        color: "--data-violet",
      },
      {
        id: "e",
        window: { preset: "custom", start: "2025-03-01", end: "2025-04-01" },
        color: "--data-negative",
      },
      {
        id: "f",
        window: { preset: "custom", start: "2025-05-01", end: "2025-06-01" },
        color: "--data-slate-dark",
      },
    ];
    const wrapper = mountWindows(windows);
    expect(wrapper.find(".add").exists()).toBe(false);
  });
});
