import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { WorkoutOverviewStats } from "../lib/workoutOverviewStats";
import RideOverviewStats from "./RideOverviewStats.vue";

const stats: WorkoutOverviewStats = {
  distance_m: null,
  elapsed_s: null,
  elevation_m: null,
  tss: null,
  intensity: null,
  avg_power: 200,
  max_power: 300,
  np: 210,
  avg_hr: null,
  max_hr: null,
  avg_cadence: null,
  calories: null,
  energy_kj: null,
};

describe("RideOverviewStats", () => {
  it("formats average, maximum, and normalized power with the ride-day weight", async () => {
    const wrapper = mount(RideOverviewStats, {
      props: { stats, perKg: true, weightKg: 50 },
    });

    expect(wrapper.text()).toContain("4.00 W/kg");
    expect(wrapper.text()).toContain("4.20 W/kg");
    expect(wrapper.text()).toContain("6.00 W/kg");

    await wrapper.setProps({ perKg: false });
    expect(wrapper.text()).toContain("200 W");
    expect(wrapper.text()).toContain("210 W");
    expect(wrapper.text()).toContain("300 W");
  });
});
