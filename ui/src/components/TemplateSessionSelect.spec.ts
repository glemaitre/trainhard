import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

function template(group: TemplateGroup, name: string): WorkoutTemplate {
  return {
    id: `${group}-id`,
    template_id: `${group}-id`,
    name,
    group,
    category: "Intervals",
    environment: "unspecified",
    description: `${name} details`,
    default_duration_s: 3600,
    default_distance_m: 30000,
    block_layout: {
      nodes: [
        {
          type: "step",
          label: "Work",
          end: { kind: "time", duration_s: 600 },
          power: { basis: "ftp", value: 0.9 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
    archived_at: null,
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
    segments: [],
    duration_h: 1,
    intensity_factor: 0.9,
    tss: 81,
  };
}

const templates = [template("endurance", "Long ride"), template("sprint", "Sprints")];

const wrappers: ReturnType<typeof mount>[] = [];

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("TemplateSessionSelect", () => {
  it("lists groups and emits the chosen template", async () => {
    const wrapper = mount(TemplateSessionSelect, {
      props: { templates, selectedId: null },
      attachTo: document.body,
    });
    wrappers.push(wrapper);

    const triggers = wrapper.findAll(".group-trigger");
    expect(triggers.map((button) => button.attributes("aria-label"))).toEqual([
      "Endurance",
      "Sprint",
    ]);
    expect(wrapper.get('[data-testid="clear-template"]').attributes("disabled")).toBeDefined();

    await triggers[0].trigger("click");
    await flushPromises();
    const option = [...document.body.querySelectorAll<HTMLButtonElement>(".template")].find(
      (button) => button.textContent?.includes("Long ride")
    )!;
    await new DOMWrapper(option).trigger("click");
    await flushPromises();

    expect(wrapper.emitted("update:selectedId")?.[0]).toEqual(["endurance-id"]);
  });

  it("swaps the planning estimates for the session shape on request", async () => {
    const wrapper = mount(TemplateSessionSelect, {
      props: { templates, selectedId: null, optionDetail: "profile" },
      attachTo: document.body,
    });
    wrappers.push(wrapper);

    await wrapper.findAll(".group-trigger")[0].trigger("click");
    await flushPromises();

    const option = [...document.body.querySelectorAll<HTMLButtonElement>(".template")][0];
    expect(option.textContent).toContain("Long ride");
    expect(option.textContent).not.toContain("TSS");
    expect(option.querySelectorAll('[aria-label="Workout power profile"] .block').length).toBe(1);
  });

  it("clears the selection", async () => {
    const wrapper = mount(TemplateSessionSelect, {
      props: { templates, selectedId: "sprint-id" },
      attachTo: document.body,
    });
    wrappers.push(wrapper);

    expect(wrapper.get('[aria-label="Sprint"]').text()).toContain("Sprints");
    await wrapper.get('[data-testid="clear-template"]').trigger("click");
    expect(wrapper.emitted("update:selectedId")?.[0]).toEqual([null]);
    expect(wrapper.emitted("clear")).toHaveLength(1);
  });
});
