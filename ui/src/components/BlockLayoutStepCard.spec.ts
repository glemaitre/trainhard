import { DOMWrapper, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { BlockLayoutStep } from "../lib/api";
import BlockLayoutStepCard from "./BlockLayoutStepCard.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
}));

function step(): BlockLayoutStep {
  return {
    type: "step",
    end: { kind: "time", duration_s: 600 },
    power: { basis: "ftp", value: 0.65 },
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
    expect(wrapper.get(".recap").text()).toContain("Duration");
    expect(wrapper.get(".recap").text()).toContain("10:00");
    expect(wrapper.get(".recap").text()).toContain("65% FTP");
    expect(wrapper.get(".recap").text()).not.toContain("End");
    expect(wrapper.find(".block-fields").exists()).toBe(false);
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("swaps the recap for the fields while editing, and the pen for a floppy", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Edit");
    expect(wrapper.find(".recap").exists()).toBe(false);
    expect(wrapper.get(".block-fields").text()).toContain("Power");
    expect(wrapper.get(".block-fields").text()).toContain("Duration");
    expect(wrapper.get(".title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.findAll(".block-fields option").map((option) => option.text())).not.toContain(
      "Distance"
    );
    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove Z2 · Endurance"]').element).toBeTruthy();
    expect(
      wrapper.find('[aria-label="Done editing Z2 · Endurance"] .fa-floppy-disk').exists()
    ).toBe(true);

    await wrapper.get('[aria-label="Done editing Z2 · Endurance"]').trigger("click");
    expect(wrapper.find(".block-fields").exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(true);
    expect(wrapper.get('[aria-label="Edit Z2 · Endurance"]').element).toBeTruthy();
  });

  it("patches the power value and retitles the card from its zone", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Edit");
    await wrapper.get('[aria-label="Power value"]').setValue("83");

    expect(wrapper.emitted("patch")?.at(-1)).toEqual([{ power: { basis: "ftp", value: 0.83 } }]);
  });

  it("shows an exact cadence target once one is set", () => {
    const wrapper = factory({ ...step(), cadence: { target: 90, min: null, max: null } });

    expect(wrapper.get(".recap").text()).toContain("Cadence");
    expect(wrapper.get(".recap").text()).toContain("90 rpm");
  });

  it("edits cadence as one optional three-digit value", async () => {
    const wrapper = factory();

    await chooseAction(wrapper, "Edit");
    const cadence = wrapper.get('[aria-label="Cadence"]');
    expect(cadence.attributes("maxlength")).toBe("3");
    expect(cadence.attributes("size")).toBe("3");
    expect(wrapper.get(".input-unit").text()).toContain("rpm");
    await cadence.setValue("95");

    expect(wrapper.emitted("patch")?.at(-1)).toEqual([
      { cadence: { target: 95, min: null, max: null }, hr: null },
    ]);

    await wrapper.setProps({
      step: { ...step(), cadence: { target: 95, min: null, max: null } },
    });
    const updatedCadence = wrapper.get('[aria-label="Cadence"]');
    await updatedCadence.setValue("");
    await updatedCadence.trigger("blur");
    expect(wrapper.emitted("patch")?.at(-1)).toEqual([{ cadence: null, hr: null }]);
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

  it("emits confirm from a floppy when the parent is saving a new block", async () => {
    const wrapper = factory();
    await wrapper.setProps({ editing: true, confirmIcon: "floppy-disk" });

    expect(wrapper.find(".recap").exists()).toBe(false);
    expect(wrapper.find('[aria-label="Save block"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Done editing Z2 · Endurance"]').exists()).toBe(false);

    await wrapper.get('[aria-label="Save block"]').trigger("click");
    expect(wrapper.emitted("confirm")).toHaveLength(1);
  });

  it("offers conversion when enabled", async () => {
    const wrapper = factory();
    await wrapper.setProps({ convertible: true });

    await wrapper.get('[aria-label="Convert Z2 · Endurance to repeated block"]').trigger("click");

    expect(wrapper.emitted("convert")).toHaveLength(1);
  });

  it("titles a watts step from its Grappe zone", () => {
    const wrapper = factory({
      ...step(),
      power: { basis: "watts", value: 240 },
    });

    expect(wrapper.get(".title-text").text()).toContain("I2 · Fundamental Endurance");
    expect(wrapper.get(".title-text").text()).not.toContain("240 W");
    expect(wrapper.get(".recap").text()).toContain("240 W");
  });

  it("shows a measurement selector only while editing and derives duration and watts", async () => {
    const measurementStep: BlockLayoutStep = {
      ...step(),
      power: { basis: "watts", value: 200 },
      measurement_interval: { start_t: 0, end_t: 120 },
    };
    const wrapper = mount(BlockLayoutStepCard, {
      props: {
        step: measurementStep,
        editing: false,
        measurementPoints: [
          { t: 0, power: 100 },
          { t: 60, power: 200 },
          { t: 120, power: 300 },
        ].map((point) => ({
          ...point,
          d: null,
          lat: null,
          lng: null,
          alt: 100,
          speed: null,
          hr: null,
          cadence: null,
          temp: null,
        })),
        measurementMetrics: ["power", "alt", "hr"],
        measurementDuration: 120,
      },
    });

    expect(wrapper.find(".measurement-chart").exists()).toBe(false);
    await wrapper.setProps({ editing: true });
    const chart = wrapper.getComponent({ name: "CombinedChart" });
    expect(chart.props("defaultSelectedMetrics")).toEqual(["power", "alt"]);
    expect(wrapper.find(".resize-handle").exists()).toBe(true);

    chart.vm.$emit("update:range", { start: 60, end: 120 });
    expect(wrapper.emitted("patch")?.at(-1)).toEqual([
      {
        end: { kind: "time", duration_s: 60 },
        power: { basis: "watts", value: 250 },
        power_end: null,
        measurement_interval: { start_t: 60, end_t: 120 },
      },
    ]);

    await wrapper.setProps({ editing: false });
    expect(wrapper.find(".measurement-chart").exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(true);
  });

  it("shows a reorder grip even when other actions are hidden", () => {
    const wrapper = mount(BlockLayoutStepCard, {
      props: { step: step(), hideActions: true, reorderable: true },
    });

    expect(wrapper.find('[aria-label="Reorder Z2 · Endurance"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
  });
});
