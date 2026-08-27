import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import type { WorkoutTemplateCreate } from "../lib/api";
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
      duration_behavior: "repeat",
      remaining_target: { basis: "ftp", value: 0.65 },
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
    global: {
      stubs: {
        WorkoutBlockLayoutEditor: {
          props: ["modelValue", "mode"],
          template: "<div class='block_layout-editor-stub'>{{ mode }}</div>",
        },
      },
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

    await wrapper.setProps({ mode: "edit" });
    expect(document.body.textContent).toContain("Edit workout session");

    await wrapper.setProps({ mode: "duplicate" });
    expect(document.body.textContent).toContain("Duplicate workout session");
  });

  it("forwards planned layout mode to the block editor", async () => {
    factory({ mode: "edit", layoutMode: "planned" });
    await flushPromises();

    expect(document.body.querySelector(".block_layout-editor-stub")?.textContent).toBe("planned");
  });

  it("saves from the toolbar and closes from cancel, backdrop, or Escape", async () => {
    const wrapper = factory();
    await flushPromises();

    document.body
      .querySelector<HTMLButtonElement>('button[form="workout-session-editor-form"]')
      ?.click();
    await flushPromises();
    expect(wrapper.emitted("save")).toHaveLength(1);

    const buttons = [...document.body.querySelectorAll<HTMLButtonElement>("button")];
    buttons.find((button) => button.textContent === "Cancel")?.click();
    document.body.querySelector<HTMLButtonElement>(".backdrop")?.click();
    document.body
      .querySelector<HTMLElement>(".surface")
      ?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await flushPromises();
    expect(wrapper.emitted("close")).toHaveLength(3);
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
