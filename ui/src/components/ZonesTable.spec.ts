import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ZonesTable from "./ZonesTable.vue";

const anchors = { ftp: 250, map: 400, lt1: 200, lt2: 300, vt1: 180, vt2: 280 };

describe("ZonesTable", () => {
  it("shows both legacy systems with ESIE naming when FTP and MAP are set", () => {
    const wrapper = mount(ZonesTable, { props: { ftp: 250, map: 320 } });
    expect(wrapper.text()).toContain("Coggan");
    expect(wrapper.text()).toContain("ESIE (MAP-based)");
    expect(wrapper.text()).not.toContain("Grappe");
    expect(wrapper.text()).toContain("Z4");
    expect(wrapper.text()).toContain("I4");
  });

  it("shows legacy zone bounds per kilogram with the current weight", () => {
    const wrapper = mount(ZonesTable, {
      props: { ftp: 250, map: 320, perKg: true, weightKg: 50 },
    });
    expect(wrapper.text()).toContain("FTP 5.00 W/kg");
    expect(wrapper.text()).toContain("MAP 6.40 W/kg");
    expect(wrapper.text()).toContain("3.80–4.50 W/kg");
  });

  it("prompts to set legacy anchors when both are missing", () => {
    const wrapper = mount(ZonesTable, { props: { ftp: null, map: null } });
    expect(wrapper.text()).toContain("Set MAP and FTP");
    expect(wrapper.find("table").exists()).toBe(false);
  });

  it("can hide the legacy threshold summary", () => {
    const wrapper = mount(ZonesTable, {
      props: { ftp: 250, map: 320, showSummary: false },
    });
    expect(wrapper.find(".anchor-row").exists()).toBe(false);
    expect(wrapper.text()).toContain("ESIE (MAP-based)");
  });

  it("renders one active Coggan convention with swatches and Max unchanged", () => {
    const wrapper = mount(ZonesTable, {
      props: { reference: "coggan", anchors, showSummary: false },
    });
    expect(wrapper.findAll("tbody tr")).toHaveLength(7);
    expect(wrapper.findAll(".zone-swatch")).toHaveLength(7);
    expect(wrapper.text()).toContain("Max");
    expect(wrapper.text()).not.toContain("Max FTP");
    expect(wrapper.text()).toContain("190–225 W");
  });

  it.each(["lactate", "ventilatory"] as const)(
    "renders %s zones and the compact domain bar",
    (reference) => {
      const wrapper = mount(ZonesTable, {
        props: { reference, anchors, showSummary: false },
      });
      expect(wrapper.find(".domain-bar").exists()).toBe(true);
      expect(wrapper.get(".domain-bar").text()).toContain("Moderate");
      expect(wrapper.get(".domain-bar").text()).toContain("Extreme");
      expect(wrapper.findAll("tbody tr")).toHaveLength(6);
      expect(wrapper.text()).toContain("Heavy");
      expect(wrapper.text()).toContain("Severe");
    }
  );

  it("formats active physiological zones per kilogram", () => {
    const wrapper = mount(ZonesTable, {
      props: { reference: "lactate", anchors, perKg: true, weightKg: 80 },
    });
    expect(wrapper.text()).toContain("2.00–2.50 W/kg");
  });

  it("omits the domain bar when requested and handles missing MAP", () => {
    const wrapper = mount(ZonesTable, {
      props: {
        reference: "lactate",
        anchors: { ...anchors, map: null },
        showDomains: false,
      },
    });
    expect(wrapper.find(".domain-bar").exists()).toBe(false);
    expect(wrapper.findAll("tbody tr")).toHaveLength(5);
    expect(wrapper.text()).toContain(">102% LT2");
  });

  it("shows an unset prompt instead of an empty active table", () => {
    const wrapper = mount(ZonesTable, {
      props: { reference: "ventilatory", anchors: { ftp: 250 } },
    });
    expect(wrapper.text()).toContain("Set Ventilatory (VT1/VT2) anchors");
    expect(wrapper.find("table").exists()).toBe(false);
  });
});
