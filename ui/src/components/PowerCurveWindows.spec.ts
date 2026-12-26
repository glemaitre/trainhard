import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import EffortSlider from "./EffortSlider.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import { defaultPowerCurveWindows, type PowerCurveWindow } from "../lib/powerCurveWindows";

function mountWindows(windows: PowerCurveWindow[] = defaultPowerCurveWindows(), props = {}) {
  return mount(PowerCurveWindows, { props: { modelValue: windows, ...props } });
}

describe("PowerCurveWindows", () => {
  it("renders each curve as a header and a collapsed date line", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), { rideCounts: { "pcw-1": 4 } });

    expect(wrapper.get(".heading").text()).toBe("Curves");
    expect(wrapper.get(".header .name").text()).toBe("Curve 1");
    expect(wrapper.get(".header .count").text()).toBe("4 rides");
    const dateLine = wrapper.get("button.date-line");
    expect(dateLine.attributes("aria-expanded")).toBe("false");
    expect(dateLine.text()).toContain("Date");
    expect(dateLine.text()).toContain("Last 3 months");
    expect(wrapper.findComponent({ name: "TimeWindowSelect" }).exists()).toBe(false);
    expect(wrapper.findComponent(EffortSlider).exists()).toBe(false);
  });

  it("expands one curve date, picks an option and collapses it", async () => {
    const windows: PowerCurveWindow[] = [
      { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
    ];
    const wrapper = mountWindows(windows);
    const dates = wrapper.findAll("button.date-line");

    await dates[0].trigger("click");
    expect(dates[0].attributes("aria-expanded")).toBe("true");
    expect(dates[1].attributes("aria-expanded")).toBe("false");
    expect(wrapper.findAllComponents({ name: "TimeWindowSelect" })).toHaveLength(1);

    await wrapper.findAll('[role="menuitemradio"]')[3].trigger("click");
    const emitted = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(emitted[0].window).toEqual({ preset: "1y" });
    expect(wrapper.get("button.date-line").attributes("aria-expanded")).toBe("false");
    expect(wrapper.findComponent({ name: "TimeWindowSelect" }).exists()).toBe(false);
  });

  it("shows a fixed curve's date as static text and its effort slider", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), {
      fixedCurve: {
        label: "This ride",
        color: "--data-brand",
        range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
      },
      reservedColors: ["--data-brand"],
      effortMaxWork: 2300,
      fixedMaxWork: 1200,
      fixedAfterWork: 0,
      perKg: false,
    });

    expect(wrapper.findAll(".curve")[0].classes()).toContain("fixed");
    expect(wrapper.get(".curve.fixed .name").text()).toBe("This ride");
    expect(wrapper.get(".curve.fixed .work").text()).toBe("1,200 kJ");
    const dateLine = wrapper.get(".curve.fixed .date-line");
    expect(dateLine.classes()).toContain("static");
    expect(dateLine.text()).toContain("Aug 19, 2026");
    expect(wrapper.get(".curve.fixed .date-line").element.tagName).not.toBe("BUTTON");
    expect(wrapper.get(".curve.fixed .effort-meta").text()).toContain("Effort");
    expect(wrapper.get(".curve.fixed .effort-meta").text()).toContain("Fresh");

    const slider = wrapper.findAllComponents(EffortSlider)[0];
    expect(slider.props("maxValue")).toBe(1200);
    expect(slider.props("showHeader")).toBe(false);
    expect(slider.find(".top").exists()).toBe(false);
    slider.vm.$emit("update:modelValue", 500);
    expect(wrapper.emitted("update:fixedAfterWork")?.[0]).toEqual([500]);
  });

  it("edits a comparison curve's afterWork through the effort slider", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), {
      effortMaxWork: 2300,
      maxWorks: { "pcw-1": 1500 },
      perKg: false,
    });
    const slider = wrapper.getComponent(EffortSlider);
    expect(slider.props("levels")).toEqual([0, 500, 1000, 1500, 2000]);
    expect(slider.props("maxValue")).toBe(1500);
    expect(wrapper.get(".header .effort-meta").text()).toContain("Effort");
    expect(wrapper.get(".header .effort-meta").text()).toContain("Fresh");

    slider.vm.$emit("update:modelValue", 500);
    const emitted = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(emitted[0].afterWork).toBe(500);
  });

  it("keeps a fixed ride first while all comparison curves remain removable", async () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), {
      fixedCurve: {
        label: "This ride",
        color: "--data-brand",
        range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
      },
      reservedColors: ["--data-brand"],
    });

    expect(wrapper.get('[aria-label^="Remove curve"]').attributes("disabled")).toBeUndefined();
    await wrapper.get('[aria-label^="Remove curve"]').trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([[]]);
  });

  it("always shows the remove cross, disabled while a single curve is left", async () => {
    const wrapper = mountWindows();

    const only = wrapper.get('[aria-label^="Remove curve"]');
    expect(only.attributes("disabled")).toBeDefined();

    await wrapper.get(".add").trigger("click");
    const added = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(added.map((item) => item.window.preset)).toEqual(["3m", "1m"]);

    await wrapper.setProps({ modelValue: added });
    const crosses = wrapper.findAll('[aria-label^="Remove curve"]');
    expect(crosses).toHaveLength(2);
    expect(crosses[0].attributes("disabled")).toBeUndefined();

    await crosses[1].trigger("click");
    const removed = wrapper.emitted("update:modelValue")?.[1]?.[0] as PowerCurveWindow[];
    expect(removed.map((item) => item.window.preset)).toEqual(["3m"]);
  });

  it("hides add once six windows are present", () => {
    const windows: PowerCurveWindow[] = [
      { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
      { id: "c", window: { preset: "1y" }, color: "--data-purple", afterWork: 0 },
      {
        id: "d",
        window: { preset: "custom", start: "2025-01-01", end: "2025-02-01" },
        color: "--data-violet",
        afterWork: 0,
      },
      {
        id: "e",
        window: { preset: "custom", start: "2025-03-01", end: "2025-04-01" },
        color: "--data-negative",
        afterWork: 0,
      },
      {
        id: "f",
        window: { preset: "custom", start: "2025-05-01", end: "2025-06-01" },
        color: "--data-slate-dark",
        afterWork: 0,
      },
    ];
    const wrapper = mountWindows(windows);
    expect(wrapper.find(".add").exists()).toBe(false);
  });
});
