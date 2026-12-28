import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartSeriesToggle from "./ChartSeriesToggle.vue";

describe("ChartSeriesToggle", () => {
  it("omits the section for a single curve", () => {
    const wrapper = mount(ChartSeriesToggle, {
      props: {
        modelValue: ["power"],
        items: [{ value: "power", label: "Power (W)", color: "var(--data-brand)" }],
      },
    });

    expect(wrapper.find("section").exists()).toBe(false);
  });

  it("hides a curve while keeping the section order", async () => {
    const wrapper = mount(ChartSeriesToggle, {
      props: {
        modelValue: ["power", "hr"],
        items: [
          { value: "power", label: "Power (W)", color: "var(--data-brand)" },
          { value: "hr", label: "Heart rate (bpm)", color: "var(--data-negative)" },
        ],
      },
    });

    expect(wrapper.get("h3").text()).toBe("Curves");

    const heartRate = wrapper.findAll("button").find((item) => item.text().includes("Heart rate"))!;
    expect(heartRate.attributes("aria-pressed")).toBe("true");
    await heartRate.trigger("click");

    expect(wrapper.emitted("update:modelValue")).toEqual([[["power"]]]);
  });
});
