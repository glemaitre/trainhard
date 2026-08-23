import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import HrZonesTable from "./HrZonesTable.vue";

describe("HrZonesTable", () => {
  it("shows Grappe ESIE rows from HRmax", () => {
    const wrapper = mount(HrZonesTable, { props: { hrMax: 190 } });
    expect(wrapper.text()).toContain("I1");
    expect(wrapper.find(".anchor-row").exists()).toBe(true);
  });

  it("can hide the HRmax summary when the card header already shows it", () => {
    const wrapper = mount(HrZonesTable, {
      props: { hrMax: 190, showSummary: false },
    });
    expect(wrapper.find(".anchor-row").exists()).toBe(false);
    expect(wrapper.text()).toContain("I1");
  });
});
