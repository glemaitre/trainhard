import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";
import type { WorkoutSessionFilter } from "../lib/workoutSessionFilters";
import DurationInput from "./DurationInput.vue";
import WorkoutSessionFilterBar from "./WorkoutSessionFilterBar.vue";

function factory(modelValue: WorkoutSessionFilter[] = []) {
  const wrapper = mount(WorkoutSessionFilterBar, {
    props: {
      modelValue,
      "onUpdate:modelValue": async (value: WorkoutSessionFilter[]) => {
        await wrapper.setProps({ modelValue: value });
      },
    },
  });
  return wrapper;
}

async function addFilter(
  wrapper: ReturnType<typeof factory>,
  label: "Group" | "Duration" | "TSS" | "IF"
) {
  await wrapper.get(".add-filter-trigger").trigger("click");
  const option = wrapper
    .findAll(".add-filter .menu-option")
    .find((candidate) => candidate.text().includes(label));
  await option!.trigger("click");
  await nextTick();
}

describe("WorkoutSessionFilterBar", () => {
  it("adds each filter once and switches to an icon-only add action", async () => {
    const wrapper = factory();

    expect(wrapper.get(".add-filter-trigger").text()).toBe("Filters");
    await addFilter(wrapper, "Group");

    expect(wrapper.get('[data-filter-id="group"]')).toBeDefined();
    expect(wrapper.get(".add-filter-trigger").text()).toBe("");
    expect(wrapper.get(".add-filter-trigger").attributes("aria-label")).toBe("Add filter");

    await wrapper.get(".add-filter-trigger").trigger("click");
    const groupOption = wrapper
      .findAll(".add-filter .menu-option")
      .find((candidate) => candidate.text().includes("Group"));
    expect(groupOption!.attributes("disabled")).toBeDefined();
  });

  it("supports multiple group selections and removal", async () => {
    const wrapper = factory([{ id: "group", selected: [] }]);

    await wrapper.get(".group-trigger").trigger("click");
    const endurance = wrapper
      .findAll('[role="menuitemcheckbox"]')
      .find((candidate) => candidate.text() === "Endurance");
    const sprint = wrapper
      .findAll('[role="menuitemcheckbox"]')
      .find((candidate) => candidate.text() === "Sprint");
    await endurance!.trigger("click");
    await sprint!.trigger("click");
    await nextTick();

    expect(wrapper.props("modelValue")).toEqual([
      { id: "group", selected: ["endurance", "sprint"] },
    ]);
    expect(wrapper.get(".group-trigger").text()).toContain("2 selected");

    await wrapper.get('[aria-label="Remove Group filter"]').trigger("click");
    expect(wrapper.props("modelValue")).toEqual([]);
  });

  it("updates duration, TSS, and IF ranges", async () => {
    const wrapper = factory([
      { id: "duration", min: null, max: null },
      { id: "tss", min: null, max: null },
      { id: "if", min: null, max: null },
    ]);

    const durationInputs = wrapper.findAllComponents(DurationInput);
    durationInputs[0].vm.$emit("update:modelValue", 3600);
    await nextTick();
    durationInputs[1].vm.$emit("update:modelValue", 7200);
    await nextTick();
    await wrapper.get('input[aria-label="Minimum TSS"]').setValue("40");
    await wrapper.get('input[aria-label="Maximum IF"]').setValue("0.85");
    await nextTick();

    expect(wrapper.props("modelValue")).toEqual([
      { id: "duration", min: 3600, max: 7200 },
      { id: "tss", min: 40, max: null },
      { id: "if", min: null, max: 0.85 },
    ]);
  });
});
