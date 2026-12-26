import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { Line } from "vue-chartjs";
import { describe, expect, it, vi } from "vitest";
import type { AthleteFtp, AthleteMap } from "../lib/api";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import FtpChart from "./FtpChart.vue";
import MapChart from "./MapChart.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerDurability from "./PowerDurability.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
import ProfilePowerCard from "./ProfilePowerCard.vue";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options", "plugins"],
      template: "<div />",
    }),
  };
});

const ftpData: AthleteFtp = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  ride_count: 3,
  fit_points: [
    { duration_s: 180, max_power: 350 },
    { duration_s: 1200, max_power: 280 },
  ],
  ftp_20min: 270,
  ftp_60min: 255,
  cp2: null,
  ftp_cp2: null,
  cp3: null,
  ftp_cp3: null,
  fit_min_s: 180,
  fit_max_s: 1200,
  cp_to_ftp_ratio: 0.96,
};

const mapData: AthleteMap = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  ride_count: 3,
  slope: -20,
  intercept: 400,
  r_squared: 0.98,
  residual_sd: 4.2,
  fit_points: [
    { duration_s: 600, max_power: 360 },
    { duration_s: 1200, max_power: 340 },
    { duration_s: 3600, max_power: 310 },
  ],
  candidates: [{ duration_s: 300, max_power: 400, status: "in_band" }],
  map_power: 400,
  map_duration_s: 300,
  fit_min_s: 600,
  fit_max_s: 14400,
  candidate_min_s: 180,
  candidate_max_s: 420,
};

