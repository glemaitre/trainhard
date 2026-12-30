import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Line } from "vue-chartjs";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import FloatingTooltip from "./FloatingTooltip.vue";
import type { AthletePowerCurve } from "../lib/api";
import { formatIsoDay } from "../lib/timeWindow";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

const athlete: AthletePowerCurve = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  ride_count: 4,
  excluded_outliers: 0,
  exclude_outliers: true,
  points: [
    {
      duration_s: 60,
      max_power: 400,
      p50: null,
      p90: null,
      p95: null,
      p99: null,
      best_day: "2026-03-12",
      samples_count: 1,
      ride_count: 1,
    },
    {
      duration_s: 1200,
      max_power: 280,
      p50: null,
      p90: null,
      p95: null,
      p99: null,
      best_day: "2026-01-08",
      samples_count: 1,
      ride_count: 1,
    },
  ],
};

function drawZoneBands(wrapper: ReturnType<typeof mount>) {
  const plugins = wrapper.getComponent(Line).props("plugins") as unknown as {
    id: string;
    beforeDraw: (chart: unknown) => void;
  }[];
  const plugin = plugins.find((candidate) => candidate.id === "zoneWattBands")!;
  const fillRect = vi.fn();
  const stroke = vi.fn();
  const ctx = {
    save: vi.fn(),
    restore: vi.fn(),
    fillRect,
    stroke,
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    setLineDash: vi.fn(),
    globalAlpha: 0,
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
  };
  plugin.beforeDraw({
    scales: { y: { min: 0, max: 1000, getPixelForValue: (value: number) => 1000 - value } },
    chartArea: { left: 0, right: 100, top: 0, bottom: 1000 },
    ctx,
  });
  return {
    fills: fillRect.mock.calls.length,
    anchors: stroke.mock.calls.length,
    rects: fillRect.mock.calls,
    anchorY: ctx.moveTo.mock.calls.map((call) => call[1]),
  };
}

describe("PowerCurveCompare zone bands", () => {
  it("uses ESIE zone bands for both esie and legacy grappe models", () => {
    for (const zoneDisplay of ["esie", "grappe"] as const) {
      const wrapper = mount(PowerCurveCompare, {
        props: {
          ride: null,
          athlete,
          heading: false,
          ftp: 250,
          map: 320,
          zoneDisplay,
        },
      });
      expect(wrapper.get(".pc-chart").attributes("data-zone-system")).toBe("esie");
    }
  });

  it.each([
    { reference: "coggan" as const, fills: 7, anchors: 1 },
    { reference: "esie" as const, fills: 7, anchors: 1 },
    { reference: "lactate" as const, fills: 6, anchors: 3 },
    { reference: "ventilatory" as const, fills: 6, anchors: 3 },
  ])(
    "draws $reference bands and anchor lines from shared zone math",
    ({ reference, fills, anchors }) => {
      const wrapper = mount(PowerCurveCompare, {
        props: {
          ride: null,
          athlete,
          heading: false,
          anchors: { ftp: 250, map: 400, lt1: 200, lt2: 300, vt1: 180, vt2: 280 },
          defaultZoneReference: reference,
          zoneDisplay: reference,
        },
      });
      expect(wrapper.get(".pc-chart").attributes("data-zone-system")).toBe(reference);
      expect(drawZoneBands(wrapper)).toMatchObject({ fills, anchors });
    }
  );

  it("draws five open-ended physiological bands without MAP", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        anchors: { lt1: 200, lt2: 300 },
        defaultZoneReference: "lactate",
        zoneDisplay: "lactate",
      },
    });
    expect(drawZoneBands(wrapper)).toMatchObject({ fills: 5, anchors: 2 });
  });

  it("scales zone bands and anchor lines by ride weight in W/kg mode", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        unit: "W/kg",
        weightKg: 50,
        anchors: { ftp: 250 },
        defaultZoneReference: "coggan",
        zoneDisplay: "coggan",
      },
    });
    const { rects, anchorY } = drawZoneBands(wrapper);
    expect(rects[0][1]).toBeCloseTo(997.25);
    expect(rects[0][3]).toBeCloseTo(2.75);
    expect(anchorY).toEqual([995]);
  });

  it("scales every physiological anchor in W/kg mode", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        unit: "W/kg",
        weightKg: 50,
        anchors: { lt1: 200, lt2: 300, map: 400 },
        defaultZoneReference: "lactate",
        zoneDisplay: "lactate",
      },
    });
    expect(drawZoneBands(wrapper).anchorY).toEqual([996, 994, 992]);
  });

  it.each([null, 0, -20])("omits bands and anchors in W/kg mode with weight %s", (weightKg) => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        unit: "W/kg",
        weightKg,
        anchors: { ftp: 250 },
        defaultZoneReference: "coggan",
        zoneDisplay: "coggan",
      },
    });
    expect(drawZoneBands(wrapper)).toMatchObject({ fills: 0, anchors: 0, rects: [], anchorY: [] });
  });

  it("hosts parent-provided selectors in the corner bar and hides the Best series label", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: { ride: null, athlete, heading: false, zoneDisplay: "grappe" },
      slots: { selectors: '<span class="window-select">Mean Max Power</span>' },
    });

    expect(wrapper.get(".chart-selector-bar .window-select").text()).toBe("Mean Max Power");
    expect(wrapper.text()).not.toContain("Best");
    expect(wrapper.find(".pc-chart-overlay").exists()).toBe(false);
  });

  it("supports no zones and keeps the corner bar optional", () => {
    const withZones = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        ftp: 250,
        map: 320,
        zoneDisplay: "none",
      },
    });
    expect(withZones.get(".pc-chart").attributes("data-zone-system")).toBe("none");

    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
      },
    });
    expect(wrapper.find(".chart-selector-bar").exists()).toBe(false);
    expect(wrapper.text()).toContain("Best");
  });

  it("shows aggregation details in the shared floating tooltip", async () => {
    const wrapper = mount(PowerCurveCompare, {
      props: { ride: null, athlete, heading: false },
    });

    expect(wrapper.findComponent(FloatingTooltip).props("placement")).toBe("bottom-end");
    await wrapper.get(".pc-info-wrap").trigger("mouseenter");

    const tooltip = document.body.querySelector<HTMLElement>('[role="tooltip"]');
    expect(tooltip?.textContent).toContain("Based on 4 rides");
    expect(tooltip?.textContent).toContain("Outlier filtering on");
    expect(wrapper.get(".pc-info-btn").attributes("aria-describedby")).toBe(tooltip?.id);
  });

  it("plots extra time windows instead of the single Best series", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete: null,
        heading: false,
        windows: [
          {
            id: "a",
            label: "Last 3 months",
            colorToken: "--data-brand",
            points: athlete.points,
          },
          {
            id: "b",
            label: "Last 12 months",
            colorToken: "--data-sky",
            points: athlete.points,
          },
        ],
      },
      slots: { selectors: '<span class="window-select">Mean Max Power</span>' },
    });

    expect(wrapper.get(".chart-selector-bar .window-select").text()).toBe("Mean Max Power");
    expect(wrapper.text()).not.toContain("Best");
    expect(wrapper.find(".pc-chart-overlay").exists()).toBe(false);
  });

  it("keeps the workout curve before selectable comparison windows", () => {
    const ride = {
      workout_id: 7,
      athlete_id: "a",
      points: [{ duration_s: 60, max_power: 420, samples_count: 60 }],
    };
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride,
        athlete: null,
        heading: false,
        windows: [
          {
            id: "comparison",
            label: "Last 3 months",
            colorToken: "--data-sky",
            points: athlete.points,
          },
        ],
      },
      slots: { selectors: '<span class="window-select">Mean Max Power</span>' },
    });
    const data = wrapper.findComponent(Line).props("data") as {
      datasets: { label: string }[];
    };

    expect(data.datasets.map((dataset) => dataset.label)).toEqual(["This ride", "Last 3 months"]);
  });
});

