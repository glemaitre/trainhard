import { DOMWrapper, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { BlockLayoutStep } from "../lib/api";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";

function step(): BlockLayoutStep {
  return {
    type: "step",
    label: "Old manual label",
    end: { kind: "time", duration_s: 600 },
    power: { basis: "ftp", value: null, min: 0.56, max: 0.75 },
    cadence: null,
  };
}

function factory(value = step()) {
  return mount(BlockLayoutStepCard, { props: { step: value, ftpWatts: 300, mapWatts: 400 } });
}

async function chooseAction(wrapper: ReturnType<typeof factory>, name: "Edit" | "Remove") {
  await wrapper.get(`[aria-label="${name} Z2 · Endurance"]`).trigger("click");
}

describe("BlockLayoutStepCard", () => {
  it("recaps the step under its derived zone title", () => {
    const wrapper = factory();

    expect(wrapper.get(".title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.text()).not.toContain("Old manual label");
    expect(wrapper.get(".recap").text()).toContain("10:00");
    expect(wrapper.get(".recap").text()).toContain("56–75% FTP");
    expect(wrapper.find(".block-fields").exists()).toBe(false);
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("swaps the recap for the fields while editing, and the pen for a tick", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Edit");
    expect(wrapper.find(".recap").exists()).toBe(false);
    expect(wrapper.get(".block-fields").text()).toContain("Power");
    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove Z2 · Endurance"]').element).toBeTruthy();

    await wrapper.get('[aria-label="Done editing Z2 · Endurance"]').trigger("click");
    expect(wrapper.find(".block-fields").exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(true);
    expect(wrapper.get('[aria-label="Edit Z2 · Endurance"]').element).toBeTruthy();
  });

  it("patches the power range with the zone label it generates", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Edit");
    await wrapper.get('[aria-label="Maximum power"]').setValue("100");

    expect(wrapper.emitted("patch")?.at(-1)).toEqual([
      { label: "Z3 · Tempo", power: { basis: "ftp", value: null, min: 0.56, max: 1 } },
    ]);
  });

  it("shows the secondary target once one is set", () => {
    const wrapper = factory({ ...step(), cadence: { target: null, min: 80, max: 95 } });

    expect(wrapper.get(".recap").text()).toContain("Cadence");
    expect(wrapper.get(".recap").text()).toContain("80–95 rpm");
  });

  it("emits remove after the confirm dialog", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Remove");
    expect(wrapper.emitted("remove")).toBeUndefined();
    expect(document.body.querySelector('[aria-label="Remove block"]')?.textContent).toContain(
      'Are you sure you want to remove "Z2 · Endurance"?'
    );

    await new DOMWrapper(document.body.querySelector(".confirm-dialog .ghost")!).trigger("click");
    expect(wrapper.emitted("remove")).toBeUndefined();

    await chooseAction(wrapper, "Remove");
    await new DOMWrapper(document.body.querySelector(".confirm-dialog .confirm")!).trigger("click");
    expect(wrapper.emitted("remove")).toHaveLength(1);
  });

  it("disables remove when the block cannot be deleted", async () => {
    const wrapper = factory();
    await wrapper.setProps({ removable: false });

    expect(
      wrapper.get('[aria-label="Remove Z2 · Endurance"]').attributes("disabled")
    ).toBeDefined();
    await wrapper.get('[aria-label="Remove Z2 · Endurance"]').trigger("click");

    expect(wrapper.emitted("remove")).toBeUndefined();
  });

  it("supports parent-controlled editing without inner actions", async () => {
    const wrapper = factory();
    await wrapper.setProps({ editing: true, hideActions: true });

    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Remove Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(false);
    expect(wrapper.get(".block-fields").text()).toContain("Power");

    await wrapper.setProps({ editing: false });
    expect(wrapper.find(".block-fields").exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(true);
  });

  it("keeps remove when the parent forces editing", async () => {
    const wrapper = factory();
    await wrapper.setProps({ editing: true });

    expect(wrapper.find(".recap").exists()).toBe(false);
    expect(wrapper.get(".block-fields").text()).toContain("Power");
    expect(wrapper.find('[aria-label="Done editing Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove Z2 · Endurance"]').element).toBeTruthy();
  });

  it("offers conversion when enabled", async () => {
    const wrapper = factory();
    await wrapper.setProps({ convertible: true });

    await wrapper.get('[aria-label="Convert Z2 · Endurance to repeated block"]').trigger("click");

    expect(wrapper.emitted("convert")).toHaveLength(1);
  });
});
