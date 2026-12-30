import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PowerZoneLegend from "./PowerZoneLegend.vue";

describe("PowerZoneLegend", () => {
  it("normalizes legacy grappe to the selected ESIE display mode", () => {
    const wrapper = mount(PowerZoneLegend, {
      props: { modelValue: "grappe", ftpAvailable: true, mapAvailable: true },
    });
    expect(wrapper.get(".heading").text()).toBe("Zones");
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options.map((option) => option.text())).toEqual([
      "No zones",
      "Coggan (FTP)",
      "ESIE (MAP)",
    ]);
    expect(options[2].attributes("aria-checked")).toBe("true");
  });

  it("lists and emits physiological conventions when available", async () => {
    const wrapper = mount(PowerZoneLegend, {
      props: {
        modelValue: "coggan",
        ftpAvailable: true,
        mapAvailable: true,
        lactateAvailable: true,
        ventilatoryAvailable: true,
      },
    });
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options.map((option) => option.text())).toEqual([
      "No zones",
      "Coggan (FTP)",
      "ESIE (MAP)",
      "Lactate (LT1/LT2)",
      "Ventilatory (VT1/VT2)",
    ]);
    await options[3].trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual(["lactate"]);
  });

  it("emits esie when selected and disables systems with missing anchors", async () => {
    const wrapper = mount(PowerZoneLegend, {
      props: { modelValue: "coggan", ftpAvailable: false, mapAvailable: true },
    });
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options[1].attributes("disabled")).toBeDefined();

    await options[2].trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual(["esie"]);
    expect(wrapper.emitted("done")).toHaveLength(1);

    await options[0].trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[1]).toEqual(["none"]);
  });
});
