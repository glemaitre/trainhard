import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
import WorkoutSessionsCard from "./WorkoutSessionsCard.vue";

function template(group: TemplateGroup = "endurance"): WorkoutTemplate {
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
      remaining_target: { basis: "free", value: null },
    },
    archived_at: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    segments: [{ duration_s: 3600, pct_ftp: 0.65, label: "Steady" }],
    duration_h: 1,
    intensity_factor: 0.65,
    tss: 42,
  };
}

function factory(isCoach = true) {
  const props = {
    isCoach,
    loadTemplates: vi.fn().mockResolvedValue([template("endurance"), template("sprint")]),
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
  it("shows compact rows with group and block_layout metadata", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    expect(wrapper.find("table").exists()).toBe(true);
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(wrapper.text()).toContain("Endurance");
    expect(wrapper.text()).toContain("Sprint");
    expect(wrapper.text()).toContain("1h00");
    expect(wrapper.text()).toContain("42");
    expect(wrapper.text()).toContain("0.65");
    expect(wrapper.text()).toContain("60m Steady · 65% FTP");
    expect(wrapper.text()).not.toContain("Coggan");
    expect(wrapper.get(".session").attributes("style")).toContain(
      "border-left-color: var(--workout-group-endurance)"
    );
  });

  it("keeps athlete users read-only", async () => {
    const { wrapper } = factory(false);
    await flushPromises();

    expect(wrapper.findAll("button")).toHaveLength(0);
  });

  it("creates, edits, duplicates, and archives through view-owned callbacks", async () => {
    const { wrapper, props } = factory(true);
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((button) => button.text() === "New")!
      .trigger("click");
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

    await wrapper.get('[aria-label="Archive endurance session"]').trigger("click");
    await flushPromises();
    expect(props.archiveTemplate).toHaveBeenCalledWith("endurance-session");
    expect(props.loadTemplates).toHaveBeenCalledTimes(5);
  });
});
