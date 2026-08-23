import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ChartSeriesToggle from "./ChartSeriesToggle.vue";

describe("ChartSeriesToggle", () => {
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

    const heartRate = wrapper
      .findAll('[role="menuitemcheckbox"]')
      .find((item) => item.text().includes("Heart rate"))!;
    await heartRate.trigger("click");

    expect(wrapper.emitted("update:modelValue")).toEqual([[["power"]]]);
  });
});
