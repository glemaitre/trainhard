import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { WorkoutTemplateCreate } from "../lib/api";
import WorkoutBlockLayoutEditor from "./WorkoutBlockLayoutEditor.vue";

function draft(): WorkoutTemplateCreate {
  return {
    id: "test",
    name: "Test",
    group: "power_interval",
    environment: "unspecified",
    description: "",
    default_duration_s: 600,
    default_distance_m: null,
    block_layout: {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 300 },
          label: "Work",
          power: { basis: "ftp", value: 1.05 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
    },
  };
}

describe("WorkoutBlockLayoutEditor", () => {
  it("edits total and step durations as hours, minutes, and seconds", async () => {
    const wrapper = mount(WorkoutBlockLayoutEditor, {
      props: {
        modelValue: draft(),
        "onUpdate:modelValue": async (value: WorkoutTemplateCreate) => {
          await wrapper.setProps({ modelValue: value });
        },
      },
    });

    await wrapper.get('[aria-label="Default duration minutes"]').setValue("45");
    await wrapper.get('[aria-label="Step duration seconds"]').setValue("30");

    expect(wrapper.props("modelValue").default_duration_s).toBe(2700);
    const node = wrapper.props("modelValue").block_layout.nodes[0];
    expect(node.type === "step" && node.end).toEqual({ kind: "time", duration_s: 330 });
  });

  it("uses native power targets and removes the value for free riding", async () => {
    const wrapper = mount(WorkoutBlockLayoutEditor, {
      props: {
        modelValue: draft(),
        "onUpdate:modelValue": async (value: WorkoutTemplateCreate) => {
          await wrapper.setProps({ modelValue: value });
        },
      },
    });

    await wrapper.get('[aria-label="Power basis"]').setValue("map");
    let node = wrapper.props("modelValue").block_layout.nodes[0];
    expect(node.type === "step" && node.power).toEqual({
      basis: "map",
      value: 1.05,
      min: null,
      max: null,
    });

    await wrapper.get('[aria-label="Power basis"]').setValue("free");
    node = wrapper.props("modelValue").block_layout.nodes[0];
    expect(node.type === "step" && node.power).toEqual({
      basis: "free",
      value: null,
      min: null,
      max: null,
    });
    expect(wrapper.find('[aria-label="Power value"]').exists()).toBe(false);
  });

  it("adds and edits optional native cadence targets", async () => {
    const wrapper = mount(WorkoutBlockLayoutEditor, {
      props: {
        modelValue: draft(),
        "onUpdate:modelValue": async (value: WorkoutTemplateCreate) => {
          await wrapper.setProps({ modelValue: value });
        },
      },
    });

    await wrapper.get('[aria-label="Cadence target"]').setValue(true);
    await wrapper.get('[aria-label="Cadence target rpm"]').setValue("105");
    await wrapper.get('[aria-label="Cadence minimum rpm"]').setValue("95");
    await wrapper.get('[aria-label="Cadence maximum rpm"]').setValue("110");

    const node = wrapper.props("modelValue").block_layout.nodes[0];
    expect(node.type === "step" && node.cadence).toEqual({
      target: 105,
      min: 95,
      max: 110,
    });
  });

  it("builds category presets with the expected workout structure", async () => {
    const wrapper = mount(WorkoutBlockLayoutEditor, {
      props: {
        modelValue: draft(),
        "onUpdate:modelValue": async (value: WorkoutTemplateCreate) => {
          await wrapper.setProps({ modelValue: value });
        },
      },
    });

    await wrapper.get(".preset-row button:nth-of-type(2)").trigger("click");
    let value = wrapper.props("modelValue");
    expect(value.group).toBe("sprint");
    expect(value.block_layout.nodes.some((node) => node.type === "repeat")).toBe(true);

    await wrapper.get(".preset-row button:nth-of-type(4)").trigger("click");
    value = wrapper.props("modelValue");
    expect(value.group).toBe("cadence_force");
    const repeat = value.block_layout.nodes.find((node) => node.type === "repeat");
    expect(repeat?.type === "repeat" && repeat.nodes[0]).toMatchObject({
      type: "step",
      cadence: { target: 55 },
    });
  });

  it("hides catalog-only fields in planned mode", () => {
    const wrapper = mount(WorkoutBlockLayoutEditor, {
      props: { modelValue: draft(), mode: "planned" },
    });

    expect(wrapper.find(".preset-row").exists()).toBe(false);
    expect(wrapper.text()).toContain("Total duration");
    expect(wrapper.text()).toContain("Distance (km)");
    expect(wrapper.text()).not.toContain("Quick preset");
    expect(wrapper.text()).not.toContain("Default duration");
    expect(wrapper.text()).not.toContain("Group");
    expect(wrapper.text()).not.toContain("Environment");
    expect(wrapper.text()).toContain("Description");
  });
});
