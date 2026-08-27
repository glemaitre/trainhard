import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/api", () => ({
  api: {
    plannedWorkout: vi.fn(),
    patchPlannedWorkout: vi.fn(),
    workout: vi.fn(),
    track: vi.fn(),
  },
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
  map_used: null,
  notes: "Keep **it** steady.",
  created_at: "2026-08-01T00:00:00Z",
  template_name: null,
  template_category: null,
  template_group: null,
  snapshot_name: null,
  snapshot_source_block_layout: null,
  snapshot_block_layout: null,
  snapshot_metadata: null,
  session_type_name: "Sweet spot",
};

const wrappers: ReturnType<typeof mount>[] = [];

beforeEach(() => {
  vi.mocked(api.plannedWorkout).mockResolvedValue(planned);
  vi.mocked(api.patchPlannedWorkout).mockResolvedValue(planned);
  vi.mocked(api.workout).mockResolvedValue({} as never);
  vi.mocked(api.track).mockResolvedValue({ points: [], laps: [], bounds: null } as never);
});

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("PlannedSessionDetail", () => {
  it("shows the plan estimates and notes", async () => {
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      global: { stubs: { WorkoutView: true } },
    });
    wrappers.push(wrapper);
    await flushPromises();

    expect(wrapper.text()).toContain("Sweet spot");
    expect(wrapper.text()).toContain("40.0 km");
    expect(wrapper.text()).toContain("1h30");
    expect(wrapper.text()).toContain("80");
    expect(wrapper.find('[aria-label="TSS definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="IF definition"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("Keep it steady.");
    expect(wrapper.get(".notes .prose").html()).toContain("<strong>it</strong>");
    expect(wrapper.findComponent({ name: "WorkoutView" }).exists()).toBe(false);
  });

  it("adds the linked workout experience after completion", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({ ...planned, completed_workout_id: 44 });
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      global: {
        stubs: {
          WorkoutView: {
            name: "WorkoutView",
            props: { hideDescription: { type: Boolean, default: false } },
            template: '<div class="workout-stub" />',
          },
        },
      },
    });
    wrappers.push(wrapper);
    await flushPromises();

    expect(wrapper.text()).toContain("Completed activity");
    expect(wrapper.find(".workout-stub").exists()).toBe(true);
    expect(wrapper.findComponent({ name: "WorkoutView" }).props("hideDescription")).toBe(true);
    expect(wrapper.text()).not.toContain("Edit");
  });

  it("renders the full ordered block layout snapshot and thresholds", async () => {
    vi.mocked(api.plannedWorkout).mockResolvedValue({
      ...planned,
      template_group: "power_interval",
      snapshot_name: "MAP repeats",
      ftp_used: 300,
      map_used: 400,
      snapshot_block_layout: [
        {
          type: "step",
          label: "First",
          end: { kind: "time", duration_s: 300 },
          duration_s: 300,
          power: { basis: "map", value: 0.8 },
          cadence: { target: 100, min: null, max: null },
          resolved_watts: 320,
          pct_ftp: 1.07,
        },
        {
          type: "step",
          label: "Second",
          end: { kind: "time", duration_s: 120 },
          duration_s: 120,
          power: { basis: "watts", value: 250 },
          cadence: null,
          resolved_watts: 250,
          pct_ftp: 0.83,
        },
      ],
    });
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      global: { stubs: { WorkoutView: true } },
    });
    wrappers.push(wrapper);
    await flushPromises();

    expect(wrapper.text()).toContain("Power interval");
    expect(wrapper.text()).toContain("Threshold FTP");
    expect(wrapper.text()).toContain("300 W");
    expect(wrapper.text()).toContain("Threshold MAP");
    expect(wrapper.text()).toContain("80% MAP");
    expect(wrapper.text()).toContain("320 W");
    expect(wrapper.text()).toContain("100 rpm");
    expect(wrapper.findAll(".block-layout li").map((row) => row.text())).toEqual([
      expect.stringContaining("First"),
      expect.stringContaining("Second"),
    ]);
  });

  it("patches an unlinked plan and emits changed", async () => {
    const snapshot = {
      ...planned,
      template_group: "endurance" as const,
      snapshot_block_layout: [
        {
          type: "step" as const,
          label: "Steady",
          end: { kind: "time" as const, duration_s: 3600 },
          duration_s: 3600,
          power: { basis: "ftp" as const, value: 0.65 },
          cadence: null,
          resolved_watts: 195,
          pct_ftp: 0.65,
        },
      ],
    };
    vi.mocked(api.plannedWorkout).mockResolvedValue(snapshot);
    vi.mocked(api.patchPlannedWorkout).mockResolvedValue({ ...snapshot, snapshot_name: "Easy" });
    const wrapper = mount(PlannedSessionDetail, {
      props: { athleteId: "a1", plannedId: 9 },
      attachTo: document.body,
      global: {
        stubs: { WorkoutView: true, teleport: true, transition: false },
      },
    });
    wrappers.push(wrapper);
    await flushPromises();

    await wrapper.get(".edit").trigger("click");
    await flushPromises();

    await wrapper.get('#workout-session-editor-form [aria-label="Edit title"]').trigger("click");
    await wrapper.get('#workout-session-editor-form [aria-label="Title"]').setValue("Easy");
    await wrapper.get("#workout-session-editor-form").trigger("submit");
    await flushPromises();

    expect(api.patchPlannedWorkout).toHaveBeenCalledWith(
      "a1",
      9,
      expect.objectContaining({ name: "Easy", notes: "Keep **it** steady." })
    );
    expect(wrapper.emitted("changed")).toHaveLength(1);
  });
});
