import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { BlockLayout } from "../lib/api";
import { timeStep } from "../lib/blockLayout";
import WorkoutBlockLayoutReadout from "./WorkoutBlockLayoutReadout.vue";

const layout: BlockLayout = {
  nodes: [
    timeStep(600, "ftp", 0.65),
    {
      type: "repeat",
      count: 3,
      nodes: [timeStep(300, "ftp", 1.05), timeStep(180, "ftp", 0.5)],
    },
  ],
  duration_behavior: "fill",
  default_power: { basis: "map", value: 0.575 },
};

describe("WorkoutBlockLayoutReadout", () => {
  it("lists each block and the repeat count without edit controls", () => {
    const wrapper = mount(WorkoutBlockLayoutReadout, {
      props: { blockLayout: layout, group: "endurance", ftpWatts: 280, mapWatts: 360 },
    });

    expect(wrapper.get(".step-card .title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.get('[aria-label="Repeated block"] .repeat-count').text()).toBe("3 times");
    expect(wrapper.findAll(".repeat-steps .step-card")).toHaveLength(2);
    expect(wrapper.find('[aria-label^="Edit "]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Remove "]').exists()).toBe(false);
  });
});
