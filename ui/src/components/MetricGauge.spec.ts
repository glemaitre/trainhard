import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import MetricGauge from "./MetricGauge.vue";

const base = {
  label: "ANS charge",
  min: -10,
  max: 10,
  minLabel: "-10",
  maxLabel: "+10",
  band: "mid" as const,
};

describe("MetricGauge", () => {
  it("places the pill along the scale and shows both ends", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: 0, display: "0" },
    });

    const pill = wrapper.get(".pill");
    expect(pill.text()).toBe("0");
    expect(pill.attributes("style")).toContain("left: 50%");
    expect(pill.classes()).toContain("mid");
    expect(wrapper.get(".scale").text()).toContain("-10");
    expect(wrapper.get(".scale").text()).toContain("+10");
  });

  it("keeps a value at the end of the scale inside the track", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: -10, display: "-10.0", band: "low" },
    });

    const style = wrapper.get(".pill").attributes("style");
    expect(style).toContain("left: 0%");
    expect(style).toContain("translateX(-0%)");
  });

  it("clamps a value beyond the scale to the far end", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: 42, display: "42", band: "high" },
    });

    expect(wrapper.get(".pill").attributes("style")).toContain("left: 100%");
  });

  it("marks the reference point when one is given", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: 4, display: "4", reference: 0, referenceLabel: "0" },
    });

    expect(wrapper.get(".tick").attributes("style")).toContain("left: 50%");
    expect(wrapper.get(".tick-label").text()).toBe("0");
  });

  it("keeps the reference row in place when there is no reference", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: 4, display: "4" },
    });

    expect(wrapper.find(".tick-row").exists()).toBe(true);
    expect(wrapper.find(".tick-label").exists()).toBe(false);
  });

  it("greys the pill when there is no value", () => {
    const wrapper = mount(MetricGauge, {
      props: { ...base, value: null, display: "—" },
    });

    expect(wrapper.get(".pill").classes()).toContain("missing");
    expect(wrapper.find(".tick").exists()).toBe(false);
  });
});
