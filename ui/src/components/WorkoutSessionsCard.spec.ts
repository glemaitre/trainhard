import { flushPromises, mount, DOMWrapper } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TemplateGroup, WorkoutTemplate, WorkoutTemplateCreate } from "../lib/api";
import type { WorkoutSessionFilter } from "../lib/workoutSessionFilters";
import FloatingTooltip from "./FloatingTooltip.vue";
import WorkoutSessionFilterBar from "./WorkoutSessionFilterBar.vue";
import PowerUnitToggle from "./PowerUnitToggle.vue";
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
    segments: [{ duration_s: 3600, pct_ftp: 0.65 }],
    duration_h: 1,
    intensity_factor: 0.65,
    tss: 42,
    ...overrides,
  };
}

function factory(
  isCoach = true,
  templates = [template("endurance"), template("sprint")],
  overrides: Record<string, unknown> = {}
) {
  const props = {
    isCoach,
    loadTemplates: vi.fn().mockResolvedValue(templates),
    createTemplate: vi.fn().mockResolvedValue(undefined),
    patchTemplate: vi.fn().mockResolvedValue(undefined),
    archiveTemplate: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
  const wrapper = mount(WorkoutSessionsCard, {
    props,
    global: {
      stubs: {
        ExpandableCard: { template: "<section><slot name='actions' /><slot /></section>" },
        WorkoutSessionEditorDrawer: {
          name: "WorkoutSessionEditorDrawer",
          props: ["open", "mode", "modelValue", "canPrevious", "canNext"],
          emits: ["save", "close", "previous", "next", "update:modelValue"],
          template:
            "<form v-if='open' class='drawer-stub' @submit.prevent=\"$emit('save')\"><span class='mode'>{{ mode }}</span><span class='draft-name'>{{ modelValue.name }}</span><button type='button' class='previous' :disabled='!canPrevious' @click=\"$emit('previous')\">Previous</button><button type='button' class='next' :disabled='!canNext' @click=\"$emit('next')\">Next</button><button type='button' class='cancel' @click=\"$emit('close')\">Cancel</button><button type='submit'>Save</button></form>",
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
    ).toEqual(["Template", "Duration", "Distance", "TSS", "IF", "Block layout"]);
    expect(wrapper.text()).toContain("1h00");
    expect(wrapper.text()).toContain("42");
    expect(wrapper.text()).toContain("0.65");
    expect(wrapper.text()).toContain("60m Z2 · Endurance · 65% FTP");
    expect(wrapper.text()).not.toContain("Coggan");
    expect(wrapper.get(".session").attributes("style")).toContain(
      "border-left-color: var(--workout-group-endurance)"
    );
    expect(wrapper.text()).not.toContain("A useful workout.");
  });

  it("switches layout summaries with the header toggle without editing a ride type", async () => {
    const endurance = template("endurance", {
      block_layout: {
        nodes: [
          {
            type: "step",
            end: { kind: "time", duration_s: 3600 },
            power: { basis: "ftp", value: 0.95 },
            cadence: null,
          },
        ],
        duration_behavior: "fill",
        default_power: { basis: "map", value: 0.575 },
      },
    });
    const { wrapper, props } = factory(false, [endurance], {
      ftpWatts: 300,
      mapWatts: 400,
      perKg: true,
      weightKg: 72.4,
    });
    await flushPromises();

    expect(wrapper.text()).toContain("95% FTP · 3.94 W/kg");
    const toggle = wrapper.getComponent(PowerUnitToggle);
    await toggle.findAll("button")[0].trigger("click");
    expect(wrapper.emitted("update:perKg")?.[0]).toEqual([false]);

    await wrapper.setProps({ perKg: false });
    expect(wrapper.text()).toContain("95% FTP · 285 W");
    expect(props.createTemplate).not.toHaveBeenCalled();
    expect(props.patchTemplate).not.toHaveBeenCalled();
  });

  it("shows truncated table details in floating tooltips", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    const tooltips = wrapper.findAllComponents(FloatingTooltip);
    expect(tooltips.some((tooltip) => tooltip.props("text") === "A useful workout.")).toBe(true);
    expect(wrapper.find('[aria-label="endurance session description"]').exists()).toBe(true);

    await wrapper.get(".description-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe("A useful workout.");

    await wrapper.get(".description-tooltip").trigger("mouseleave");
    await wrapper.get(".block-layout-tooltip").trigger("mouseenter");
    const blockTooltip = document.body.querySelector('[role="tooltip"]')!;
    expect(blockTooltip.querySelector("strong")?.textContent).toBe("Z2 · Endurance");
    expect(blockTooltip.textContent).toContain("power 65% FTP");
    expect(blockTooltip.textContent).not.toContain("60m Z2 · Endurance · 65% FTP");
  });

  it("keeps athlete users read-only", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    expect(wrapper.find('[aria-label="New workout template"]').exists()).toBe(false);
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
    expect(wrapper.text()).toContain("No workout templates match these filters.");
  });

  it("creates, edits, duplicates, and archives through view-owned callbacks", async () => {
    const { wrapper, props } = factory(true);
    await flushPromises();

    await wrapper.get('[aria-label="New workout template"]').trigger("click");
    expect(wrapper.get(".mode").text()).toBe("new");
    expect(wrapper.get(".draft-name").text()).toBe("");
    expect(wrapper.find(".editor-panel").exists()).toBe(false);
    const drawer = wrapper.getComponent({ name: "WorkoutSessionEditorDrawer" });
    drawer.vm.$emit("update:modelValue", {
      ...(drawer.props("modelValue") as WorkoutTemplateCreate),
      name: "Tempo builder",
    });
    await nextTick();
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(props.createTemplate).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "tempo-builder",
        name: "Tempo builder",
        group: "endurance",
        description: "",
        default_duration_s: null,
        default_distance_m: null,
        block_layout: expect.objectContaining({ nodes: [] }),
      })
    );

    await wrapper.get('[aria-label="Edit endurance session"]').trigger("click");
    expect(wrapper.get(".mode").text()).toBe("edit");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(props.patchTemplate).toHaveBeenCalledWith(
      "endurance-session",
      expect.objectContaining({ name: "endurance session", environment: "unspecified" })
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

  it("saves before navigating through the visible filtered rows", async () => {
    const first = template("endurance", {
      id: "easy-a",
      template_id: "easy-a",
      name: "Easy A",
    });
    const second = template("endurance", {
      id: "easy-b",
      template_id: "easy-b",
      name: "Easy B",
      environment: "outdoor",
    });
    const { wrapper, props } = factory(true, [first, second, template("sprint")]);
    await flushPromises();

    wrapper
      .getComponent(WorkoutSessionFilterBar)
      .vm.$emit("update:modelValue", [
        { id: "group", selected: ["endurance"] },
      ] satisfies WorkoutSessionFilter[]);
    await nextTick();
    await wrapper.get('[aria-label="Edit Easy B"]').trigger("click");

    expect(wrapper.get(".next").attributes("disabled")).toBeDefined();
    expect(wrapper.get(".previous").attributes("disabled")).toBeUndefined();
    await wrapper.get(".previous").trigger("click");
    await flushPromises();

    expect(props.patchTemplate).toHaveBeenCalledWith(
      "easy-b",
      expect.objectContaining({ name: "Easy B", environment: "outdoor" })
    );
    expect(wrapper.get(".draft-name").text()).toBe("Easy A");
    expect(wrapper.get(".previous").attributes("disabled")).toBeDefined();
    expect(wrapper.get(".next").attributes("disabled")).toBeUndefined();
  });

  it("stays on the current row when save-before-navigation fails", async () => {
    const first = template("endurance", {
      id: "easy-a",
      template_id: "easy-a",
      name: "Easy A",
    });
    const second = template("endurance", {
      id: "easy-b",
      template_id: "easy-b",
      name: "Easy B",
    });
    const { wrapper, props } = factory(true, [first, second]);
    props.patchTemplate.mockRejectedValueOnce(new Error("Save failed"));
    await flushPromises();
    await wrapper.get('[aria-label="Edit Easy B"]').trigger("click");
    await wrapper.get(".previous").trigger("click");
    await flushPromises();

    expect(wrapper.get(".draft-name").text()).toBe("Easy B");
    expect(props.loadTemplates).toHaveBeenCalledTimes(1);
  });

  it("paginates the table at ten templates per page", async () => {
    const templates = Array.from({ length: 11 }, (_, index) =>
      template("endurance", {
        id: `session-${index}`,
        template_id: `session-${index}`,
        name: `Base ${String(index).padStart(2, "0")}`,
        default_duration_s: 3600 + index,
        tss: 42 + index,
      })
    );
    const { wrapper } = factory(false, templates);
    await flushPromises();

    expect(wrapper.findAll("tbody tr")).toHaveLength(10);
    expect(wrapper.find(".pagination").exists()).toBe(true);
    expect(wrapper.get(".pagination").text()).toContain("1–10 of 11 templates");
    expect(wrapper.get(".pagination").attributes("aria-label")).toBe("Workout templates pages");
    expect(wrapper.text()).toContain("Base 00");
    expect(wrapper.text()).not.toContain("Base 10");

    await wrapper.get('[aria-label="Next page"]').trigger("click");

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.get(".pagination").text()).toContain("11–11 of 11 templates");
    expect(wrapper.get(".pagination").text()).toContain("Page 2 of 2");
    expect(wrapper.text()).toContain("Base 10");
    expect(wrapper.text()).not.toContain("Base 00");
  });

  it("hides pagination when filters leave at most ten templates", async () => {
    const templates = [
      ...Array.from({ length: 11 }, (_, index) =>
        template("endurance", {
          id: `easy-${index}`,
          template_id: `easy-${index}`,
          name: `Base ${index}`,
        })
      ),
      template("sprint", { id: "sprint-only", template_id: "sprint-only", name: "Sprint only" }),
    ];
    const { wrapper } = factory(false, templates);
    await flushPromises();
    await wrapper.get('[aria-label="Next page"]').trigger("click");
    expect(wrapper.get(".pagination").text()).toContain("Page 2 of 2");

    wrapper
      .getComponent(WorkoutSessionFilterBar)
      .vm.$emit("update:modelValue", [
        { id: "group", selected: ["sprint"] },
      ] satisfies WorkoutSessionFilter[]);
    await nextTick();

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.find(".pagination").exists()).toBe(false);
    expect(wrapper.get("tbody tr").text()).toContain("Sprint only");
  });
});
