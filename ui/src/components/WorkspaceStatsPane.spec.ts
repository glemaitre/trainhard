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

function mountPane(props: Partial<InstanceType<typeof WorkspaceStatsPane>["$props"]> = {}) {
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

    expect(icons).toHaveLength(7);
    expect(icons[0].classes()).toContain("fa-bolt");
    expect(icons[2].classes()).toContain("fa-heart-pulse");
    expect(icons[3].classes()).toContain("fa-weight-scale");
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
    expect(hints).toHaveLength(7);
    expect(hints.map((hint) => hint.props("metric"))).toEqual([
      "map",
      "ftp",
      "hrmax",
      "weight",
      "fitness",
      "fatigue",
      "form",
    ]);
    expect(wrapper.findAll("dd").every((value) => value.find(".metric-hint").exists())).toBe(true);
  });

  it("dates thresholds as set and training load as of the day it was computed", () => {
    const notes = mountPane({ weightKg: 72.4, weightSetOn: "2026-06-15" })
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));

    expect(notes).toEqual([
      "Set on Jul 1, 2026",
      "Set on Jul 1, 2026",
      "Set on May 18, 2026",
      "Set on Jun 15, 2026",
      "As of Aug 30, 2026",
      "As of Aug 30, 2026",
      "As of Aug 30, 2026",
    ]);
  });

  it("drops the date when the value or the day is missing", () => {
    const notes = mountPane({ mapWatts: null, pmcDay: null })
      .findAllComponents(MetricHint)
      .map((hint) => hint.props("note"));

    expect(notes).toEqual([
      null,
      "Set on Jul 1, 2026",
      "Set on May 18, 2026",
      null,
      null,
      null,
      null,
    ]);
  });

  it("folds to icon badges carrying the label, value and date in a tooltip", () => {
    const wrapper = mountPane({ collapsed: true });

    expect(wrapper.find("dl").exists()).toBe(false);
    const badges = wrapper.findAll(".badge");
    expect(badges).toHaveLength(7);
    expect(badges[0].attributes("aria-label")).toBe("MAP 320 W");
    expect(badges[0].get(".stat-icon").classes()).toContain("fa-bolt");
    expect(wrapper.findAllComponents(FloatingTooltip)[0].props("text")).toBe(
      "MAP — 320 W · Set on Jul 1, 2026"
    );
  });

  it("adds the recovery usual levels behind the training rows", () => {
    const wrapper = mountPane({ recoveryBaselines: baselines });

    const rows = wrapper.findAll(".row");
    expect(rows).toHaveLength(11);
    expect(rows.slice(7).map((row) => row.get("dt span").text())).toEqual([
      "Sleep score",
      "HRV",
      "Overnight HR",
      "Breathing",
    ]);

    expect(rows[7].get("dd .value").text()).toBe("78");
    expect(rows[7].find("dd .baseline").exists()).toBe(false);
    expect(rows[7].findComponent(MetricHint).props("note")).toBe("Usual last month");
    expect(rows[8].get("dd .value").text()).toBe("51 ms");
    expect(rows[9].get("dd .value").text()).toBe("55 bpm");
    expect(rows[10].get("dd .value").text()).toBe("13.2 /min");
  });

  it("keeps recovery rows out until a usual level is known", () => {
    expect(mountPane().findAll(".row")).toHaveLength(7);
    expect(mountPane({ recoveryBaselines: { sleep_score: 78 } }).findAll(".row")).toHaveLength(8);
  });

  it("carries the usual level into the collapsed tooltip", () => {
    const wrapper = mountPane({
      recoveryBaselines: baselines,
      collapsed: true,
    });

    expect(wrapper.findAll(".badge")).toHaveLength(11);
    expect(wrapper.findAllComponents(FloatingTooltip)[7].props("text")).toBe(
      "Sleep score — 78 · Usual last month"
    );
  });

  it.each([
    { power: "esie" as const, hr: "esie" as const, labels: ["MAP", "HRmax", "Weight"] },
    {
      power: "coggan" as const,
      hr: "coggan" as const,
      labels: ["FTP", "HRmax", "LTHR", "Weight"],
    },
    {
      power: "lactate" as const,
      hr: "lactate" as const,
      labels: ["LT1", "LT2", "HRmax", "LT1 HR", "LT2 HR", "Weight"],
    },
    {
      power: "ventilatory" as const,
      hr: "ventilatory" as const,
      labels: ["VT1", "VT2", "HRmax", "VT1 HR", "VT2 HR", "Weight"],
    },
  ])("shows active $power power and $hr HR anchors with Weight", ({ power, hr, labels }) => {
    const wrapper = mountPane({
      powerZoneReference: power,
      hrZoneReference: hr,
      weightKg: 72.4,
      powerAnchors: { ftp: 250, map: 320, lt1: 200, lt2: 280, vt1: 180, vt2: 260 },
      hrAnchors: { hrMax: 188, lthr: 170, lt1Hr: 150, lt2Hr: 180, vt1Hr: 145, vt2Hr: 175 },
      powerAnchorDates: {
        lt1: "2026-01-01",
        lt2: "2026-02-01",
        vt1: "2026-03-01",
        vt2: "2026-04-01",
      },
      hrAnchorDates: { lthr: "2026-05-01", lt1Hr: "2026-06-01", lt2Hr: "2026-07-01" },
    });
    const thresholdGroup = wrapper.get('[aria-label="Thresholds"]');
    expect(thresholdGroup.findAll("dt span").map((label) => label.text())).toEqual(labels);
    expect(thresholdGroup.text()).toContain("72.4 kg");
  });

  it("keeps the mobile strip on the active conventions", () => {
    const wrapper = mountPane({
      strip: true,
      powerZoneReference: "lactate",
      hrZoneReference: "coggan",
      powerAnchors: { lt1: 200, lt2: 280 },
      hrAnchors: { hrMax: 188, lthr: 170 },
    });
    const labels = wrapper.findAll(".strip-item dt").map((label) => label.text());
    expect(labels).toEqual(["LT1", "LT2", "HRmax", "LTHR", "Weight", "CTL", "ATL", "TSB"]);
    expect(labels).not.toContain("MAP");
    expect(labels).not.toContain("FTP");
  });

  it("renders a muted dash when a value is unset", () => {
    const wrapper = mountPane({
      mapWatts: null,
      ftpWatts: null,
      hrMaxBpm: null,
      weightKg: null,
      ctl: null,
      atl: null,
      tsb: null,
    });

    const values = wrapper.findAll("dd .value");
    expect(values.map((item) => item.text())).toEqual(["—", "—", "—", "—", "—", "—", "—"]);
    expect(wrapper.findAll("dd").every((item) => item.classes().includes("muted"))).toBe(true);
  });
});
