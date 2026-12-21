import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { WorkoutTemplate } from "../lib/api";
import WorkoutOverviewNotes from "./WorkoutOverviewNotes.vue";

const templates: WorkoutTemplate[] = [
  {
    id: "endurance-id",
    template_id: "endurance-id",
    name: "Long ride",
    group: "endurance",
    category: "Endurance",
    environment: "unspecified",
    description: "Aerobic",
    default_duration_s: 3600,
    default_distance_m: 30000,
    block_layout: {
      nodes: [],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
    archived_at: null,
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
    segments: [],
    duration_h: 1,
    intensity_factor: 0.7,
    tss: 49,
  },
];

describe("WorkoutOverviewNotes", () => {
  it("shows the ride type above the description", () => {
    const wrapper = mount(WorkoutOverviewNotes, {
      props: {
        description: "Three by twelve.",
        coachComments: null,
        templateId: "endurance-id",
        templateName: "Long ride",
        templateGroup: "endurance",
        templates,
        editing: false,
      },
    });

    expect(wrapper.get(".ride-type").text()).toContain("Long ride");
    expect(wrapper.get(".ride-type").text()).toContain("Endurance");
    expect(wrapper.get(".prose").text()).toContain("Three by twelve.");
    expect(wrapper.find(".picker-list").exists()).toBe(false);
  });

  it("switches the type picker on while editing", async () => {
    const wrapper = mount(WorkoutOverviewNotes, {
      props: {
        description: "",
        coachComments: null,
        templateId: null,
        templateName: null,
        templateGroup: null,
        templates,
        editing: true,
      },
    });

    expect(wrapper.find(".picker-list").exists()).toBe(true);
    expect(wrapper.find('[aria-label="Description"]').exists()).toBe(true);
    await wrapper.get('[aria-label="Description"]').setValue("Held Z2.");
    await flushPromises();
    expect(wrapper.emitted("update:description")?.at(-1)).toEqual(["Held Z2."]);
  });

  it("hides the ride type when asked", () => {
    const wrapper = mount(WorkoutOverviewNotes, {
      props: {
        description: "Hidden",
        coachComments: "Coach note",
        templateId: "endurance-id",
        templateName: "Long ride",
        templateGroup: "endurance",
        templates,
        editing: false,
        showType: false,
      },
    });

    expect(wrapper.find(".ride-type").exists()).toBe(false);
    expect(wrapper.text()).toContain("Coach note");
  });
});
