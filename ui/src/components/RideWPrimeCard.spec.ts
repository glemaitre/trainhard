import { mount } from "@vue/test-utils";
import type { TooltipItem } from "chart.js";
import { Line } from "vue-chartjs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import RideWPrimeCard from "./RideWPrimeCard.vue";
import type { RideWPrimeBalance } from "../lib/api";
import { rideWPrimeFixture } from "../views/components/physiologyFixtures";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options"],
      template: "<div />",
    }),
  };
});

const themeTokens = [
  "--data-grid",
  "--content-secondary",
  "--data-purple",
  "--data-purple-muted",
  "--data-sky",
  "--data-negative",
];

function mountCard(overrides: Partial<InstanceType<typeof RideWPrimeCard>["$props"]> = {}) {
  return mount(RideWPrimeCard, {
    props: { data: rideWPrimeFixture, ...overrides },
    global: { stubs: { ResizablePlot: { template: "<div><slot /></div>" } } },
  });
}

describe("RideWPrimeCard", () => {
  beforeEach(() => {
    themeTokens.forEach((token, index) => {
      document.documentElement.style.setProperty(token, `#00000${index}`);
    });
  });

  afterEach(() => {
    themeTokens.forEach((token) => document.documentElement.style.removeProperty(token));
  });

  it("renders loading, error, and unavailable states", () => {
    const loading = mountCard({ data: null, loading: true });
    expect(loading.text()).toContain("Loading W′ balance…");

    const error = mountCard({ data: null, error: "Request failed" });
    expect(error.get('[role="alert"]').text()).toBe("Request failed");

    const unavailable = mountCard({
      data: { ...rideWPrimeFixture, available: false, warnings: ["No capacity model"] },
    });
    expect(unavailable.text()).toContain("No capacity model");
    expect(unavailable.text()).not.toContain("Need a power track and capacity model");

    const missing = mountCard({ data: null });
    expect(missing.text()).toContain(
      "Need a power track and capacity model to compute W′ balance."
    );
  });

  it("renders calibration, summary metrics, domain shares, and warnings", () => {
    const wrapper = mountCard();
    expect(wrapper.get(".calibration").text()).toBe("Level 2 · Threshold-anchored");
    expect(wrapper.text()).toContain("Lowest W′ balance");
    expect(wrapper.text()).toContain("10 kJ (50%)");
    expect(wrapper.text()).toContain("Matches burned");
    expect(wrapper.text()).toContain("300 W → 292 W (-2.7%)");
    expect(wrapper.text()).toContain("85.5 g");
    expect(wrapper.text()).toContain("Gap filled with 0 W");

    const segments = wrapper.findAll(".domain-legend li");
    expect(segments).toHaveLength(3);
    expect(segments[0]!.text()).toContain("120 kJ · 20%");
    expect(segments[1]!.text()).toContain("360 kJ · 60%");
    expect(segments[2]!.text()).toContain("120 kJ · 20%");
    expect(wrapper.get(".domain-bar").attributes("aria-label")).toContain("600 kJ");
  });

  it("scales W′ and CP values and configures dual axes", () => {
    const wrapper = mountCard({ perKg: true, weightKg: 50 });
    expect(wrapper.text()).toContain("200 J/kg (50%)");
    expect(wrapper.text()).toContain("6 W/kg → 5.84 W/kg (-2.7%)");

    const chart = wrapper.getComponent(Line);
    const datasets = chart.props("data").datasets as Array<{
      yAxisID: string;
      data: Array<{ x: number; y: number }>;
    }>;
    expect(datasets).toHaveLength(2);
    expect(datasets[0]!.yAxisID).toBe("wprime");
    expect(datasets[0]!.data[0]!.y).toBeCloseTo(400);
    expect(datasets[1]!.yAxisID).toBe("cp");
    expect(datasets[1]!.data[0]!.y).toBeCloseTo(6);

    const options = chart.props("options") as {
      scales: {
        x: { ticks: { callback: (value: number) => string } };
        wprime: { position: string; title: { text: string } };
        cp: { position: string; title: { text: string } };
      };
    };
    expect(options.scales.wprime.position).toBe("left");
    expect(options.scales.wprime.title.text).toBe("W′ balance (J/kg)");
    expect(options.scales.cp.position).toBe("right");
    expect(options.scales.cp.title.text).toBe("Effective CP (W/kg)");
    expect(options.scales.x.ticks.callback(90)).toBe("1m");
    expect(options.scales.x.ticks.callback(3600)).toBe("1:00");
  });

  it("formats tooltip values without scaling them twice", () => {
    const wrapper = mountCard({ perKg: true, weightKg: 50 });
    const options = wrapper.getComponent(Line).props("options") as {
      plugins: {
        tooltip: {
          callbacks: {
            title: (items: TooltipItem<"line">[]) => string;
            label: (context: TooltipItem<"line">) => string;
          };
        };
      };
    };
    const callbacks = options.plugins.tooltip.callbacks;
    const item = (label: string, yAxisID: string, y: number) =>
      ({ dataset: { label, yAxisID }, parsed: { x: 90, y } }) as TooltipItem<"line">;
    const wPrime = item("W′ balance", "wprime", 400);
    const cp = item("Effective CP(E)", "cp", 6);

    expect(callbacks.title([wPrime])).toBe("1m");
    expect(callbacks.title([cp])).toBe("1m");
    expect(callbacks.title([])).toBe("0m");
    expect(callbacks.label(wPrime)).toBe("W′ balance: 400 J/kg");
    expect(callbacks.label(cp)).toBe("Effective CP(E): 6.00 W/kg");
  });

  it("shows empty domain and point placeholders when available data is sparse", () => {
    const data: RideWPrimeBalance = {
      ...rideWPrimeFixture,
      domain_work: null,
      points: [],
      warnings: [],
    };
    const wrapper = mountCard({ data });
    expect(wrapper.text()).toContain("No domain work is available.");
    expect(wrapper.text()).toContain("No W′ balance points are available.");
  });
});
