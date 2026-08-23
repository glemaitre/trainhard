import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/api", () => ({
  api: { plannedWorkout: vi.fn() },
}));

import { api, type PlannedWorkout } from "../../lib/api";
import PlannedSessionDetail from "./PlannedSessionDetail.vue";

const planned: PlannedWorkout = {
  id: 9,
  athlete_id: "a1",
  planned_day: "2026-08-23",
  template_id: null,
  session_type_id: 1,
  completed_workout_id: null,
  estimated_tss: 80,
  estimated_duration_h: 1.5,
  estimated_distance_m: 40000,
  estimated_if: 0.8,
  ftp_used: null,
  notes: "Keep it steady.",
  created_at: "2026-08-01T00:00:00Z",
  template_name: null,
  template_tradition: null,
  template_category: null,
  session_type_name: "Sweet spot",
};

beforeEach(() => {
  vi.mocked(api.plannedWorkout).mockResolvedValue(planned);
});

describe("PlannedSessionDetail", () => {
  it("shows the plan estimates and notes", async () => {
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      global: { stubs: { WorkoutView: true } },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.text()).toContain("40.0 km");
    expect(wrapper.text()).toContain("1h30");
    expect(wrapper.text()).toContain("80");
    expect(wrapper.text()).toContain("Keep it steady.");
    expect(wrapper.findComponent({ name: "WorkoutView" }).exists()).toBe(false);
  });

  it("adds the linked workout experience after completion", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({ ...planned, completed_workout_id: 44 });
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      global: { stubs: { WorkoutView: { template: '<div class="workout-stub" />' } } },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Completed activity");
    expect(wrapper.find(".workout-stub").exists()).toBe(true);
  });
});
