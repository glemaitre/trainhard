import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { RecoveryBaselines } from "../lib/recoveryBaseline";
import FloatingTooltip from "./FloatingTooltip.vue";
import MetricHint from "./MetricHint.vue";
import WorkspaceStatsPane from "./WorkspaceStatsPane.vue";

const baselines: RecoveryBaselines = {
  sleep_score: 78,
  hrv_avg: 51,
  overnight_hr_avg: 55,
  breathing_rate_avg: 13.2,
};

function mountPane(
  props: Partial<{
    mapWatts: number | null;
    ftpWatts: number | null;
    perKg: boolean;
    weightKg: number | null;
    hrMaxBpm: number | null;
    ctl: number | null;
    atl: number | null;
    tsb: number | null;
    mapSetOn: string | null;
    ftpSetOn: string | null;
    hrMaxSetOn: string | null;
    pmcDay: string | null;
    recoveryBaselines: RecoveryBaselines | null;
    collapsed: boolean;
    strip: boolean;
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
      mapSetOn: "2026-07-01",
      ftpSetOn: "2026-07-01",
      hrMaxSetOn: "2026-05-18",
      pmcDay: "2026-08-30",
      ...props,
    },
  });
}

describe("WorkspaceStatsPane", () => {
  it("renders the compact strip with FTP, MAP, CTL, ATL and TSB", () => {
    const wrapper = mountPane({ strip: true, tsb: -4.1 });
    const items = wrapper.findAll(".strip-item");

    expect(items.map((item) => item.get("dt").text())).toEqual(["FTP", "MAP", "CTL", "ATL", "TSB"]);
    expect(items.map((item) => item.get("dd .value").text())).toEqual([
      "250 W",
      "320 W",
      "50.2",
      "54.3",
      "-4.1",
    ]);
    expect(items[4].get("dd .value").classes()).toContain("negative");
    expect(
      mountPane({ strip: true, tsb: 6 }).get(".strip-item:last-child .value").classes()
    ).toContain("positive");
  });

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

  it("formats MAP and FTP with current weight without changing heart rate", () => {
    const wrapper = mountPane({ perKg: true, weightKg: 50 });

    expect(wrapper.text()).toContain("6.40 W/kg");
    expect(wrapper.text()).toContain("5.00 W/kg");
    expect(wrapper.text()).toContain("188 bpm");

    const collapsed = mountPane({ perKg: true, weightKg: 50, collapsed: true });
    expect(collapsed.findAll(".badge")[0].attributes("aria-label")).toBe("MAP 6.40 W/kg");
    expect(collapsed.findAllComponents(FloatingTooltip)[0].props("text")).toContain(
      "MAP — 6.40 W/kg"
    );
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

  it("colors positive and negative form values", () => {
    expect(mountPane({ tsb: 6 }).get("dd .value.positive").text()).toBe("+6.0");
    expect(mountPane({ tsb: -4.1 }).get("dd .value.negative").text()).toBe("-4.1");
    expect(mountPane({ tsb: 0 }).find("dd .value.positive, dd .value.negative").exists()).toBe(
      false
    );
  });

  it("puts every hint after the value rather than beside the label", () => {
    const wrapper = mountPane();

    expect(wrapper.findAll("dt .metric-hint")).toHaveLength(0);
    const hints = wrapper.findAllComponents(MetricHint);
    expect(hints).toHaveLength(6);
    expect(hints.map((hint) => hint.props("metric"))).toEqual([
      "map",
      "ftp",
      "hrmax",
      "fitness",
      "fatigue",
      "form",
    ]);
    expect(wrapper.findAll("dd").every((value) => value.find(".metric-hint").exists())).toBe(true);
  });

  it("dates thresholds as set and training load as of the day it was computed", () => {
    const notes = mountPane()
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));

    expect(notes).toEqual([
      "Set on Jul 1, 2026",
      "Set on Jul 1, 2026",
      "Set on May 18, 2026",
      "As of Aug 30, 2026",
      "As of Aug 30, 2026",
      "As of Aug 30, 2026",
    ]);
  });

  it("drops the date when the value or the day is missing", () => {
    const notes = mountPane({ mapWatts: null, pmcDay: null })
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));

    expect(notes).toEqual([null, "Set on Jul 1, 2026", "Set on May 18, 2026", null, null, null]);
  });

  it("folds to icon badges carrying the label, value and date in a tooltip", () => {
    const wrapper = mountPane({ collapsed: true });

    expect(wrapper.find("dl").exists()).toBe(false);
    const badges = wrapper.findAll(".badge");
    expect(badges).toHaveLength(6);
    expect(badges[0].attributes("aria-label")).toBe("MAP 320 W");
    expect(badges[0].get(".stat-icon").classes()).toContain("fa-bolt");
    expect(wrapper.findAllComponents(FloatingTooltip)[0].props("text")).toBe(
      "MAP — 320 W · Set on Jul 1, 2026"
    );
  });

  it("adds the recovery usual levels behind the training rows", () => {
    const wrapper = mountPane({ recoveryBaselines: baselines });

    const rows = wrapper.findAll(".row");
    expect(rows).toHaveLength(10);
    expect(rows.slice(6).map((row) => row.get("dt span").text())).toEqual([
      "Sleep score",
      "HRV",
      "Overnight HR",
      "Breathing",
    ]);

    expect(rows[6].get("dd .value").text()).toBe("78");
    expect(rows[6].find("dd .baseline").exists()).toBe(false);
    expect(rows[6].findComponent(MetricHint).props("note")).toBe("Usual last month");
    expect(rows[7].get("dd .value").text()).toBe("51 ms");
    expect(rows[8].get("dd .value").text()).toBe("55 bpm");
    expect(rows[9].get("dd .value").text()).toBe("13.2 /min");
  });

  it("keeps recovery rows out until a usual level is known", () => {
    expect(mountPane().findAll(".row")).toHaveLength(6);
    expect(mountPane({ recoveryBaselines: { sleep_score: 78 } }).findAll(".row")).toHaveLength(7);
  });

  it("carries the usual level into the collapsed tooltip", () => {
    const wrapper = mountPane({
      recoveryBaselines: baselines,
      collapsed: true,
    });

    expect(wrapper.findAll(".badge")).toHaveLength(10);
    expect(wrapper.findAllComponents(FloatingTooltip)[6].props("text")).toBe(
      "Sleep score — 78 · Usual last month"
    );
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

    const values = wrapper.findAll("dd .value");
    expect(values.map((item) => item.text())).toEqual(["—", "—", "—", "—", "—", "—"]);
    expect(wrapper.findAll("dd").every((item) => item.classes().includes("muted"))).toBe(true);
  });
});
