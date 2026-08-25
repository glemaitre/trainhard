import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { PlannedWorkoutPatch } from "../lib/api";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";

function draft(): PlannedWorkoutPatch {
  return {
    name: "Endurance",
    total_duration_s: 3600,
    distance_m: 30000,
    prescription: {
      nodes: [
        {
          type: "step",
          label: "Old manual label",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.65 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    },
  };
}

function factory(value = draft()) {
  const wrapper = mount(PlannedWorkoutEditor, {
    props: {
      modelValue: value,
      group: "endurance",
      ftpWatts: 300,
      mapWatts: 400,
      "onUpdate:modelValue": async (next: PlannedWorkoutPatch) => {
        await wrapper.setProps({ modelValue: next });
      },
    },
  });
  return wrapper;
}

describe("PlannedWorkoutEditor", () => {
  it("shows an editable summary and derives the block name from its FTP zone", () => {
    const wrapper = factory();

    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("42");
    expect(wrapper.get(".block-heading").text()).toContain("Z2 · Endurance");
    expect(wrapper.text()).not.toContain("Old manual label");
    expect(wrapper.find('[aria-label="Step label"]').exists()).toBe(false);
  });

  it("edits a MAP power range inline and persists its generated zone label", async () => {
    const wrapper = factory();
    const selects = wrapper.findAll(".block-fields select");

    await selects[1].setValue("map");
    await wrapper.get('[aria-label="Maximum power"]').setValue("85");
    await wrapper.get('[aria-label="Minimum power"]').setValue("75");

    const step = wrapper.props("modelValue").prescription!.nodes[0];
    expect(step.type === "step" && step.power).toEqual({
      basis: "map",
      value: null,
      min: 0.75,
      max: 0.85,
    });
    expect(step.type === "step" && step.label).toBe("I4 · Threshold (SV2)");
    expect(wrapper.get(".block-heading").text()).toContain("I4 · Threshold (SV2)");
  });

  it("adds one optional cadence range as a secondary target", async () => {
    const wrapper = factory();
    const selects = wrapper.findAll(".block-fields select");

    await selects[2].setValue("cadence");
    await wrapper.get('[aria-label="Minimum secondary target"]').setValue("85");
    await wrapper.get('[aria-label="Maximum secondary target"]').setValue("95");

    const step = wrapper.props("modelValue").prescription!.nodes[0];
    expect(step.type === "step" && step.cadence).toEqual({
      target: null,
      min: 85,
      max: 95,
    });
    expect(step.type === "step" && step.hr).toBeNull();
  });
});
