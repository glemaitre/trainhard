import { DOMWrapper, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { BlockLayout } from "../lib/api";
import { timeStep } from "../lib/blockLayout";
import BlockLayoutEditor from "./BlockLayoutEditor.vue";

function layout(): BlockLayout {
  return {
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
}

function factory(props: Record<string, unknown> = {}) {
  return mount(BlockLayoutEditor, {
    props: { modelValue: layout(), group: "endurance", ftpWatts: 280, mapWatts: 360, ...props },
  });
}

function emittedLayout(wrapper: ReturnType<typeof factory>): BlockLayout {
  const events = wrapper.emitted("update:modelValue");
  expect(events).toBeTruthy();
  return events!.at(-1)![0] as BlockLayout;
}

describe("BlockLayoutEditor", () => {
  it("lists each block and the repeat count without edit controls", () => {
    const wrapper = factory();

    expect(wrapper.get(".step-card .title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.get('[aria-label="Repeated block"] .repeat-count').text()).toBe("3 times");
    expect(wrapper.findAll(".repeat-steps .step-card")).toHaveLength(2);
    expect(wrapper.find('[aria-label="Add block"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Edit "]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Remove "]').exists()).toBe(false);
  });

  it("drops its heading when the host owns one", () => {
    expect(factory().get(".section-heading h3").text()).toBe("Block layout");
    expect(factory({ title: null }).find(".section-heading").exists()).toBe(false);
  });

  it("appends a single block without touching the existing ones", async () => {
    const wrapper = factory({ editable: true });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper.get(".add-option").trigger("click");

    const next = emittedLayout(wrapper);
    expect(next.nodes).toHaveLength(3);
    expect(next.nodes[2]).toMatchObject({ type: "step" });
    expect(next.nodes[0]).toEqual(layout().nodes[0]);
  });

  it("converts a repeated block back to its first block", async () => {
    const wrapper = factory({ editable: true });

    await wrapper.get('[aria-label="Convert repeated block to single block"]').trigger("click");

    const next = emittedLayout(wrapper);
    expect(next.nodes).toHaveLength(2);
    expect(next.nodes[1]).toEqual(timeStep(300, "ftp", 1.05));
  });

  it("keeps a removal confirmation before dropping a repeated block", async () => {
    const wrapper = factory({ editable: true });

    await wrapper.get('[aria-label="Remove repeated block"]').trigger("click");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();

    await new DOMWrapper(document.body.querySelector(".confirm-dialog .confirm")!).trigger("click");
    expect(emittedLayout(wrapper).nodes).toHaveLength(1);
  });

  it("opens every block's fields at once while editing metrics", () => {
    const wrapper = factory({ editable: true, editingMetrics: true });

    expect(wrapper.findAll('[aria-label="Repeat count"]')).toHaveLength(1);
    expect(wrapper.find('[aria-label="Edit repeated block"]').exists()).toBe(false);
  });
});
