import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { Line } from "vue-chartjs";
import type { AthleteFtp } from "../lib/api";
import FtpChart from "./FtpChart.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-stub" />',
  },
}));

const sampleFtp: AthleteFtp = {
  athlete_id: "a1",
  start: "2026-01-01",
  end: "2026-04-01",
  period: "3m",
  ride_count: 24,
  fit_points: [
    { duration_s: 180, max_power: 385 },
    { duration_s: 300, max_power: 344 },
    { duration_s: 600, max_power: 313 },
    { duration_s: 1200, max_power: 298 },
  ],
  ftp_20min: 283.1,
  ftp_60min: 271,
  cp2: { cp: 283, w_prime_j: 18400, r_squared: 0.996 },
  ftp_cp2: 271.7,
  cp3: { cp: 279, w_prime_j: 21200, k_s: -18, r_squared: 0.998 },
  ftp_cp3: 267.8,
  fit_min_s: 180,
  fit_max_s: 1200,
  cp_to_ftp_ratio: 0.96,
};

describe("FtpChart", () => {
  it("defaults to Compare with the 4-row table and overlaid datasets", () => {
    const wrapper = mount(FtpChart, { props: { data: sampleFtp } });

    expect(wrapper.get("#ftp-model-compare").attributes("aria-selected")).toBe("true");
    expect(wrapper.find(".methods").exists()).toBe(true);
    expect(wrapper.find(".brief-strip").exists()).toBe(false);
    const datasets = (wrapper.getComponent(Line).props("data") as { datasets: { label: string }[] })
      .datasets;
    expect(datasets.some((ds) => ds.label.includes("2-param CP fit"))).toBe(true);
    expect(datasets.some((ds) => ds.label.includes("3-param Morton"))).toBe(true);
    expect(datasets.some((ds) => ds.label.includes("20-min × 0.95"))).toBe(true);
    expect(datasets.some((ds) => ds.label.includes("60-min direct"))).toBe(true);
  });

  it("shows model formula, definition, parameters, and focused datasets on each individual tab", async () => {
    const wrapper = mount(FtpChart, { props: { data: sampleFtp } });

    await wrapper.get("#ftp-model-ftp_cp2").trigger("click");
    expect(wrapper.find(".methods").exists()).toBe(false);
    expect(wrapper.get(".brief-strip").text()).toContain("P(t) = CP + W′ / t");
    expect(wrapper.get(".brief-strip").text()).toContain("18.4 kJ");
    expect(wrapper.get(".brief-strip").text()).toContain("283 W");
    let labels = (
      wrapper.getComponent(Line).props("data") as { datasets: { label: string }[] }
    ).datasets.map((ds) => ds.label);
    expect(labels.some((l) => l.includes("2-param CP fit"))).toBe(true);
    expect(labels.some((l) => l.includes("3-param Morton"))).toBe(false);

    await wrapper.get("#ftp-model-ftp_cp3").trigger("click");
    expect(wrapper.get(".brief-strip").text()).toContain("P(t) = CP + W′ / (t − k)");
    expect(wrapper.get(".brief-strip").text()).toContain("−18 s".replace("−", "-"));
    expect(wrapper.get(".brief-strip").text()).toContain("Pmax");

    await wrapper.get("#ftp-model-ftp_20min").trigger("click");
    expect(wrapper.get(".brief-strip").text()).toContain("FTP = 0.95 × MMP(20 min)");
    expect(wrapper.get(".brief-strip").text()).toContain("298 W");
    labels = (
      wrapper.getComponent(Line).props("data") as { datasets: { label: string }[] }
    ).datasets.map((ds) => ds.label);
    expect(labels.some((l) => l.includes("MMP 20 min"))).toBe(true);

    await wrapper.get("#ftp-model-ftp_60min").trigger("click");
    expect(wrapper.get(".brief-strip").text()).toContain("FTP = MMP(60 min)");
    expect(wrapper.get(".brief-strip").text()).toContain("271 W");
  });

  it("disables tabs for unavailable methods and formats W/kg", async () => {
    const wrapper = mount(FtpChart, {
      props: {
        data: {
          ...sampleFtp,
          ftp_60min: null,
          cp3: null,
          ftp_cp3: null,
          cp2: { cp: 4.1, w_prime_j: 260, r_squared: 0.99 },
          ftp_cp2: 3.94,
        },
        perKg: true,
      },
    });

    expect(wrapper.get("#ftp-model-ftp_60min").attributes("disabled")).toBeDefined();
    expect(wrapper.get("#ftp-model-ftp_cp3").attributes("disabled")).toBeDefined();

    await wrapper.get("#ftp-model-ftp_cp2").trigger("click");
    expect(wrapper.get(".brief-strip").text()).toContain("4.10 W/kg");
    expect(wrapper.get(".brief-strip").text()).toContain("260 J/kg");
  });
});
