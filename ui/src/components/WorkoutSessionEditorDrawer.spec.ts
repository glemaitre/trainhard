import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import type { WorkoutTemplateCreate } from "../lib/api";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import WorkoutSessionEditorDrawer from "./WorkoutSessionEditorDrawer.vue";

const wrappers: ReturnType<typeof mount>[] = [];

function draft(): WorkoutTemplateCreate {
  return {
    id: "endurance",
    name: "Endurance ride",
    group: "endurance",
    environment: "unspecified",
    description: "",
    default_duration_s: 3600,
    default_distance_m: null,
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
      default_power: { basis: "ftp", value: 0.65 },
    },
  };
}

function factory(props: Partial<InstanceType<typeof WorkoutSessionEditorDrawer>["$props"]> = {}) {
  const wrapper = mount(WorkoutSessionEditorDrawer, {
    props: {
      open: true,
      mode: "new",
      modelValue: draft(),
      ...props,
    },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  return wrapper;
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("WorkoutSessionEditorDrawer", () => {
  it("uses the shared drawer for new, edit, and duplicate contexts", async () => {
    const wrapper = factory();
    await flushPromises();

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "New workout session"
    );
    expect(document.body.textContent).toContain("New workout session");
    expect(document.body.textContent).toContain("Endurance ride");
    expect(document.body.querySelector(".drawer-title .session-name")?.textContent).toBe(
      "Endurance ride"
    );

    await wrapper.setProps({ mode: "edit" });
    expect(document.body.textContent).toContain("Edit workout session");

    await wrapper.setProps({ mode: "duplicate" });
    expect(document.body.textContent).toContain("Duplicate workout session");
  });

  it("adapts planned mode to the shared workout editor", async () => {
    const wrapper = factory({ mode: "edit", layoutMode: "planned" });
    await flushPromises();

    const editor = wrapper.getComponent(PlannedWorkoutEditor);
    expect(editor.props("modelValue")).toMatchObject({
      name: "Endurance ride",
      notes: "",
      total_duration_s: 3600,
      block_layout: draft().block_layout,
    });
    expect(editor.props("groupEditable")).toBe(false);
    expect(editor.props("environment")).toBeUndefined();
  });

  it("uses an icon save and closes from the toolbar, backdrop, or Escape", async () => {
    const wrapper = factory();
    await flushPromises();

    document.body
      .querySelector<HTMLButtonElement>('button[form="workout-session-editor-form"]')
      ?.click();
    await flushPromises();
    expect(wrapper.emitted("save")).toHaveLength(1);
    expect(
      document.body.querySelector('[aria-label="Save workout session"] .fa-check')
    ).not.toBeNull();

    document.body.querySelector<HTMLButtonElement>('[aria-label="Close"]')?.click();
    document.body.querySelector<HTMLButtonElement>(".backdrop")?.click();
    document.body
      .querySelector<HTMLElement>(".surface")
      ?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await flushPromises();
    expect(wrapper.emitted("close")).toHaveLength(3);
  });

  it("exposes enabled adjacent-session navigation in edit mode", async () => {
    const wrapper = factory({
      mode: "edit",
      canPrevious: true,
      canNext: false,
    });
    await flushPromises();

    const previous = document.body.querySelector<HTMLButtonElement>(
      '[aria-label="Previous workout session"]'
    )!;
    const next = document.body.querySelector<HTMLButtonElement>(
      '[aria-label="Next workout session"]'
    )!;
    expect(previous.disabled).toBe(false);
    expect(next.disabled).toBe(true);
    previous.click();
    next.click();
    await flushPromises();
    expect(wrapper.emitted("previous")).toHaveLength(1);
    expect(wrapper.emitted("next")).toBeUndefined();
  });

  it("maps shared editor updates back to the template draft", async () => {
    const wrapper = factory({ mode: "edit" });
    const editor = wrapper.getComponent(PlannedWorkoutEditor);

    editor.vm.$emit("update:modelValue", {
      name: "Tempo",
      notes: "Stay smooth",
      total_duration_s: 4200,
      distance_m: 35000,
      block_layout: draft().block_layout,
    });
    editor.vm.$emit("update:group", "power_interval");
    editor.vm.$emit("update:environment", "outdoor");
    await flushPromises();

    expect(wrapper.emitted("update:modelValue")?.[0][0]).toMatchObject({
      id: "endurance",
      name: "Tempo",
      description: "Stay smooth",
      default_duration_s: 4200,
      default_distance_m: 35000,
    });
    expect(wrapper.emitted("update:modelValue")?.[1][0]).toMatchObject({
      group: "power_interval",
    });
    expect(wrapper.emitted("update:modelValue")?.[2][0]).toMatchObject({
      environment: "outdoor",
    });
  });

  it("keeps the drawer open while saving and displays save errors", async () => {
    const wrapper = factory({ saving: true, error: "Template could not be saved" });
    await flushPromises();

    document.body.querySelector<HTMLButtonElement>(".backdrop")?.click();
    document.body.querySelector<HTMLButtonElement>('[aria-label="Close"]')?.click();
    await flushPromises();

    expect(wrapper.emitted("close")).toBeUndefined();
    expect(document.body.querySelector<HTMLButtonElement>(".primary")?.disabled).toBe(true);
    expect(document.body.querySelector('[role="alert"]')?.textContent).toContain(
      "Template could not be saved"
    );
  });
});
