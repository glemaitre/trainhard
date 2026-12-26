import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";
import EffortSlider from "./EffortSlider.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";
import { defaultPowerCurveWindows, type PowerCurveWindow } from "../lib/powerCurveWindows";
import { timeWindowBounds } from "../lib/timeWindow";

function mountWindows(windows: PowerCurveWindow[] = defaultPowerCurveWindows(), props = {}) {
  return mount(PowerCurveWindows, { props: { modelValue: windows, ...props } });
}

describe("PowerCurveWindows", () => {
  it("titles each curve by its dates and opens the first one", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), { rideCounts: { "pcw-1": 4 } });

    expect(wrapper.findAll(".heading").map((heading) => heading.text())).toEqual(["Date"]);
    expect(wrapper.text()).not.toContain("Curve 1");
    const title = wrapper.get(".curve-title");
    expect(title.text()).toContain("from");
    expect(title.text()).toContain("to");
    expect(title.attributes("aria-expanded")).toBe("true");

    const date = wrapper.get(".date-section");
    expect(date.get(".heading").text()).toBe("Date");
    expect(date.get(".detail").text()).toBe("4 rides");
    expect(wrapper.findComponent(TimeWindowSelect).exists()).toBe(true);
  });

  it("keeps one curve open at a time and closes a title on a second click", async () => {
    const windows: PowerCurveWindow[] = [
      { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
    ];
    const wrapper = mountWindows(windows);
    const titles = wrapper.findAll(".curve-title");

    expect(titles[0].attributes("aria-expanded")).toBe("true");
    expect(titles[1].attributes("aria-expanded")).toBe("false");

    await titles[1].trigger("click");
    expect(wrapper.get(".curve:nth-of-type(2) .curve-title").attributes("aria-expanded")).toBe(
      "true"
    );
    expect(wrapper.findAllComponents(TimeWindowSelect)).toHaveLength(1);
    expect(wrapper.get(".date-section .segment.selected").attributes("aria-pressed")).toBe("true");
    expect(wrapper.get(".date-section .segment.selected").text()).toBe("6 mo");

    await wrapper.get(".curve:nth-of-type(2) .curve-title").trigger("click");
    expect(
      wrapper.findAll(".curve-title").map((title) => title.attributes("aria-expanded"))
    ).toEqual(["false", "false"]);
    expect(wrapper.findComponent(TimeWindowSelect).exists()).toBe(false);
  });

  it("stays open on a curve while its date is chosen", async () => {
    const windows: PowerCurveWindow[] = [
      { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
    ];
    const wrapper = mountWindows(windows);

    await wrapper.findAll(".segment")[3].trigger("click");

    const emitted = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(emitted[0].window).toEqual({ preset: "1y" });
    // The curve stays expanded; only the title toggles it.
    expect(wrapper.findAllComponents(TimeWindowSelect)).toHaveLength(1);
    expect(wrapper.get(".curve-title").attributes("aria-expanded")).toBe("true");
  });

  it("stays open on a curve while its slider moves", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), {
      effortMaxWork: 2300,
      maxWorks: { "pcw-1": 1500 },
      perKg: false,
    });
    const slider = wrapper.getComponent(EffortSlider);
    expect(slider.props("levels")).toEqual([0, 500, 1000, 1500, 2000]);
    expect(slider.props("maxValue")).toBe(1500);

    slider.vm.$emit("update:modelValue", 500);
    const emitted = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(emitted[0].afterWork).toBe(500);
    expect(wrapper.findComponent(TimeWindowSelect).exists()).toBe(true);
  });

  it("shows the effort value as a chip in the curve title only", () => {
    const wrapper = mountWindows(
      [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 500 }],
      {
        effortMaxWork: 2300,
        maxWorks: { "pcw-1": 1500 },
        perKg: false,
      }
    );

    expect(wrapper.get(".curve-title .chip").text()).toBe("≥500 kJ");
    expect(wrapper.get(".curve-title").text()).not.toContain("Effort");
    expect(wrapper.get(".section-heading").text()).toContain("Effort");
    expect(wrapper.get(".section-heading").text()).toContain("work done before, kJ");
  });

  it("shows a fixed curve's label and date, with an Effort section only", () => {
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

    const fixed = wrapper.get(".curve.fixed");
    expect(fixed.get(".curve-title").text()).toContain("This ride");
    expect(fixed.get(".curve-title").text()).toContain("Aug 19, 2026");
    expect(fixed.findComponent(TimeWindowSelect).exists()).toBe(false);
    expect(fixed.get(".section-heading").text()).toContain("Ride reached 1,200 kJ");

    const slider = fixed.getComponent(EffortSlider);
    expect(slider.props("maxValue")).toBe(1200);
    expect(slider.props("showHeader")).toBe(false);
    expect(slider.find('[role="slider"]').attributes("aria-label")).toBe("Effort, this ride");
    slider.vm.$emit("update:modelValue", 500);
    expect(wrapper.emitted("update:fixedAfterWork")?.[0]).toEqual([500]);
  });

  it("shows a fixed heart-rate curve without any settings", () => {
    const wrapper = mountWindows(defaultPowerCurveWindows(), {
      fixedCurve: {
        label: "This ride",
        color: "--data-brand",
        range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
      },
      reservedColors: ["--data-brand"],
    });

    const fixed = wrapper.get(".curve.fixed");
    expect(fixed.find("button.curve-title").exists()).toBe(false);
    expect(fixed.findComponent(EffortSlider).exists()).toBe(false);
    // The first comparison curve takes the open slot instead.
    expect(wrapper.get(".curve:not(.fixed) .curve-title").attributes("aria-expanded")).toBe("true");
    expect(wrapper.findAllComponents(TimeWindowSelect)).toHaveLength(1);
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

    await wrapper.get('[aria-label^="Remove curve"]').trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([[]]);
  });

  it("hides the remove button while a single curve is left", async () => {
    const wrapper = mountWindows();

    expect(wrapper.find('[aria-label^="Remove curve"]').exists()).toBe(false);

    await wrapper.get(".add").trigger("click");
    const added = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    expect(added.map((item) => item.window.preset)).toEqual(["3m", "1m"]);

    await wrapper.setProps({ modelValue: added });
    const crosses = wrapper.findAll('[aria-label^="Remove curve"]');
    expect(crosses).toHaveLength(2);

    await crosses[1].trigger("click");
    const removed = wrapper.emitted("update:modelValue")?.[1]?.[0] as PowerCurveWindow[];
    expect(removed.map((item) => item.window.preset)).toEqual(["3m"]);
    await wrapper.setProps({ modelValue: removed });
    expect(wrapper.find('[aria-label^="Remove curve"]').exists()).toBe(false);
  });

  it("shows a loading cue on a curve and hides its stale chip and count", () => {
    const wrapper = mountWindows(
      [{ id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 500 }],
      {
        effortMaxWork: 2300,
        rideCounts: {},
        loadingIds: ["pcw-1"],
        fixedCurve: {
          label: "This ride",
          color: "--data-brand",
          range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
        },
        fixedLoading: true,
      }
    );

    expect(wrapper.findAll(".curve-title .loading").map((item) => item.text())).toEqual([
      "Loading…",
      "Loading…",
    ]);
    expect(wrapper.get(".curve:not(.fixed) .curve-title").text()).toContain("Loading…");
    expect(wrapper.find(".detail").exists()).toBe(false);
  });

  it("points each curve title at the settings it expands", () => {
    const wrapper = mountWindows();
    const title = wrapper.get(".curve-title");
    const controls = title.attributes("aria-controls");
    expect(controls).toBeTruthy();
    expect(wrapper.find(`#${controls}`).exists()).toBe(true);
  });

  it("does not keep a duplicate date choice selected", async () => {
    const start = timeWindowBounds({ preset: "3m" }).start;
    const wrapper = mount({
      components: { PowerCurveWindows },
      data: () => ({
        windows: [
          { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
          { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
        ] as PowerCurveWindow[],
      }),
      template: "<PowerCurveWindows v-model='windows' />",
    });

    await wrapper.get(".curve:nth-of-type(2) .curve-title").trigger("click");
    await wrapper.findAll(".segment")[1].trigger("click");
    await nextTick();

    const panel = wrapper.get(".date-section");
    expect(panel.get(".segment.selected").text()).toBe("6 mo");
    expect((panel.get('input[aria-label="From"]').element as HTMLInputElement).value).not.toBe(
      start
    );
  });

  it("moves focus to the next control after removing a curve", async () => {
    const wrapper = mount(
      {
        components: { PowerCurveWindows },
        data: () => ({
          windows: [
            { id: "a", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
            { id: "b", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
          ] as PowerCurveWindow[],
        }),
        template: "<PowerCurveWindows v-model='windows' />",
      },
      { attachTo: document.body }
    );

    await wrapper.findAll(".remove")[0]!.trigger("click");
    await nextTick();

    expect(wrapper.findAll(".curve-title")).toHaveLength(1);
    expect(document.activeElement).toBe(wrapper.get(".curve-title").element);
    wrapper.unmount();
  });

  it("opens a newly added curve", async () => {
    const wrapper = mountWindows();

    await wrapper.get(".add").trigger("click");
    const added = wrapper.emitted("update:modelValue")?.[0]?.[0] as PowerCurveWindow[];
    await wrapper.setProps({ modelValue: added });

    const titles = wrapper.findAll(".curve-title");
    expect(titles).toHaveLength(2);
    expect(titles[0].attributes("aria-expanded")).toBe("false");
    expect(titles[1].attributes("aria-expanded")).toBe("true");
    expect(wrapper.get(".date-section .segment.selected").text()).toBe("1 mo");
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
