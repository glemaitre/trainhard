import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PowerZoneLegend from "./PowerZoneLegend.vue";

describe("PowerZoneLegend", () => {
  it("shows Grappe as selected and exposes all display modes", () => {
    const wrapper = mount(PowerZoneLegend, {
      props: {
        modelValue: "grappe",
        ftpAvailable: true,
        mapAvailable: true,
      },
    });

    expect(wrapper.get(".heading").text()).toBe("Zones");
    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options.map((option) => option.text())).toEqual([
      "No zones",
      "Coggan (FTP)",
      "Grappe (MAP)",
    ]);
    expect(options[2].attributes("aria-checked")).toBe("true");
  });

  it("emits no zones and disables systems with missing anchors", async () => {
    const wrapper = mount(PowerZoneLegend, {
      props: {
        modelValue: "grappe",
        ftpAvailable: false,
        mapAvailable: true,
      },
    });

    const options = wrapper.findAll('[role="menuitemradio"]');
    expect(options[1].attributes("disabled")).toBeDefined();

    await options[0].trigger("click");
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual(["none"]);
    expect(wrapper.emitted("done")).toHaveLength(1);
  });
});