describe("PowerCurveCompare tooltip", () => {
  function tooltipLabel(item: unknown): string {
    const wrapper = mount(PowerCurveCompare, {
      props: { ride: null, athlete, heading: false },
    });
    const options = wrapper.findComponent(Line).props("options") as {
      plugins: { tooltip: { callbacks: { label: (item: unknown) => string } } };
    };
    return options.plugins.tooltip.callbacks.label(item);
  }

  it("names the day of the peak effort rather than the window", () => {
    const text = tooltipLabel({
      parsed: { y: 400.4 },
      raw: { x: 60, y: 400.4, day: "2026-03-12" },
      dataset: { label: "Last 3 months" },
    });

    expect(text).toBe(`400 W · ${formatIsoDay("2026-03-12")}`);
    expect(text).not.toContain("Last 3 months");
  });

  it("falls back to the series label when no day is known", () => {
    const text = tooltipLabel({
      parsed: { y: 400 },
      raw: { x: 60, y: 400 },
      dataset: { label: "This ride" },
    });

    expect(text).toBe("This ride: 400 W");
  });

  it("keeps the y-axis minimum driven by the power curve even when zone bands are shown", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        anchors: { ftp: 280, map: 350 },
        zoneDisplay: "coggan",
      },
    });
    const options = wrapper.findComponent(Line).props("options") as {
      scales: { y: { min?: number } };
    };
    expect(options.scales.y.min).toBeUndefined();
  });

  it("labels axes and tooltips in W/kg without rescaling the series", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: { ride: null, athlete, heading: false, unit: "W/kg" },
    });
    const line = wrapper.findComponent(Line);
    const options = line.props("options") as {
      scales: { y: { title: { text: string } } };
      plugins: { tooltip: { callbacks: { label: (item: unknown) => string } } };
    };
    const data = line.props("data") as { datasets: { data: { y: number }[] }[] };

    expect(options.scales.y.title.text).toBe("Power (W/kg)");
    expect(data.datasets[0].data[0].y).toBe(400);
    expect(
      options.plugins.tooltip.callbacks.label({
        parsed: { y: 3.456 },
        raw: { x: 60, y: 3.456, day: "2026-03-12" },
        dataset: { label: "Last 3 months" },
      })
    ).toBe(`3.46 W/kg · ${formatIsoDay("2026-03-12")}`);
  });

  it("labels values in bpm when the heart-rate unit is selected", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: { ride: null, athlete, heading: false, unit: "bpm" },
    });
    const options = wrapper.findComponent(Line).props("options") as {
      scales: { y: { title: { text: string } } };
      plugins: { tooltip: { callbacks: { label: (item: unknown) => string } } };
    };
    expect(options.scales.y.title.text).toContain("bpm");
    const text = options.plugins.tooltip.callbacks.label({
      parsed: { y: 185 },
      raw: { x: 60, y: 185, day: "2026-03-12" },
      dataset: { label: "Last 3 months" },
    });
    expect(text).toContain("bpm");
    expect(text).not.toContain(" W");
  });
});
