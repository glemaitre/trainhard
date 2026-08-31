import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import FloatingTooltip from "./FloatingTooltip.vue";
import WorkspaceStatsPane from "./WorkspaceStatsPane.vue";

function mountPane(
  props: Partial<{
    mapWatts: number | null;
    ftpWatts: number | null;
    hrMaxBpm: number | null;
    ctl: number | null;
    atl: number | null;
    tsb: number | null;
    collapsed: boolean;
  }> = {}
) {
  return mount(WorkspaceStatsPane, {
    props: {
      mapWatts: 320,
      ftpWatts: 250,
      hrMaxBpm: 188,
      ctl: 50.2,
      atl: 54.3,
      tsb: -4.1,
      ...props,
    },
  });
}

describe("WorkspaceStatsPane", () => {
  it("renders MAP, FTP, HRmax, Fitness, Fatigue and Form", () => {
    const wrapper = mountPane();
    const text = wrapper.text();

    expect(text).toContain("MAP");
    expect(text).toContain("320 W");
    expect(text).toContain("FTP");
    expect(text).toContain("250 W");
    expect(text).toContain("HRmax");
    expect(text).toContain("188 bpm");
    expect(text).toContain("Fitness");
    expect(text).toContain("50.2");
    expect(text).toContain("Fatigue");
    expect(text).toContain("54.3");
    expect(text).toContain("Form");
    expect(text).toContain("-4.1");
  });

  it("leads every row with an icon", () => {
    const icons = mountPane().findAll("dt .stat-icon");

    expect(icons).toHaveLength(6);
    expect(icons[0].classes()).toContain("fa-bolt");
    expect(icons[2].classes()).toContain("fa-heart-pulse");
  });

  it("signs a non-negative form value", () => {
    expect(mountPane({ tsb: 6 }).text()).toContain("+6.0");
  });

  it("folds to icon badges carrying the label and value in a tooltip", () => {
    const wrapper = mountPane({ collapsed: true });

    expect(wrapper.find("dl").exists()).toBe(false);
    const badges = wrapper.findAll(".badge");
    expect(badges).toHaveLength(6);
    expect(badges[0].attributes("aria-label")).toBe("MAP 320 W");
    expect(badges[0].get(".stat-icon").classes()).toContain("fa-bolt");
    expect(wrapper.findAllComponents(FloatingTooltip)[0].props("text")).toBe("MAP — 320 W");
  });

  it("renders a muted dash when a value is unset", () => {
    const wrapper = mountPane({
      mapWatts: null,
      ftpWatts: null,
      hrMaxBpm: null,
      ctl: null,
      atl: null,
      tsb: null,
    });

    const values = wrapper.findAll("dd");
    expect(values.map((item) => item.text())).toEqual(["—", "—", "—", "—", "—", "—"]);
    expect(values.every((item) => item.classes().includes("muted"))).toBe(true);
  });
});
