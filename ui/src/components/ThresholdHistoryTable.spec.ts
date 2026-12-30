import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { ThresholdEvent, ThresholdMetric } from "../lib/api";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";

const events: ThresholdEvent[] = [
  {
    id: 2,
    athlete_id: "a1",
    metric: "map",
    value: 400,
    source: "estimate",
    effective_on: "2026-08-01",
    created_at: "2026-08-02T10:00:00Z",
    updated_at: "2026-08-02T10:00:00Z",
  },
  {
    id: 1,
    athlete_id: "a1",
    metric: "ftp",
    value: 310,
    source: "ftp_20min",
    effective_on: "2026-08-01",
    created_at: "2026-08-02T10:00:00Z",
    updated_at: "2026-08-02T10:00:00Z",
  },
];

function mountTable(items: ThresholdEvent[], extra: Record<string, unknown> = {}) {
  return mount(ThresholdHistoryTable, {
    props: {
      items,
      total: items.length,
      page: 1,
      pageSize: 20,
      loading: false,
      error: null,
      deletingId: null,
      ...extra,
    },
  });
}

function event(
  metric: ThresholdMetric,
  id: number,
  value = 200,
  source = "manual"
): ThresholdEvent {
  return {
    ...events[0],
    id,
    metric,
    value,
    source,
  };
}

describe("ThresholdHistoryTable", () => {
  it("renders entries and emits pagination", async () => {
    const wrapper = mount(ThresholdHistoryTable, {
      props: {
        items: events,
        total: 12,
        page: 1,
        pageSize: 10,
        loading: false,
        error: null,
        deletingId: null,
      },
    });
    expect(wrapper.text()).toContain("400 W");
    expect(wrapper.text()).toContain("310 W");
    expect(wrapper.text()).toContain("1–2 of 12 entries");
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("page")?.[0]).toEqual([2]);
  });

  it("labels weight entries in kilograms", () => {
    const wrapper = mountTable([{ ...events[0], metric: "weight_kg", value: 72.4 }]);
    expect(wrapper.text()).toContain("72.4 kg");
    expect(wrapper.find('button[aria-label^="Delete Weight entry"]').exists()).toBe(true);
  });

  it("formats FTP and MAP history with the current weight", () => {
    const wrapper = mountTable(events, { perKg: true, weightKg: 50 });
    expect(wrapper.text()).toContain("8.00 W/kg");
    expect(wrapper.text()).toContain("6.20 W/kg");
  });

  it("emits the selected entry for deletion", async () => {
    const wrapper = mountTable(events);
    await wrapper.get('button[aria-label^="Delete MAP entry"]').trigger("click");
    expect(wrapper.emitted("delete")?.[0]).toEqual([events[0]]);
  });

  it("labels all 13 metrics and formats HR, weight, and power values", () => {
    const metrics: [ThresholdMetric, string][] = [
      ["ftp", "FTP"],
      ["map", "MAP"],
      ["hr_max", "HRmax"],
      ["weight_kg", "Weight"],
      ["lthr", "LTHR"],
      ["lt1_watts", "LT1"],
      ["lt1_hr", "LT1 HR"],
      ["lt2_watts", "LT2"],
      ["lt2_hr", "LT2 HR"],
      ["vt1_watts", "VT1"],
      ["vt1_hr", "VT1 HR"],
      ["vt2_watts", "VT2"],
      ["vt2_hr", "VT2 HR"],
    ];
    const items = metrics.map(([metric], index) =>
      event(
        metric,
        index + 1,
        metric === "weight_kg"
          ? 70
          : metric.includes("hr") || metric === "hr_max" || metric === "lthr"
            ? 160
            : 200
      )
    );
    const wrapper = mountTable(items);
    for (const [, label] of metrics) {
      expect(wrapper.find(`button[aria-label^="Delete ${label} entry"]`).exists()).toBe(true);
    }
    expect(wrapper.text()).toContain("160 bpm");
    expect(wrapper.text()).toContain("70.0 kg");
    expect(wrapper.text()).toContain("200 W");
  });

  it("formats new power metrics per kilogram", () => {
    const wrapper = mountTable(
      ["lt1_watts", "lt2_watts", "vt1_watts", "vt2_watts"].map((metric, index) =>
        event(metric as ThresholdMetric, index + 1, 200)
      ),
      { perKg: true, weightKg: 50 }
    );
    expect(wrapper.text()).toContain("4.00 W/kg");
  });

  it("maps protocol slugs to clean labels and preserves fallback formatting", () => {
    const sources: [string, string][] = [
      ["lactate_mod_dmax", "Lactate step · Mod-Dmax"],
      ["lactate_baseline_4mmol", "Lactate step · Baseline +0.5 / 4.0 mmol/L"],
      ["mlss_30min", "MLSS 30-min"],
      ["field_proxy", "Field proxy · Aerobic drift / DFA α1"],
      ["cpet_ramp", "CPET Ramp · V-slope / RCP"],
      ["cpet_step", "CPET Step"],
      ["talk_test", "Field Talk Test"],
      ["lthr_20min", "20-min test"],
      ["lthr_30min", "30-min test"],
      ["field_test", "Field test"],
      ["custom_source", "custom source"],
    ];
    const wrapper = mountTable(
      sources.map(([source], index) => event("ftp", index + 1, 200, source))
    );
    for (const [, label] of sources) expect(wrapper.text()).toContain(label);
    for (const source of wrapper.findAll(".source")) {
      expect(getComputedStyle(source.element).textTransform).not.toBe("capitalize");
    }
  });
});