const windows: PowerCurveWindow[] = [
  { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
];

function mountCard(overrides: Partial<InstanceType<typeof ProfilePowerCard>["$props"]> = {}) {
  return mount(ProfilePowerCard, {
    props: {
      storedFtp: 250,
      storedMap: 320,
      perKg: false,
      weightKg: 72.4,
      storedFtpSource: "manual",
      storedMapSource: "manual",
      thresholdsUpdatedAt: "2026-08-01T10:00:00Z",
      ftpData: null,
      mapData: null,
      ftpChartData: null,
      mapChartData: null,
      ftpLoading: false,
      mapLoading: false,
      ftpError: null,
      mapError: null,
      tpFtp: null,
      estimateWindow: { preset: "3m" },
      powerCurveWindows: windows,
      powerCurveChartWindows: [
        {
          id: "pcw-1",
          label: "Last 3 months",
          colorToken: "--data-brand",
          points: [
            {
              duration_s: 60,
              max_power: 400,
              p50: null,
              p90: null,
              p95: null,
              p99: null,
              best_day: "2026-08-01",
              samples_count: 1,
              ride_count: 1,
            },
          ],
        },
      ],
      powerCurveLegendSeries: [
        {
          color: "var(--data-brand)",
          range: { start: "May 24, 2026", end: "Aug 22, 2026" },
        },
      ],
      powerCurveRideCounts: { "pcw-1": 3 },
      powerCurveHasChart: true,
      powerCurveLoading: false,
      powerCurveError: null,
      durabilityData: null,
      durabilityWindow: { preset: "3m" },
      durabilityLoading: false,
      durabilityError: null,
      ...overrides,
    },
  });
}

describe("ProfilePowerCard", () => {
  it("defaults to the power curve with saved thresholds in header badges", () => {
    const wrapper = mountCard();

    expect(wrapper.get(".title-text").text()).toContain("Power");
    expect(wrapper.get("#power-view-curve").attributes("aria-selected")).toBe("true");
    expect(wrapper.get("#power-view-zones").attributes("aria-selected")).toBe("false");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(true);
    expect(wrapper.get(".pills").text()).toContain("FTP 250 W");
    expect(wrapper.get(".pills").text()).toContain("MAP 320 W");
    expect(wrapper.find(".resize-handle").exists()).toBe(true);
  });

  it("updates threshold pills and zones with the shared power unit", async () => {
    const wrapper = mountCard({ perKg: true, weightKg: 50 });

    expect(wrapper.get(".pills").text()).toContain("FTP 5.00 W/kg");
    expect(wrapper.get(".pills").text()).toContain("MAP 6.40 W/kg");

    await wrapper.get("#power-view-zones").trigger("click");
    expect(wrapper.get("#power-panel-zones").text()).toContain("3.80–4.50 W/kg");

    await wrapper.getComponent(PowerUnitToggle).findAll("button")[0].trigger("click");
    expect(wrapper.emitted("update:perKg")?.[0]).toEqual([false]);
  });

  it("uses per-kg chart aggregates but keeps editor estimates and saves in watts", async () => {
    const wrapper = mountCard({
      perKg: true,
      weightKg: 50,
      ftpData,
      mapData,
      ftpChartData: {
        ...ftpData,
        ftp_20min: 5.4,
        ftp_60min: 5.1,
        cp2: { cp: 5.2, w_prime_j: 400, r_squared: 0.98 },
        ftp_cp2: 5,
        fit_points: ftpData.fit_points.map((point) => ({
          ...point,
          max_power: point.max_power / 50,
        })),
      },
      mapChartData: {
        ...mapData,
        map_power: 8,
        slope: -0.0094,
        intercept: 2.646,
        residual_sd: 0.0016,
        fit_points: mapData.fit_points.map((point) => ({
          ...point,
          max_power: point.max_power / 50,
        })),
        candidates: mapData.candidates.map((point) => ({
          ...point,
          max_power: point.max_power / 50,
        })),
      },
    });

    expect(wrapper.getComponent(PowerCurveCompare).props("unit")).toBe("W/kg");
    wrapper.vm.expand();
    await nextTick();

    const ftpChart = wrapper.getComponent(FtpChart);
    expect(ftpChart.props("perKg")).toBe(true);
    expect(ftpChart.text()).toContain("5.40 W/kg");
    expect(ftpChart.text()).toContain("400 J/kg");
    const ftpLine = ftpChart.findComponent(Line);
    const ftpOptions = ftpLine.props("options") as {
      scales: { y: { title: { text: string } } };
    };
    const ftpLineData = ftpLine.props("data") as {
      datasets: { data: { y: number }[] }[];
    };
    expect(ftpOptions.scales.y.title.text).toBe("Power (W/kg)");
    expect(ftpLineData.datasets.at(-1)!.data[0]!.y).toBe(7);
    expect(wrapper.get(".threshold-alternate").text()).toBe("5.00 W/kg");

    await wrapper.get("#estimate-view-map").trigger("click");
    const mapChart = wrapper.getComponent(MapChart);
    expect(mapChart.props("perKg")).toBe(true);
    expect(mapChart.text()).toContain("8.00 W/kg");
    expect(mapChart.text()).toContain("PO = -0.01 · ln(t) + 2.65");
    const mapLine = mapChart.findComponent(Line);
    const mapOptions = mapLine.props("options") as {
      scales: { y: { title: { text: string } } };
    };
    const mapLineData = mapLine.props("data") as {
      datasets: { data: { y: number }[] }[];
    };
    expect(mapOptions.scales.y.title.text).toBe("Power (W/kg)");
    expect(mapLineData.datasets[3]!.data[0]!.y).toBe(7.2);

    await wrapper.get('[aria-label^="using the following method"]').trigger("click");
    await wrapper
      .findAll('[role="menuitem"]')
      .find((item) => item.text().includes("20-min"))!
      .trigger("click");
    await wrapper.get(".sources .save").trigger("click");

    expect(wrapper.emitted("save")?.[0]?.[0]).toMatchObject({
      ftp_watts: 270,
      ftp_source: "ftp_20min",
    });
  });

  it("keeps watts when per-kg is requested without a weight", () => {
    const wrapper = mountCard({ perKg: true, weightKg: null });

    expect(wrapper.get(".pills").text()).toContain("FTP 250 W");
    expect(wrapper.get(".pills").text()).toContain("MAP 320 W");
    expect(wrapper.getComponent(PowerUnitToggle).props("perKg")).toBe(false);
  });

  it("offers a Durability tab that forwards the window and data to PowerDurability", async () => {
    const wrapper = mountCard({
      durabilityData: {
        athlete_id: "a",
        start: null,
        end: null,
        period: "3m",
        work_unit: "kj",
        per_kg: false,
        exclude_outliers: true,
        excluded_outliers: 0,
        ride_count: 2,
        max_work: 500,
        levels: [],
      },
      durabilityWindow: { preset: "3m" },
    });

    expect(wrapper.findAll("[role='tab']").map((tab) => tab.text())).toEqual([
      "Curve",
      "Durability",
      "Zones",
    ]);

    await wrapper.get("#power-view-durability").trigger("click");

    expect(wrapper.get("#power-view-durability").attributes("aria-selected")).toBe("true");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(false);
    const durability = wrapper.getComponent(PowerDurability);
    expect(durability.props("window")).toEqual({ preset: "3m" });
    expect(durability.props("data")?.ride_count).toBe(2);
    durability.vm.$emit("update:window", { preset: "6m" });
    expect(wrapper.emitted("update:durabilityWindow")?.[0]).toEqual([{ preset: "6m" }]);
  });

  it("switches to the zones table without duplicate threshold summaries or resizing", async () => {
    const wrapper = mountCard();

    await wrapper.get("#power-view-zones").trigger("click");

    expect(wrapper.get("#power-view-zones").attributes("aria-selected")).toBe("true");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(false);
    expect(wrapper.get("#power-panel-zones").text()).toContain("Coggan");
    expect(wrapper.get("#power-panel-zones").text()).toContain("Grappe");
    expect(wrapper.find("#power-panel-zones .anchor-row").exists()).toBe(false);
    expect(wrapper.find(".resize-handle").exists()).toBe(false);
  });

  it("shows persistent missing-value badges warning how to set them", () => {
    const wrapper = mountCard({ storedFtp: null, storedMap: null });

    expect(wrapper.get(".pills").text()).toContain("FTP not set");
    expect(wrapper.get(".pills").text()).toContain("MAP not set");
    expect(wrapper.findAll(".pill.ghost")).toHaveLength(2);

    const warnings = wrapper.findAll(".pills .warn");
    expect(warnings).toHaveLength(2);
    expect(warnings[0].attributes("title")).toContain("FTP is not set");
    expect(warnings[1].attributes("title")).toContain("MAP is not set");
    expect(mountCard().findAll(".pills .warn")).toHaveLength(0);
  });

  it("keeps curve window controls available when no curve can be drawn", async () => {
    const wrapper = mountCard({
      powerCurveChartWindows: [],
      powerCurveHasChart: false,
    });

    expect(wrapper.get("[data-dropdown-trigger]").text()).toContain("Mean Max Power");
    expect(wrapper.text()).toContain("No rides with power data in this window.");
    expect(wrapper.findComponent(PowerCurveCompare).exists()).toBe(true);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get(".add").trigger("click");
    expect(wrapper.emitted("update:powerCurveWindows")?.[0]?.[0]).toHaveLength(2);
  });

  it("keeps the legend panel open across an empty result, an error and a date choice", async () => {
    const wrapper = mountCard();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    const panel = wrapper.get(".dropdown-panel");
    expect(panel.findAll(".segment")).toHaveLength(4);
    expect(panel.text()).not.toContain("Curve 1");

    // The open panel holds form controls, not menu items.
    expect(panel.attributes("role")).toBe("group");

    await panel.findAll(".segment")[1].trigger("click");
    await panel.findAll(".segment")[2].trigger("click");
    expect(wrapper.emitted("update:powerCurveWindows")?.[0]?.[0]).toEqual([
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
    ]);
    expect(wrapper.emitted("update:powerCurveWindows")?.[1]?.[0]).toEqual([
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);

    await wrapper.setProps({
      powerCurveChartWindows: [],
      powerCurveHasChart: false,
      powerCurveLoading: false,
      powerCurveError: null,
    });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.get(".chart-placeholder").text()).toBe(
      "No rides with power data in this window."
    );

    await wrapper.setProps({
      powerCurveHasChart: false,
      powerCurveError: "Curve request failed",
    });
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.get(".chart-placeholder").text()).toBe("Curve request failed");

    await wrapper.find(".dropdown-panel").findAll(".segment")[3].trigger("click");
    expect(wrapper.emitted("update:powerCurveWindows")?.at(-1)?.[0]).toEqual([
      { id: "pcw-1", window: { preset: "1y" }, color: "--data-brand", afterWork: 0 },
    ]);
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
  });

  it("shows a failed refresh inside the plot and keeps the legend panel open", async () => {
    const wrapper = mountCard();

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.setProps({
      powerCurveChartWindows: [
        { id: "pcw-1", label: "Last 6 months", colorToken: "--data-brand", points: [] },
      ],
      powerCurveHasChart: false,
      powerCurveLoading: false,
      powerCurveError: "from Sep 27, 2026 to Dec 26, 2026: Curve request failed",
    });

    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    const windows = wrapper.findComponent(PowerCurveCompare).props("windows");
    expect(windows?.[0]?.points).toEqual([]);
    const placeholder = wrapper.get(".chart-placeholder");
    expect(placeholder.text()).toBe("from Sep 27, 2026 to Dec 26, 2026: Curve request failed");
    expect(placeholder.classes()).toContain("error");
  });

  it("shows the failed curve name beside the remaining curves", async () => {
    const wrapper = mountCard({
      powerCurveError: "from Jun 29, 2026 to Dec 26, 2026: Curve request failed",
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);
    expect(wrapper.find(".chart-placeholder").exists()).toBe(false);
    expect(wrapper.get(".chart-notice").text()).toBe(
      "from Jun 29, 2026 to Dec 26, 2026: Curve request failed"
    );
  });

  it("opens its details on demand, exposing all sections as nav anchors", async () => {
    const wrapper = mountCard({ ftpData });

    expect(wrapper.find("#block-power-estimate").exists()).toBe(false);

    wrapper.vm.expand();
    await nextTick();

    expect(wrapper.get("#block-power-estimate").get("h2").text()).toBe("Set MAP and FTP");
    expect(wrapper.get("#block-power-approach").get("h2").text()).toBe("Estimation approach");
    expect(wrapper.get("#block-power-approach").attributes("data-block-key")).toBe(
      "power-approach"
    );
    expect(wrapper.get("#block-power-history").get("h2").text()).toBe("History");
    expect(wrapper.emitted("expanded")).toEqual([[true]]);
  });

  it("splits the history into side-by-side FTP and MAP tables", async () => {
    const wrapper = mountCard({
      ftpHistory: { items: [], total: 24, page: 1, page_size: 10 },
      mapHistory: { items: [], total: 0, page: 1, page_size: 10 },
    });

    wrapper.vm.expand();
    await nextTick();

    const panes = wrapper.findAll("#block-power-history .history-pane");
    expect(panes).toHaveLength(2);
    expect(panes.map((pane) => pane.get("h3").text())).toEqual(["FTP", "MAP"]);

    await panes[0].get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("history-page")?.[0]).toEqual(["ftp", 2]);
  });

  it("keeps threshold definition and save behavior in the details", async () => {
    const wrapper = mountCard({
      storedFtp: null,
      storedMap: null,
      storedFtpSource: null,
      storedMapSource: null,
      thresholdsUpdatedAt: null,
      ftpData,
      powerCurveChartWindows: [],
      powerCurveHasChart: false,
    });

    await wrapper.get(".more").trigger("click");
    expect(wrapper.text()).toContain("Set MAP and FTP");
    expect(wrapper.get(".save").attributes("disabled")).toBeDefined();
    expect(wrapper.findAll(".threshold-meta")[0].text()).toBe("Never set");

    await wrapper.get('.thresholds [aria-label="Time of interest"]').trigger("click");
    await wrapper.findAll(".thresholds .segment")[2]!.trigger("click");
    expect(wrapper.emitted("update:estimateWindow")?.[0]).toEqual([{ preset: "6m" }]);
    // The Date section stays open after a preset is picked.
    expect(wrapper.find(".thresholds .dropdown-panel").exists()).toBe(true);

    await wrapper.get('[aria-label^="using the following method"]').trigger("click");
    const ftpItems = wrapper.findAll('[role="menuitem"]');
    await ftpItems.find((item) => item.text().includes("20-min"))!.trigger("click");
    const ftpCard = wrapper.findAll(".threshold")[0];
    expect(ftpCard.classes()).toContain("changed");
    expect(ftpCard.get(".threshold-flag").text()).toBe("New");
    expect(ftpCard.get(".threshold-meta").text()).toBe("Not saved yet");
    const save = wrapper.get(".sources .save");
    expect(save.attributes("disabled")).toBeUndefined();
    expect(save.find(".warn").exists()).toBe(true);
    await wrapper.get('input[aria-label="Power thresholds effective date"]').setValue("2026-07-01");
    await save.trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        ftp_watts: 270,
        map_watts: null,
        ftp_source: "ftp_20min",
        map_source: "estimate",
        threshold_effective_on: "2026-07-01",
      },
    ]);
  });

  it("shares the time window and switches between one FTP or MAP analysis", async () => {
    const wrapper = mountCard({
      ftpData,
      mapData,
      ftpChartData: ftpData,
      mapChartData: mapData,
    });

    await wrapper.get(".more").trigger("click");

    const [ftpCard, mapCard] = wrapper.findAll(".threshold");
    expect(ftpCard.get(".threshold-label").text()).toBe("FTP");
    expect(ftpCard.find('[aria-label="FTP definition"]').exists()).toBe(true);
    expect(mapCard.find('[aria-label="MAP definition"]').exists()).toBe(true);
    expect(ftpCard.get(".threshold-value").text()).toContain("250");
    expect(ftpCard.get(".threshold-unit").text()).toBe("W");
    expect(ftpCard.get(".threshold-date").text()).toMatch(/2026/);
    expect(ftpCard.get(".threshold-method .method-caption").text()).toBe(
      "using the following method"
    );
    expect(ftpCard.get(".threshold-method .period").text()).toBeTruthy();
    expect(mapCard.get(".threshold-value").text()).toContain("320");
    expect(wrapper.findComponent(FtpChart).exists()).toBe(true);
    expect(wrapper.find('[aria-label="CP definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="W′ definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="k definition"]').exists()).toBe(true);
    expect(wrapper.findComponent(MapChart).exists()).toBe(false);
    expect(wrapper.findAll(".estimates .resize-handle")).toHaveLength(1);

    await wrapper.get("#estimate-view-map").trigger("click");

    expect(wrapper.findComponent(FtpChart).exists()).toBe(false);
    expect(wrapper.findComponent(MapChart).exists()).toBe(true);
    expect(wrapper.find('[aria-label="MAP definition"]').exists()).toBe(true);
    expect(wrapper.get("#estimate-panel-map .methods").text()).toContain("Pinot & Grappe");
    expect(wrapper.findAll(".estimates .resize-handle")).toHaveLength(1);
  });

  it("offers FTP from the MAP estimate, the inverse of MAP from FTP", async () => {
    const wrapper = mountCard({
      storedFtpSource: null,
      storedMapSource: null,
      ftpData,
      mapData,
    });

    await wrapper.get(".more").trigger("click");
    await wrapper.get('[aria-label^="using the following method"]').trigger("click");
    await wrapper
      .findAll('[role="menuitem"]')
      .find((item) => item.text().includes("MAP × 0.79"))!
      .trigger("click");

    // 400 W MAP estimate × 0.79.
    expect(wrapper.findAll(".threshold")[0].get(".threshold-value").text()).toContain("316");
  });

  it("keeps a manual threshold override to three digits", async () => {
    const wrapper = mountCard({ storedFtpSource: null, ftpData, mapData });

    await wrapper.get(".more").trigger("click");
    await wrapper.get('[aria-label^="using the following method"]').trigger("click");
    await wrapper
      .findAll('[role="menuitem"]')
      .find((item) => item.text().includes("Manual override"))!
      .trigger("click");

    const manual = wrapper.get('[aria-label="Manual FTP (W)"]');
    expect(manual.attributes("maxlength")).toBe("3");
  });
});
