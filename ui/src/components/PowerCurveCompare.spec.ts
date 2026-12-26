import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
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

describe("PowerCurveCompare zone bands", () => {
  it("uses Grappe zone bands from the zone-display model", () => {
    const wrapper = mount(PowerCurveCompare, {
      props: {
        ride: null,
        athlete,
        heading: false,
        ftp: 250,
        map: 320,
        zoneDisplay: "grappe",
      },
    });

    expect(wrapper.get(".pc-chart").attributes("data-zone-system")).toBe("grappe");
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
