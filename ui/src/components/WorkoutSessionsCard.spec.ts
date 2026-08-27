import { flushPromises, mount, DOMWrapper } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
import type { WorkoutSessionFilter } from "../lib/workoutSessionFilters";
import FloatingTooltip from "./FloatingTooltip.vue";
import WorkoutSessionFilterBar from "./WorkoutSessionFilterBar.vue";
import WorkoutSessionsCard from "./WorkoutSessionsCard.vue";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

function template(
  group: TemplateGroup = "endurance",
  overrides: Partial<WorkoutTemplate> = {}
): WorkoutTemplate {
  return {
    id: `${group}-session`,
    template_id: `${group}-session`,
    name: `${group} session`,
    group,
    category: "Endurance",
    environment: "unspecified",
    description: "A useful workout.",
    default_duration_s: 3600,
    default_distance_m: 30_000,
    block_layout: {
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          label: "Steady",
          power: { basis: "ftp", value: 0.65 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
    archived_at: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    segments: [{ duration_s: 3600, pct_ftp: 0.65, label: "Steady" }],
    duration_h: 1,
    intensity_factor: 0.65,
    tss: 42,
    ...overrides,
  };
}

function factory(isCoach = true, templates = [template("endurance"), template("sprint")]) {
  const props = {
    isCoach,
    loadTemplates: vi.fn().mockResolvedValue(templates),
    createTemplate: vi.fn().mockResolvedValue(undefined),
    patchTemplate: vi.fn().mockResolvedValue(undefined),
    archiveTemplate: vi.fn().mockResolvedValue(undefined),
  };
  const wrapper = mount(WorkoutSessionsCard, {
    props,
    global: {
      stubs: {
        ExpandableCard: { template: "<section><slot name='actions' /><slot /></section>" },
        WorkoutSessionEditorDrawer: {
          props: ["open", "mode", "modelValue"],
          emits: ["save", "close", "update:modelValue"],
          template:
            "<form v-if='open' class='drawer-stub' @submit.prevent=\"$emit('save')\"><span class='mode'>{{ mode }}</span><button type='button' class='cancel' @click=\"$emit('close')\">Cancel</button><button type='submit'>Save</button></form>",
        },
      },
    },
  });
  return { wrapper, props };
}

describe("WorkoutSessionsCard", () => {
  it("shows compact rows without a separate group column", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    expect(wrapper.find("table").exists()).toBe(true);
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(
      wrapper
        .findAll("thead th")
        .map((header) => (header.find("span").exists() ? header.get("span").text() : header.text()))
    ).toEqual(["Session", "Duration", "Distance", "TSS", "IF", "Block layout"]);
    expect(wrapper.text()).toContain("1h00");
    expect(wrapper.text()).toContain("42");
    expect(wrapper.text()).toContain("0.65");
    expect(wrapper.text()).toContain("60m Steady · 65% FTP");
    expect(wrapper.text()).not.toContain("Coggan");
    expect(wrapper.get(".session").attributes("style")).toContain(
      "border-left-color: var(--workout-group-endurance)"
    );
    expect(wrapper.text()).not.toContain("A useful workout.");
  });

  it("shows truncated table details in floating tooltips", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    const tooltips = wrapper.findAllComponents(FloatingTooltip);
    expect(tooltips.some((tooltip) => tooltip.props("text") === "A useful workout.")).toBe(true);
    expect(tooltips.some((tooltip) => tooltip.props("text") === "60m Steady · 65% FTP")).toBe(true);
    expect(wrapper.find('[aria-label="endurance session description"]').exists()).toBe(true);

    await wrapper.get(".description-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe("A useful workout.");

    await wrapper.get(".description-tooltip").trigger("mouseleave");
    await wrapper.get(".block-layout-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "60m Steady · 65% FTP"
    );
  });

  it("keeps athlete users read-only", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    expect(wrapper.find('[aria-label="New workout session"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Edit "]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Duplicate "]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Delete "]').exists()).toBe(false);
    expect(wrapper.get(".add-filter-trigger")).toBeDefined();
  });

  it("combines filters and shows a filtered empty state", async () => {
    const { wrapper } = factory(false, [
      template("endurance", { duration_h: 1, tss: 42, intensity_factor: 0.65 }),
      template("sprint", { duration_h: 2, tss: 90, intensity_factor: 0.9 }),
    ]);
    await flushPromises();

    const filterBar = wrapper.getComponent(WorkoutSessionFilterBar);
    filterBar.vm.$emit("update:modelValue", [
      { id: "group", selected: ["sprint"] },
      { id: "duration", min: 5400, max: null },
      { id: "tss", min: 80, max: 100 },
      { id: "if", min: 0.8, max: 1 },
    ] satisfies WorkoutSessionFilter[]);
    await nextTick();

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.get("tbody tr").text()).toContain("sprint session");

    filterBar.vm.$emit("update:modelValue", [
      { id: "if", min: null, max: 0.5 },
    ] satisfies WorkoutSessionFilter[]);
    await nextTick();

    expect(wrapper.find("table").exists()).toBe(false);
    expect(wrapper.text()).toContain("No workout sessions match these filters.");
  });

  it("creates, edits, duplicates, and archives through view-owned callbacks", async () => {
    const { wrapper, props } = factory(true);
    await flushPromises();

    await wrapper.get('[aria-label="New workout session"]').trigger("click");
    expect(wrapper.get(".mode").text()).toBe("new");
    expect(wrapper.find(".editor-panel").exists()).toBe(false);
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(props.createTemplate).toHaveBeenCalledWith(
      expect.objectContaining({ name: "New workout session", group: "endurance" })
    );

    await wrapper.get('[aria-label="Edit endurance session"]').trigger("click");
    expect(wrapper.get(".mode").text()).toBe("edit");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(props.patchTemplate).toHaveBeenCalledWith(
      "endurance-session",
      expect.objectContaining({ name: "endurance session" })
    );

    await wrapper.get('[aria-label="Duplicate endurance session"]').trigger("click");
    expect(wrapper.get(".mode").text()).toBe("duplicate");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(props.createTemplate).toHaveBeenLastCalledWith(
      expect.objectContaining({ name: "endurance session copy" })
    );

    await wrapper.get('[aria-label="Delete endurance session"]').trigger("click");
    await flushPromises();
    expect(props.archiveTemplate).not.toHaveBeenCalled();
    await new DOMWrapper(document.body.querySelector(".confirm-dialog .ghost")!).trigger("click");
    await flushPromises();
    expect(props.archiveTemplate).not.toHaveBeenCalled();

    await wrapper.get('[aria-label="Delete endurance session"]').trigger("click");
    await new DOMWrapper(document.body.querySelector(".confirm-dialog .confirm")!).trigger("click");
    await flushPromises();
    expect(props.archiveTemplate).toHaveBeenCalledWith("endurance-session");
    expect(props.loadTemplates).toHaveBeenCalledTimes(5);
  });
});
