import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ZonesTable from "./ZonesTable.vue";

describe("ZonesTable", () => {
  it("shows both systems when FTP and MAP are set", () => {
    const wrapper = mount(ZonesTable, { props: { ftp: 250, map: 320 } });
    expect(wrapper.text()).toContain("Coggan");
    expect(wrapper.text()).toContain("Grappe");
    expect(wrapper.text()).toContain("Z4");
    expect(wrapper.text()).toContain("I4");
  });

  it("prompts to set anchors when both are missing", () => {
    const wrapper = mount(ZonesTable, { props: { ftp: null, map: null } });
    expect(wrapper.text()).toContain("Set MAP and FTP");
    expect(wrapper.find("table").exists()).toBe(false);
  });

  it("can hide the threshold summary when the card header already shows it", () => {
    const wrapper = mount(ZonesTable, {
      props: { ftp: 250, map: 320, showSummary: false },
    });
    expect(wrapper.find(".anchor-row").exists()).toBe(false);
    expect(wrapper.text()).toContain("Coggan");
    expect(wrapper.text()).toContain("Grappe");
  });
});
