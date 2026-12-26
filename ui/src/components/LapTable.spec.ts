import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Lap } from "../lib/api";
import LapTable from "./LapTable.vue";

function makeLaps(count: number): Lap[] {
  return Array.from({ length: count }, (_, index) => ({
    lap_index: index,
    total_elapsed_time_s: 60,
    total_distance_m: 400,
    avg_heart_rate: 140,
    max_heart_rate: 160,
    avg_power: 200,
    max_power: 300,
    normalized_power: 210,
    avg_cadence: 85,
    avg_speed_mps: 8,
    total_ascent_m: 4,
  }));
}

describe("LapTable", () => {
  it("shows every lap when there are at most ten", () => {
    const wrapper = mount(LapTable, { props: { laps: makeLaps(10), heading: "Device" } });

    expect(wrapper.findAll("tbody tr")).toHaveLength(10);
    expect(wrapper.find(".pagination").exists()).toBe(false);
  });

  it("formats lap power with the ride-day weight", () => {
    const wrapper = mount(LapTable, {
      props: { laps: makeLaps(1), perKg: true, weightKg: 50 },
    });

    expect(wrapper.text()).toContain("4.00 W/kg");
    expect(wrapper.text()).toContain("4.20 W/kg");
    expect(wrapper.text()).toContain("6.00 W/kg");
  });

  it("pages after ten laps", async () => {
    const wrapper = mount(LapTable, {
      props: { laps: makeLaps(11), heading: "Detected intervals" },
    });

    expect(wrapper.findAll("tbody tr")).toHaveLength(10);
    expect(wrapper.get("tbody tr:first-child td:first-child").text()).toBe("1");
    expect(wrapper.get(".pagination").text()).toContain("1–10 of 11 laps");
    expect(wrapper.get(".pagination").attributes("aria-label")).toBe("Detected intervals pages");

    await wrapper.get('[aria-label="Next page"]').trigger("click");

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.get("tbody tr td:first-child").text()).toBe("11");
    expect(wrapper.get(".pagination").text()).toContain("11–11 of 11 laps");
    expect(wrapper.get(".pagination").text()).toContain("Page 2 of 2");
  });
});
