import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { Bar } from "vue-chartjs";
import HrZoneDistribution from "./HrZoneDistribution.vue";

function seconds(entries: Record<number, number>): number[] {
  const bins = new Array(250).fill(0);
  for (const [bpm, value] of Object.entries(entries)) bins[Number(bpm)] = value;
  return bins;
}

function mountChart(props: Partial<InstanceType<typeof HrZoneDistribution>["$props"]> = {}) {
  return mount(HrZoneDistribution, {
    props: {
      secondsPerBpm: seconds({ 120: 600, 180: 300 }),
      hrMax: 190,
      loading: false,
      error: null,
      ...props,
    },
  });
}

describe("HrZoneDistribution", () => {
  it("folds seconds into the five significant ESIE zones", () => {
    const wrapper = mountChart();
    const data = wrapper.findComponent(Bar).props("data");

    // 120/190 = 63% -> I1 (<75%); 180/190 = 95% -> I4 (92-96%).
    expect(data.labels).toEqual([
      "I5 · 182–190",
      "I4 · 175–182",
      "I3 · 162–175",
      "I2 · 143–162",
      "I1 · <143",
    ]);
    expect(data.datasets[0].data).toEqual([0, 300 / 900, 0, 0, 600 / 900]);
    expect(Array.isArray(data.datasets[0].backgroundColor)).toBe(false);
    expect(wrapper.get(".total").text()).toBe("15 min recorded");
  });

  it("counts anything above the top zone as I5, since HR cannot track I6/I7", () => {
    const wrapper = mountChart({ secondsPerBpm: seconds({ 195: 120 }), hrMax: 190 });
    const data = wrapper.findComponent(Bar).props("data");

    expect(data.datasets[0].data).toEqual([1, 0, 0, 0, 0]);
  });

  it("asks for an HRmax before splitting the time", () => {
    const wrapper = mountChart({ hrMax: null });

    expect(wrapper.findComponent(Bar).exists()).toBe(false);
    expect(wrapper.get(".state-line").text()).toContain("Set an HRmax");
    expect(wrapper.get(".state-line").text()).toContain("ESIE zones");
    expect(wrapper.get(".state-line").text()).not.toContain("Grappe");
  });

  it("reports loading, errors and empty windows", () => {
    expect(mountChart({ loading: true }).get(".state-line").text()).toContain("Loading");
    expect(mountChart({ error: "boom" }).get(".state-line.error").text()).toBe("boom");
    expect(
      mountChart({ secondsPerBpm: seconds({}) })
        .get(".state-line")
        .text()
    ).toContain("No heart-rate data in this window.");
  });
});
