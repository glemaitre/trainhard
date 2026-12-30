import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import HrZonesTable from "./HrZonesTable.vue";

const anchors = {
  hrMax: 200,
  lthr: 170,
  lt1Hr: 150,
  lt2Hr: 180,
  vt1Hr: 145,
  vt2Hr: 175,
};

describe("HrZonesTable", () => {
  it("shows legacy ESIE rows from the hrMax prop", () => {
    const wrapper = mount(HrZonesTable, { props: { hrMax: 190 } });
    expect(wrapper.text()).toContain("ESIE (%HRmax)");
    expect(wrapper.text()).not.toContain("Grappe");
    expect(wrapper.text()).toContain("I1");
    expect(wrapper.text()).toContain("N/S");
    expect(wrapper.findAll(".zone-swatch")).toHaveLength(7);
    expect(wrapper.get(".zone-key").attributes("title")).toContain(" / ");
    expect(wrapper.find(".anchor-row").exists()).toBe(true);
  });

  it("can hide the HRmax summary", () => {
    const wrapper = mount(HrZonesTable, {
      props: { hrMax: 190, showSummary: false },
    });
    expect(wrapper.find(".anchor-row").exists()).toBe(false);
    expect(wrapper.text()).toContain("I1");
  });

  it("builds Coggan LTHR zones with an HRmax cap and no ESIE sensation column", () => {
    const wrapper = mount(HrZonesTable, {
      props: { reference: "coggan", anchors, showSummary: false },
    });
    expect(wrapper.findAll("tbody tr")).toHaveLength(5);
    expect(wrapper.text()).toContain("170–200 bpm");
    expect(wrapper.text()).toContain("≥100% LTHR");
    expect(wrapper.get(".zone-key").attributes("title")).toBeUndefined();
    expect(wrapper.find("th:last-child").text()).not.toBe("Sensation");
  });

  it.each(["lactate", "ventilatory"] as const)(
    "renders %s HR domains and an open Z5 without HRmax",
    (reference) => {
      const wrapper = mount(HrZonesTable, {
        props: { reference, anchors: { ...anchors, hrMax: null }, showSummary: false },
      });
      expect(wrapper.findAll("tbody tr")).toHaveLength(5);
      expect(wrapper.text()).toContain("Domain");
      expect(wrapper.text()).toContain("Moderate");
      expect(wrapper.text()).toContain("Severe");
      expect(wrapper.text()).toContain(">101%");
      expect(wrapper.text()).toContain(" bpm");
    }
  );

  it("shows an unset prompt when active anchors are missing", () => {
    const wrapper = mount(HrZonesTable, {
      props: { reference: "coggan", anchors: { hrMax: 200 } },
    });
    expect(wrapper.text()).toContain("Set Coggan (%LTHR) anchors");
    expect(wrapper.find("table").exists()).toBe(false);
  });
});
