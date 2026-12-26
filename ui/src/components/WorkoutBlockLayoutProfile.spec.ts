import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { timeStep } from "../lib/blockLayout";
import WorkoutBlockLayoutProfile from "./WorkoutBlockLayoutProfile.vue";

describe("WorkoutBlockLayoutProfile", () => {
  it("formats fallback power labels with the current weight", async () => {
    const wrapper = mount(WorkoutBlockLayoutProfile, {
      props: {
        blockLayout: {
          nodes: [timeStep(600, "watts", 253.4)],
          duration_behavior: "fill",
          default_power: null,
        },
        totalDurationS: 600,
        perKg: true,
        weightKg: 72.4,
      },
    });

    expect(wrapper.get(".block").attributes("title")).toBe("3.50 W/kg");
    await wrapper.setProps({ perKg: false });
    expect(wrapper.get(".block").attributes("title")).toBe("253 W");
  });
});
