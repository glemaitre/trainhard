import { DOMWrapper, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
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

  it("shows absolute targets per kilogram in the timeline and step card", async () => {
    const wrapper = factory({
      modelValue: { ...layout(), nodes: [timeStep(600, "watts", 253.4)] },
      ftpWatts: null,
      mapWatts: null,
      perKg: true,
      weightKg: 72.4,
    });

    expect(wrapper.get(".power-bar").attributes("title")).toBe("3.50 W/kg");
    expect(wrapper.get(".step-card .title-text").text()).toContain("3.50 W/kg");
    expect(wrapper.get(".step-card .recap").text()).toContain("3.50 W/kg");

    await wrapper.setProps({ perKg: false });
    expect(wrapper.get(".step-card .recap").text()).toContain("253 W");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("changes resolved targets without marking the layout edited", async () => {
    const wrapper = factory({ perKg: true, weightKg: 70 });
    const model = wrapper.props("modelValue");

    expect(wrapper.get(".step-card .recap").text()).toContain("2.60 W/kg");
    await wrapper.setProps({ perKg: false });

    expect(wrapper.get(".step-card .recap").text()).toContain("182 W");
    expect(wrapper.props("modelValue")).toBe(model);
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("converts edited absolute targets to watts and re-displays the typed W/kg", async () => {
    const wrapper = factory({
      modelValue: { ...layout(), nodes: [timeStep(600, "watts", 200)] },
      perKg: true,
      weightKg: 72.4,
      editable: true,
      editingMetrics: true,
    });
    const input = wrapper.get('[aria-label="Power value"]');

    await input.setValue("3.50");
    const next = emittedLayout(wrapper);
    expect(next.nodes[0]).toMatchObject({ power: { basis: "watts", value: 253.4 } });

    await wrapper.setProps({ modelValue: next });
    expect((input.element as HTMLInputElement).value).toBe("3.50");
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

  it("adds a persisted block from completed power measurements outside the pen", async () => {
    const measurementPoints = [
      { t: 0, power: 100 },
      { t: 60, power: 200 },
      { t: 120, power: 300 },
    ].map((point) => ({
      ...point,
      d: null,
      lat: null,
      lng: null,
      alt: null,
      speed: null,
      hr: null,
      cadence: null,
      temp: null,
    }));
    const wrapper = factory({
      editable: true,
      measurementPoints,
      measurementMetrics: ["power", "alt"],
      measurementDuration: 120,
    });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    const option = wrapper
      .findAll(".add-option")
      .find((item) => item.text() === "From measurement");
    expect(option).toBeTruthy();
    await option!.trigger("click");

    expect(emittedLayout(wrapper).nodes.at(-1)).toMatchObject({
      type: "step",
      end: { kind: "time", duration_s: 120 },
      power: { basis: "watts", value: 200 },
      measurement_interval: { start_t: 0, end_t: 120 },
    });
  });

  it("does not offer measurement blocks without completed power data", async () => {
    const wrapper = factory({
      editable: true,
      measurementPoints: [],
      measurementMetrics: ["alt"],
    });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    expect(wrapper.findAll(".add-option").map((item) => item.text())).not.toContain(
      "From measurement"
    );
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

  it("keeps the add ghost after the last block", () => {
    const wrapper = factory({ editable: true });
    const children = [...wrapper.get(".timeline").element.children];
    const last = children.at(-1) as HTMLElement;
    expect(last.querySelector('[aria-label="Add block"]')).toBeTruthy();
    expect(wrapper.get(".add-card-anchor").text()).toContain("New block");
  });

  it("shows only the add ghost when the layout is empty", () => {
    const wrapper = factory({
      editable: true,
      modelValue: {
        nodes: [],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
    });

    expect(wrapper.findAll(".step-card")).toHaveLength(0);
    expect(wrapper.find('[aria-label="Add block"]').exists()).toBe(true);
    expect(wrapper.get(".add-card-anchor").text()).toContain("New block");
  });

  it("still drops the heading when editable and the host owns the title", () => {
    expect(factory({ editable: true, title: null }).find(".section-heading").exists()).toBe(false);
    expect(factory({ editable: true, title: null }).find('[aria-label="Add block"]').exists()).toBe(
      true
    );
  });

  it("opens the new block in edit and saves it back to recap with the floppy", async () => {
    const wrapper = factory({ editable: true });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper.get(".add-option").trigger("click");
    await wrapper.setProps({ modelValue: emittedLayout(wrapper) });

    expect(wrapper.findAll('[aria-label="Step duration"]')).toHaveLength(1);
    expect(wrapper.find('[aria-label="Save block"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Done editing Z2 · Endurance"]').exists()).toBe(false);

    await wrapper.get('[aria-label="Save block"]').trigger("click");
    expect(wrapper.find('[aria-label="Save block"]').exists()).toBe(false);
    expect(wrapper.findAll('[aria-label="Step duration"]')).toHaveLength(0);
  });

  it("skips the floppy while every block is already in metric edit", async () => {
    const wrapper = factory({ editable: true, editingMetrics: true });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper.get(".add-option").trigger("click");
    await wrapper.setProps({ modelValue: emittedLayout(wrapper) });

    expect(wrapper.find('[aria-label="Save block"]').exists()).toBe(false);
    expect(wrapper.findAll('[aria-label="Step duration"]').length).toBeGreaterThan(1);
  });

  it("hides reorder grips until the layout is editable", () => {
    expect(factory().find(".drag-grip").exists()).toBe(false);
    expect(factory({ editable: true }).find('[aria-label="Reorder Z2 · Endurance"]').exists()).toBe(
      true
    );
    expect(factory({ editable: true }).find('[aria-label="Reorder repeated block"]').exists()).toBe(
      true
    );
  });

  it("moves a top-level block with the grip keys", async () => {
    const wrapper = factory({ editable: true });

    await wrapper
      .get('[aria-label="Reorder repeated block"]')
      .trigger("keydown", { key: "ArrowUp" });

    expect(emittedLayout(wrapper).nodes[0]).toMatchObject({ type: "repeat" });
  });

  it("reorders steps inside a repeated block with the grip keys", async () => {
    const wrapper = factory({ editable: true });

    await wrapper.get(".repeat-steps .drag-grip").trigger("keydown", { key: "ArrowDown" });

    const repeat = emittedLayout(wrapper).nodes[1];
    expect(repeat).toMatchObject({ type: "repeat" });
    if (repeat.type !== "repeat") return;
    expect(repeat.nodes[0]).toMatchObject({ power: { value: 0.5 } });
    expect(repeat.nodes[1]).toMatchObject({ power: { value: 1.05 } });
  });

  it("inserts a dragged block at the pointer", async () => {
    const wrapper = factory({ editable: true });
    wrapper.findAll('[data-reorder-list="root"]').forEach((item, index) => {
      vi.spyOn(item.element, "getBoundingClientRect").mockReturnValue({
        x: 0,
        y: index * 100,
        top: index * 100,
        left: 0,
        bottom: index * 100 + 100,
        right: 100,
        width: 100,
        height: 100,
        toJSON() {
          return {};
        },
      });
    });

    const grip = wrapper.get('[aria-label="Reorder repeated block"]').element;
    grip.dispatchEvent(new PointerEvent("pointerdown", { button: 0, clientY: 150 }));
    grip.dispatchEvent(new PointerEvent("pointermove", { clientY: 10 }));
    await nextTick();
    expect(wrapper.find(".drop-line").exists()).toBe(true);

    grip.dispatchEvent(new PointerEvent("pointerup", { clientY: 10 }));
    await nextTick();
    expect(emittedLayout(wrapper).nodes[0]).toMatchObject({ type: "repeat" });
  });
});
