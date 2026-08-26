import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { PlannedWorkoutPatch } from "../lib/api";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";

function draft(): PlannedWorkoutPatch {
  return {
    name: "Endurance",
    total_duration_s: 3600,
    distance_m: 30000,
    block_layout: {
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

function repeatDraft(): PlannedWorkoutPatch {
  return {
    ...draft(),
    block_layout: {
      nodes: [
        {
          type: "repeat",
          count: 3,
          nodes: [
            {
              type: "step",
              label: "Work",
              end: { kind: "time", duration_s: 300 },
              power: { basis: "ftp", value: null, min: 1.0, max: 1.1 },
              cadence: null,
            },
            {
              type: "step",
              label: "Recover",
              end: { kind: "time", duration_s: 180 },
              power: { basis: "ftp", value: null, min: 0.5, max: 0.6 },
              cadence: null,
            },
          ],
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    },
  };
}

function repeatWithSiblingDraft(): PlannedWorkoutPatch {
  const value = repeatDraft();
  value.block_layout!.nodes.push(draft().block_layout!.nodes[0]);
  return value;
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

async function showBlocks(wrapper: ReturnType<typeof factory>) {
  await wrapper.get('[aria-label="Workout summary"] .more').trigger("click");
}

async function editBlock(wrapper: ReturnType<typeof factory>, label = "Z2 · Endurance") {
  await wrapper.get(`[aria-label="Actions for ${label}"]`).trigger("click");
  await wrapper.get(`[aria-label="Edit ${label}"]`).trigger("click");
}

describe("PlannedWorkoutEditor", () => {
  it("renders the summary and derives the block name from its FTP zone", async () => {
    const wrapper = factory();

    const summary = wrapper.get('[aria-label="Workout summary"]');
    expect(summary.text()).toContain("Endurance");
    expect(summary.text()).toContain("Group");
    expect(summary.text()).toContain("1h00");
    expect(summary.text()).toContain("30.0 km");
    expect(summary.text()).toContain("42");
    expect(wrapper.find('[aria-label="Total time"]').exists()).toBe(false);
    expect(wrapper.find(".step-card").exists()).toBe(false);

    await showBlocks(wrapper);
    expect(wrapper.get(".step-card .title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.text()).not.toContain("Old manual label");
    expect(wrapper.find('[aria-label="Step label"]').exists()).toBe(false);
  });

  it("edits title, time, and distance after switching the summary to edit mode", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit summary"]').trigger("click");
    expect(wrapper.find(".title-text .title-input").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-clock").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-route").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-bolt").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-layer-group").exists()).toBe(true);
    await wrapper.get('.title-text [aria-label="Title"]').setValue("Tuesday endurance");
    await wrapper.get('[aria-label="Total time minutes"]').setValue("15");
    await wrapper.get('[aria-label="Distance in kilometres"]').setValue("42");
    await wrapper.get('[aria-label="Done editing summary"]').trigger("click");

    expect(wrapper.props("modelValue")).toMatchObject({
      name: "Tuesday endurance",
      total_duration_s: 4500,
      distance_m: 42000,
    });
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("Tuesday endurance");
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("1h15");
    expect(wrapper.find('[aria-label="Total time"]').exists()).toBe(false);
  });

  it("shows Untitled in the title field when the name is empty", async () => {
    const wrapper = factory({ ...draft(), name: "" });

    await wrapper.get('[aria-label="Edit summary"]').trigger("click");
    expect(wrapper.get('[aria-label="Title"]').attributes("placeholder")).toBe("Untitled");
    expect((wrapper.get('[aria-label="Title"]').element as HTMLInputElement).value).toBe("");
  });

  it("caps the summary distance at 9999.9 km", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit summary"]').trigger("click");
    const distance = wrapper.get('[aria-label="Distance in kilometres"]');
    await distance.setValue("12345");
    await distance.trigger("blur");

    expect((distance.element as HTMLInputElement).value).toBe("9999.9");
    expect(wrapper.props("modelValue").distance_m).toBe(9999900);
  });

  it("edits a step duration with hour, minute, and second precision", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await editBlock(wrapper);
    await wrapper.get('[aria-label="Step duration hours"]').setValue("00");
    await wrapper.get('[aria-label="Step duration minutes"]').setValue("12");
    await wrapper.get('[aria-label="Step duration seconds"]').setValue("34");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.end).toEqual({ kind: "time", duration_s: 754 });
  });

  it("emits an updated group from the summary editor", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit summary"]').trigger("click");
    await wrapper.get('[aria-label="Group: Endurance"]').trigger("click");
    await wrapper
      .findAll(".option")
      .find((option) => option.text() === "Sprint")!
      .trigger("click");

    expect(wrapper.emitted("update:group")?.at(-1)).toEqual(["sprint"]);
  });

  it("edits a MAP power range inline and persists its generated zone label", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await editBlock(wrapper);
    const selects = wrapper.findAll(".block-fields select");

    await selects[1].setValue("map");
    await wrapper.get('[aria-label="Maximum power"]').setValue("85");
    await wrapper.get('[aria-label="Minimum power"]').setValue("75");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.power).toEqual({
      basis: "map",
      value: null,
      min: 0.75,
      max: 0.85,
    });
    expect(step.type === "step" && step.label).toBe("I4 · Threshold (SV2)");
    expect(wrapper.get(".step-card .title-text").text()).toContain("I4 · Threshold (SV2)");
  });

  it("adds one optional cadence range as a secondary target", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await editBlock(wrapper);
    const selects = wrapper.findAll(".block-fields select");

    await selects[2].setValue("cadence");
    await wrapper.get('[aria-label="Minimum secondary target"]').setValue("85");
    await wrapper.get('[aria-label="Maximum secondary target"]').setValue("95");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.cadence).toEqual({
      target: null,
      min: 85,
      max: 95,
    });
    expect(step.type === "step" && step.hr).toBeNull();
  });

  it("edits the repeated block from its outer actions menu", async () => {
    const wrapper = factory(repeatDraft());

    await showBlocks(wrapper);
    expect(wrapper.get('[aria-label="Repeated block"] .repeat-count').text()).toBe("3 times");
    expect(wrapper.find('[aria-label="Repeat count"]').exists()).toBe(false);
    expect(wrapper.findAll(".repeat-steps [aria-label^='Actions for']")).toHaveLength(0);

    await wrapper.get('[aria-label="Actions for repeated block"]').trigger("click");
    await wrapper.get('[aria-label="Edit repeated block"]').trigger("click");

    const count = wrapper.get('[aria-label="Repeated block"] .actions [aria-label="Repeat count"]');
    await count.setValue("5");

    const node = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(node.type === "repeat" && node.count).toBe(5);
    expect(wrapper.findAll(".repeat-steps .step-card")).toHaveLength(2);
    expect(wrapper.findAll(".repeat-steps .block-fields")).toHaveLength(2);

    await wrapper.get('[aria-label="Actions for repeated block"]').trigger("click");
    await wrapper.get('[aria-label="Done editing repeated block"]').trigger("click");
    expect(wrapper.findAll(".repeat-steps .recap")).toHaveLength(2);
  });

  it("removes only the whole repeated block", async () => {
    const wrapper = factory(repeatWithSiblingDraft());

    await showBlocks(wrapper);
    expect(wrapper.findAll(".repeat-steps [aria-label^='Actions for']")).toHaveLength(0);
    await wrapper.get('[aria-label="Actions for repeated block"]').trigger("click");
    await wrapper.get('[aria-label="Remove repeated block"]').trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(1);
    expect(nodes[0].type).toBe("step");
  });

  it("disables remove on the last remaining top-level block", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await wrapper.get('[aria-label="Actions for Z2 · Endurance"]').trigger("click");
    expect(
      wrapper.get('[aria-label="Remove Z2 · Endurance"]').attributes("disabled")
    ).toBeDefined();
    await wrapper.get('[aria-label="Remove Z2 · Endurance"]').trigger("click");

    expect(wrapper.props("modelValue").block_layout!.nodes).toHaveLength(1);
  });

  it("adds a block or a repeat from the plus menu", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper
      .findAll(".add-option")
      .find((option) => option.text() === "Single block")!
      .trigger("click");

    expect(wrapper.props("modelValue").block_layout!.nodes).toHaveLength(2);
    expect(wrapper.props("modelValue").block_layout!.nodes[1]).toMatchObject({
      type: "step",
      power: { basis: "ftp", min: 0.56, max: 0.75 },
    });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper
      .findAll(".add-option")
      .find((option) => option.text() === "Repeated block")!
      .trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(3);
    expect(nodes[2]).toMatchObject({ type: "repeat", count: 4 });
    expect(nodes[2].type === "repeat" && nodes[2].nodes).toHaveLength(2);
  });

  it("converts a single block to a repeated block in place", async () => {
    const wrapper = factory();

    await showBlocks(wrapper);
    await wrapper.get('[aria-label="Actions for Z2 · Endurance"]').trigger("click");
    await wrapper.get('[aria-label="Convert Z2 · Endurance to repeated block"]').trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(1);
    expect(nodes[0]).toMatchObject({
      type: "repeat",
      count: 4,
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.65 },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 180 },
          power: { basis: "ftp", min: 0.56, max: 0.75 },
        },
      ],
    });
    expect(wrapper.find('[aria-label="Repeated block"]').exists()).toBe(true);
  });
});
