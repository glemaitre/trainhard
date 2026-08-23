import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import SessionTypesCard from "./SessionTypesCard.vue";
import type { SessionType, WorkoutTemplate } from "../lib/api";

const template: WorkoutTemplate = {
  template_id: "sweet-spot",
  name: "Sweet spot 3x12",
  tradition: "Coggan",
  category: "Threshold",
  description: "",
  segments: [],
  duration_h: 1.2,
  intensity_factor: 0.88,
  tss: 75,
};

const sessionType: SessionType = {
  id: 1,
  athlete_id: "a1",
  name: "Sweet spot 3x12",
  source_template_id: "sweet-spot",
  estimated_duration_h: 1.2,
  estimated_distance_m: 40_000,
  estimated_tss: 75,
  estimated_if: 0.88,
  notes: null,
  archived_at: null,
  created_at: "2026-01-01T00:00:00Z",
};

describe("SessionTypesCard", () => {
  it("copies a catalog template into the athlete library", async () => {
    const loadSessionTypes = vi.fn().mockResolvedValueOnce([]).mockResolvedValueOnce([sessionType]);
    const loadTemplates = vi.fn().mockResolvedValue([template]);
    const createSessionType = vi.fn().mockResolvedValue(sessionType);
    const wrapper = mount(SessionTypesCard, {
      props: {
        loadSessionTypes,
        loadTemplates,
        createSessionType,
        patchSessionType: vi.fn(),
        deleteSessionType: vi.fn(),
      },
    });
    await flushPromises();
    await wrapper.get("button.btn").trigger("click");
    await flushPromises();
    await wrapper.get(".catalog-row").trigger("click");
    await flushPromises();
    expect(createSessionType).toHaveBeenCalledWith({ source_template_id: "sweet-spot" });
    expect(wrapper.text()).toContain("Sweet spot 3x12");
  });
});
