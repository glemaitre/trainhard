import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { PlannedWorkoutPatch, WorkoutTemplate } from "../lib/api";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";

vi.mock("vue-chartjs", () => ({
  Line: {
    name: "Line",
    props: ["data", "options", "plugins"],
    template: '<div class="line-chart-stub" />',
  },
  Bar: {
    name: "Bar",
    props: ["data", "options", "plugins"],
    template: '<div class="bar-chart-stub" />',
  },
}));

function draft(): PlannedWorkoutPatch {
  return {
    name: "Endurance",
    total_duration_s: 3600,
    distance_m: 30000,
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
  };
}

function repeatDraft(): PlannedWorkoutPatch {
  return {
    ...draft(),
    block_layout: {
      nodes: [
        {
          type: "repeat",
          count: 3,
          nodes: [
            {
              type: "step",
              end: { kind: "time", duration_s: 300 },
              power: { basis: "ftp", value: 1.05 },
              cadence: null,
            },
            {
              type: "step",
              end: { kind: "time", duration_s: 180 },
              power: { basis: "ftp", value: 0.55 },
              cadence: null,
            },
          ],
        },
      ],
      duration_behavior: "fill",
      default_power: { basis: "map", value: 0.575 },
    },
  };
}

function repeatWithSiblingDraft(): PlannedWorkoutPatch {
  const value = repeatDraft();
  value.block_layout!.nodes.push(draft().block_layout!.nodes[0]);
  return value;
}

function catalogTemplates(): WorkoutTemplate[] {
  return [
    {
      id: "endurance-id",
      template_id: "endurance-id",
      name: "Long ride",
      group: "endurance",
      category: "Endurance",
      environment: "unspecified",
      description: "",
      default_duration_s: 3600,
      default_distance_m: 30000,
      block_layout: draft().block_layout!,
      archived_at: null,
      created_at: "2026-08-01T00:00:00Z",
      updated_at: "2026-08-01T00:00:00Z",
      segments: [],
      duration_h: 1,
      intensity_factor: 0.7,
      tss: 49,
    },
    {
      id: "vo2-id",
      template_id: "vo2-id",
      name: "VO2 set",
      group: "power_interval",
      category: "Power interval",
      environment: "unspecified",
      description: "",
      default_duration_s: 2400,
      default_distance_m: null,
      block_layout: {
        nodes: [
          {
            type: "step",
            end: { kind: "time", duration_s: 180 },
            power: { basis: "ftp", value: 1.15 },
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
      duration_h: 0.67,
      intensity_factor: 1.05,
      tss: 70,
    },
  ];
}

function factory(value = draft(), overrides: Record<string, unknown> = {}) {
  const wrapper = mount(PlannedWorkoutEditor, {
    props: {
      modelValue: value,
      group: "endurance",
      ftpWatts: 300,
      mapWatts: 400,
      ...overrides,
      "onUpdate:modelValue": async (next: PlannedWorkoutPatch) => {
        await wrapper.setProps({ modelValue: next });
      },
    },
  });
  return wrapper;
}

function barShades(wrapper: ReturnType<typeof factory>): number[] {
  return wrapper
    .findAll(".power-profile:not(.trailer) .power-bar")
    .map((bar) => Number.parseFloat((bar.element as HTMLElement).style.opacity));
}

async function openLayout(wrapper: ReturnType<typeof factory>) {
  const more = wrapper.get('[aria-label="Workout"] .more');
  if (more.get(".text").text() === "See more") await more.trigger("click");
}

async function editBlock(wrapper: ReturnType<typeof factory>, label = "Z2 · Endurance") {
  await openLayout(wrapper);
  await wrapper.get(`[aria-label="Edit ${label}"]`).trigger("click");
}

describe("PlannedWorkoutEditor", () => {
  it("renders the summary and derives the block name from its FTP zone", () => {
    const wrapper = factory();

    const workout = wrapper.get('[aria-label="Workout"]');
    expect(workout.text()).toContain("Endurance");
    expect(workout.get(".title-section h3").text()).toBe("Title");
    expect(workout.get(".title-value").text()).toBe("Endurance");
    expect(workout.get(".title-value").classes()).toContain("title-value");
    expect(getComputedStyle(workout.get(".title-value").element).textDecorationLine).not.toBe(
      "underline"
    );
    expect(workout.get(".ride-type h3").text()).toBe("Ride type");
    expect(workout.get(".ride-type .type-value").text()).toBe("Endurance");
    expect(workout.get(".description-title").text()).toBe("Description");
    expect(workout.get(".description-empty").text()).toBe("No description");

    const summary = wrapper.get('[aria-label="Workout summary"]');
    expect(summary.text()).toContain("Group");
    expect(summary.text()).toContain("1h00");
    expect(summary.text()).toContain("30.0 km");
    expect(summary.text()).toContain("42");
    expect(wrapper.find('[aria-label="Total time"]').exists()).toBe(false);
    expect(wrapper.find(".step-card").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Old manual label");
  });

  it("keeps the block layout collapsed until See more", async () => {
    const wrapper = factory();

    expect(wrapper.get('[aria-label="Workout"] .more .text').text()).toBe("See more");
    expect(wrapper.find(".block-layout").exists()).toBe(false);

    await openLayout(wrapper);
    expect(wrapper.get('[aria-label="Workout"] .more .text').text()).toBe("See less");
    expect(wrapper.get(".block-layout h3").text()).toBe("Block layout");
    expect(wrapper.get(".step-card .title-text").text()).toContain("Z2 · Endurance");
    expect(wrapper.find('[aria-label="Step label"]').exists()).toBe(false);
  });

  it("opens the block layout when the parent reveals it", async () => {
    const wrapper = factory();
    await wrapper.setProps({ revealBlockLayout: true });
    await flushPromises();

    expect(wrapper.get(".block-layout h3").text()).toBe("Block layout");
  });

  it("opens the title and the summary metrics with one edit button", async () => {
    const wrapper = factory();

    expect(wrapper.findAll('[aria-label="Edit"]')).toHaveLength(1);
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find('[aria-label="Title"]').exists()).toBe(true);
    expect(wrapper.find(".summary-fields").exists()).toBe(true);
    await wrapper.get('[aria-label="Title"]').setValue("Tuesday endurance");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");

    expect(wrapper.props("modelValue").name).toBe("Tuesday endurance");
    expect(wrapper.get('[aria-label="Workout"]').text()).toContain("Tuesday endurance");
  });

  it("edits the title independently from the read-only ride type", async () => {
    const wrapper = factory();
    await wrapper.setProps({ rideType: "Long ride" });

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.get('[aria-label="Title"]').element).toBeTruthy();
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Long ride");
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Endurance");
    await wrapper.get('[aria-label="Title"]').setValue("Sunday endurance");

    expect(wrapper.props("modelValue").name).toBe("Sunday endurance");
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Long ride");
    expect(wrapper.find('[aria-label="Description"]').exists()).toBe(true);
    expect(wrapper.find(".summary-fields").exists()).toBe(true);
  });

  it("picks a catalog session while editing ride type", async () => {
    const wrapper = factory({ ...draft(), name: "Sunday title" });
    await wrapper.setProps({
      titleInCard: false,
      templates: catalogTemplates(),
      templateId: "endurance-id",
    });

    expect(wrapper.find(".title-section").exists()).toBe(false);
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Long ride");
    expect(wrapper.get(".ride-type .type-value").text()).toContain("Endurance");
    expect(wrapper.get(".ride-type .type-value").text()).not.toContain("Sunday title");

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find(".picker-list").exists()).toBe(true);
    await wrapper.get('[aria-label="Power interval"]').trigger("click");
    await wrapper.get(".template").trigger("click");
    expect(wrapper.emitted("update:templateId")?.at(-1)).toEqual(["vo2-id"]);
  });

  it("leaves the title to the host and reports the editing state", async () => {
    const wrapper = factory();
    await wrapper.setProps({ titleInCard: false });

    expect(wrapper.find(".title-section").exists()).toBe(false);
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find('[aria-label="Title"]').exists()).toBe(false);
    expect(wrapper.find(".summary-fields").exists()).toBe(true);
    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    expect(wrapper.emitted("update:editing")).toEqual([[false], [true], [false]]);
  });

  it("edits time and distance after switching the summary to edit mode", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find(".summary-fields .caption .fa-clock").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-route").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-bolt").exists()).toBe(true);
    expect(wrapper.find(".summary-fields .caption .fa-layer-group").exists()).toBe(true);
    await wrapper.get('[aria-label="Total time minutes"]').setValue("15");
    await wrapper.get('[aria-label="Distance in kilometres"]').setValue("42");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");

    expect(wrapper.props("modelValue")).toMatchObject({
      total_duration_s: 4500,
      distance_m: 42000,
    });
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("1h15");
    expect(wrapper.find('[aria-label="Total time"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Step duration hours"]').exists()).toBe(false);
  });

  it("opens every block's fields with the summary editor", async () => {
    const wrapper = factory();
    await openLayout(wrapper);

    expect(wrapper.find('[aria-label="Step duration hours"]').exists()).toBe(false);

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.get('[aria-label="Step duration hours"]').element).toBeTruthy();
    expect(wrapper.get(".block-fields").text()).toContain("Power");
    expect(wrapper.find('[aria-label="Done editing Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit Z2 · Endurance"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove Z2 · Endurance"]').element).toBeTruthy();

    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    expect(wrapper.find('[aria-label="Step duration hours"]').exists()).toBe(false);
    expect(wrapper.find(".recap").exists()).toBe(true);
  });

  it("edits the markdown description", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Description"]').setValue("Hold **Z2** on the climbs.");
    await wrapper.get('[aria-label="Done editing"]').trigger("click");

    expect(wrapper.get('[aria-label="Workout"] .description-title').text()).toBe("Description");
    expect(wrapper.props("modelValue").notes).toBe("Hold **Z2** on the climbs.");
    expect(wrapper.get('[aria-label="Workout"] .prose').html()).toContain("<strong>Z2</strong>");
  });

  it("shows Untitled in the title field when the name is empty", async () => {
    const wrapper = factory({ ...draft(), name: "" });

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.get('[aria-label="Title"]').attributes("placeholder")).toBe("Untitled");
    expect((wrapper.get('[aria-label="Title"]').element as HTMLInputElement).value).toBe("");
  });

  it("caps the summary distance at 9999.9 km", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    const distance = wrapper.get('[aria-label="Distance in kilometres"]');
    await distance.setValue("12345");
    await distance.trigger("blur");

    expect((distance.element as HTMLInputElement).value).toBe("9999.9");
    expect(wrapper.props("modelValue").distance_m).toBe(9999900);
  });

  it("edits a step duration with hour, minute, and second precision", async () => {
    const wrapper = factory();

    await editBlock(wrapper);
    await wrapper.get('[aria-label="Step duration hours"]').setValue("00");
    await wrapper.get('[aria-label="Step duration minutes"]').setValue("12");
    await wrapper.get('[aria-label="Step duration seconds"]').setValue("34");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.end).toEqual({ kind: "time", duration_s: 754 });
  });

  it("emits an updated group from the summary editor", async () => {
    const wrapper = factory();

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    await wrapper.get('[aria-label="Group: Endurance"]').trigger("click");
    await wrapper
      .findAll(".option")
      .find((option) => option.text() === "Sprint")!
      .trigger("click");

    expect(wrapper.emitted("update:group")?.at(-1)).toEqual(["sprint"]);
  });

  it("edits the measurable default power from the summary", async () => {
    const wrapper = factory();

    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("Default power");
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("57.5% MAP");
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("IF");
    expect(wrapper.find('[aria-label="TSS definition"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="IF definition"]').exists()).toBe(true);

    await wrapper.get('[aria-label="Edit"]').trigger("click");
    const cells = wrapper.findAll(".summary-fields > *");
    expect(cells.map((cell) => cell.get(".caption").text())).toEqual([
      "Time",
      "Distance",
      "TSS",
      "IF",
      "Group",
      "Default power",
    ]);
    expect(cells.at(-1)!.classes()).toContain("field");

    const basis = wrapper.get('[aria-label="Default power basis"]');
    expect(basis.text()).toContain("MAP");
    await basis.trigger("click");
    const options = wrapper.findAll(".option").map((option) => option.text());
    expect(options).not.toContain("Free");
    expect(wrapper.find('[aria-label="Repeat the recipe"]').exists()).toBe(false);
    await wrapper
      .findAll(".option")
      .find((option) => option.text() === "% FTP")!
      .trigger("click");
    expect(wrapper.props("modelValue").block_layout!.default_power).toMatchObject({
      basis: "ftp",
      value: 0.575,
    });
  });

  it("round-trips default power through W/kg without changing it on a unit switch", async () => {
    const value = draft();
    value.block_layout!.default_power = { basis: "watts", value: 200 };
    const wrapper = factory(value, { perKg: true, weightKg: 72.4 });
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    const input = wrapper.get('[aria-label="Default power value"]');

    await input.setValue("3.50");
    expect(wrapper.props("modelValue").block_layout!.default_power).toEqual({
      basis: "watts",
      value: 253.4,
    });
    expect((input.element as HTMLInputElement).value).toBe("3.50");

    const emissions = wrapper.emitted("update:modelValue")?.length ?? 0;
    await wrapper.setProps({ perKg: false });
    expect((input.element as HTMLInputElement).value).toBe("253");
    expect(wrapper.props("modelValue").block_layout!.default_power).toEqual({
      basis: "watts",
      value: 253.4,
    });
    expect(wrapper.emitted("update:modelValue")?.length).toBe(emissions);
  });

  it("edits a MAP power target inline and retitles the block from its zone", async () => {
    const wrapper = factory();

    await editBlock(wrapper);
    await wrapper.get('[aria-label="Power basis"]').trigger("click");
    await wrapper
      .findAll(".option")
      .find((option) => option.text() === "% MAP")!
      .trigger("click");
    await wrapper.get('[aria-label="Power value"]').setValue("80");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.power).toEqual({
      basis: "map",
      value: 0.8,
    });
    expect(wrapper.get(".step-card .title-text").text()).toContain("I4 · Threshold");
  });

  it("adds one optional exact cadence target", async () => {
    const wrapper = factory();

    await editBlock(wrapper);
    expect(wrapper.find(".block-fields select").exists()).toBe(false);
    const cadence = wrapper.get('[aria-label="Cadence"]');
    expect(cadence.attributes("maxlength")).toBe("3");
    expect(cadence.attributes("size")).toBe("3");
    expect(wrapper.get(".step-card .input-unit").text()).toContain("rpm");
    await cadence.setValue("95");

    const step = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(step.type === "step" && step.cadence).toEqual({
      target: 95,
      min: null,
      max: null,
    });
    expect(step.type === "step" && step.hr).toBeNull();
  });

  it("edits the repeated block from its title actions", async () => {
    const wrapper = factory(repeatDraft());
    await openLayout(wrapper);

    expect(wrapper.get('[aria-label="Repeated block"] .repeat-count').text()).toBe("3 times");
    expect(wrapper.find('[aria-label="Repeat count"]').exists()).toBe(false);
    expect(wrapper.findAll(".repeat-steps [aria-label^='Edit ']")).toHaveLength(0);

    await wrapper.get('[aria-label="Edit repeated block"]').trigger("click");

    const count = wrapper.get('[aria-label="Repeated block"] .actions [aria-label="Repeat count"]');
    await count.setValue("5");

    const node = wrapper.props("modelValue").block_layout!.nodes[0];
    expect(node.type === "repeat" && node.count).toBe(5);
    expect(wrapper.findAll(".repeat-steps .step-card")).toHaveLength(2);
    expect(wrapper.findAll(".repeat-steps .block-fields")).toHaveLength(2);

    expect(wrapper.find('[aria-label="Edit repeated block"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove repeated block"]').element).toBeTruthy();
    await wrapper.get('[aria-label="Done editing repeated block"]').trigger("click");
    expect(wrapper.findAll(".repeat-steps .recap")).toHaveLength(2);
    expect(wrapper.get('[aria-label="Edit repeated block"]').element).toBeTruthy();
  });

  it("opens repeated blocks from the summary editor", async () => {
    const wrapper = factory(repeatDraft());
    await openLayout(wrapper);

    await wrapper.get('[aria-label="Edit"]').trigger("click");

    expect(wrapper.get('[aria-label="Repeat count"]').element).toBeTruthy();
    expect(wrapper.findAll(".repeat-steps .block-fields")).toHaveLength(2);
    expect(wrapper.find('[aria-label="Done editing repeated block"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit repeated block"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Remove repeated block"]').element).toBeTruthy();

    await wrapper.get('[aria-label="Done editing"]').trigger("click");
    expect(wrapper.find('[aria-label="Repeat count"]').exists()).toBe(false);
    expect(wrapper.findAll(".repeat-steps .recap")).toHaveLength(2);
  });

  it("removes only the whole repeated block", async () => {
    const wrapper = factory(repeatWithSiblingDraft());
    await openLayout(wrapper);

    expect(wrapper.findAll(".repeat-steps [aria-label^='Remove ']")).toHaveLength(0);
    await wrapper.get('[aria-label="Remove repeated block"]').trigger("click");
    expect(wrapper.props("modelValue").block_layout!.nodes).toHaveLength(2);

    await new DOMWrapper(document.body.querySelector(".confirm-dialog .confirm")!).trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(1);
    expect(nodes[0].type).toBe("step");
  });

  it("allows removing the last remaining top-level block", async () => {
    const wrapper = factory();
    await openLayout(wrapper);

    await wrapper.get('[aria-label="Remove Z2 · Endurance"]').trigger("click");
    await new DOMWrapper(document.body.querySelector(".confirm-dialog .confirm")!).trigger("click");

    expect(wrapper.props("modelValue").block_layout!.nodes).toEqual([]);
  });

  it("adds a block or a repeat from the plus menu", async () => {
    const wrapper = factory();
    await openLayout(wrapper);

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper
      .findAll(".add-option")
      .find((option) => option.text() === "Single block")!
      .trigger("click");

    expect(wrapper.props("modelValue").block_layout!.nodes).toHaveLength(2);
    expect(wrapper.props("modelValue").block_layout!.nodes[1]).toMatchObject({
      type: "step",
      power: { basis: "ftp", value: 0.65 },
    });

    await wrapper.get('[aria-label="Add block"]').trigger("click");
    await wrapper
      .findAll(".add-option")
      .find((option) => option.text() === "Repeated block")!
      .trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(3);
    expect(nodes[2]).toMatchObject({ type: "repeat", count: 4 });
    expect(nodes[2].type === "repeat" && nodes[2].nodes).toHaveLength(2);
  });

  it("converts a single block to a repeated block in place", async () => {
    const wrapper = factory();
    await openLayout(wrapper);

    await wrapper.get('[aria-label="Convert Z2 · Endurance to repeated block"]').trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(1);
    expect(nodes[0]).toMatchObject({
      type: "repeat",
      count: 4,
      nodes: [
        {
          type: "step",
          end: { kind: "time", duration_s: 3600 },
          power: { basis: "ftp", value: 0.65 },
        },
        {
          type: "step",
          end: { kind: "time", duration_s: 180 },
          power: { basis: "ftp", value: 0.65 },
        },
      ],
    });
    expect(wrapper.find('[aria-label="Repeated block"]').exists()).toBe(true);
  });

  it("converts a repeated block to its first inner step", async () => {
    const wrapper = factory(repeatDraft());
    await openLayout(wrapper);

    await wrapper.get('[aria-label="Convert repeated block to single block"]').trigger("click");

    const nodes = wrapper.props("modelValue").block_layout!.nodes;
    expect(nodes).toHaveLength(1);
    expect(nodes[0]).toMatchObject({
      type: "step",
      end: { kind: "time", duration_s: 300 },
      power: { basis: "ftp", value: 1.05 },
    });
    expect(wrapper.find('[aria-label="Repeated block"]').exists()).toBe(false);
    expect(wrapper.get(".step-card .title-text").text()).toContain("Z4 · Threshold");
  });

  it("round-trips a single block through a repeated block", async () => {
    const wrapper = factory();
    await openLayout(wrapper);
    const original = JSON.parse(JSON.stringify(wrapper.props("modelValue").block_layout!.nodes[0]));

    await wrapper.get('[aria-label="Convert Z2 · Endurance to repeated block"]').trigger("click");
    await wrapper.get('[aria-label="Convert repeated block to single block"]').trigger("click");

    expect(wrapper.props("modelValue").block_layout!.nodes).toEqual([original]);
    expect(wrapper.find('[aria-label="Repeated block"]').exists()).toBe(false);
  });

  it("draws one group-coloured profile per top-level block, with repeats unrolled", async () => {
    const wrapper = factory(repeatWithSiblingDraft());
    await openLayout(wrapper);

    const profiles = wrapper.findAll(".power-profile:not(.trailer)");
    expect(profiles).toHaveLength(2);
    // The 3× repeat replays its two inner steps three times.
    expect(profiles[0].findAll(".power-bar")).toHaveLength(6);
    expect(profiles[1].findAll(".power-bar")).toHaveLength(1);
    expect(wrapper.findAll(".repeat-steps .power-bar")).toHaveLength(0);
    expect(wrapper.find(".power-profile.trailer").exists()).toBe(true);

    const bars = wrapper.findAll(".power-profile:not(.trailer) .power-bar");
    expect(bars[0].attributes("style")).toContain("var(--workout-group-endurance)");
    // Segment height follows the step durations, 300 s of work then 180 s of
    // recovery.
    expect(bars.map((bar) => (bar.element as HTMLElement).style.flexGrow)).toEqual([
      "300",
      "180",
      "300",
      "180",
      "300",
      "180",
      "3600",
    ]);

    // Work at 105% FTP, recovery at 55%, the sibling step at 65%, all shaded
    // against the 40–120% window.
    const [work, recover] = barShades(wrapper);
    expect(work).toBeCloseTo(0.859, 2);
    expect(recover).toBeCloseTo(0.391, 2);
    expect(barShades(wrapper).at(-1)).toBeCloseTo(0.484, 2);
  });

  it("removes a legacy free block in favor of default power", () => {
    const value = draft();
    value.block_layout!.nodes = [
      {
        type: "step",
        end: { kind: "time", duration_s: 3600 },
        power: { basis: "free", value: null },
        cadence: null,
      },
    ];
    const wrapper = factory(value);

    expect(wrapper.find(".power-bar").exists()).toBe(false);
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("57.5% MAP");
  });

  it("shows completed ride stats and map instead of plan estimates", async () => {
    const wrapper = factory();
    await wrapper.setProps({
      titleInCard: false,
      completedStats: {
        distance_m: 30000,
        elapsed_s: 3600,
        elevation_m: 280,
        tss: 72,
        intensity: 0.78,
        avg_power: 200,
        max_power: 400,
        np: 210,
        avg_hr: 140,
        max_hr: 170,
        avg_cadence: 85,
        calories: 680,
        energy_kj: 650,
      },
      completedTrack: {
        points: [
          {
            t: 0,
            d: null,
            lat: null,
            lng: null,
            alt: null,
            speed: null,
            power: 180,
            hr: null,
            cadence: null,
            temp: null,
          },
          {
            t: 120,
            d: null,
            lat: null,
            lng: null,
            alt: null,
            speed: null,
            power: 220,
            hr: null,
            cadence: null,
            temp: null,
          },
        ],
        laps: [],
        has_gps: false,
        bounds: null,
        available_metrics: ["power"],
      },
    });

    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("30.00 km");
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("Moving Time");
    expect(wrapper.find(".summary-stats").exists()).toBe(false);
    await wrapper.get('[aria-label="Edit"]').trigger("click");
    expect(wrapper.find(".summary-fields").exists()).toBe(false);
    await openLayout(wrapper);
    expect(wrapper.text()).toContain("Map");
    expect(wrapper.text()).toContain("No GPS data for this activity.");
    const blockEditor = wrapper.getComponent({ name: "BlockLayoutEditor" });
    expect(blockEditor.props("measurementDuration")).toBe(120);
    expect(blockEditor.props("measurementMetrics")).toEqual(["power"]);
    await wrapper.get('[aria-label="Add block"]').trigger("click");
    expect(wrapper.findAll(".add-option").map((option) => option.text())).toContain(
      "From measurement"
    );
  });

  it("hides section editors when read-only", () => {
    const wrapper = mount(PlannedWorkoutEditor, {
      props: {
        modelValue: draft(),
        group: "endurance",
        ftpWatts: 300,
        mapWatts: 400,
        readOnly: true,
        revealBlockLayout: true,
      },
    });

    expect(wrapper.find('[aria-label="Edit"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Add block"]').exists()).toBe(false);
    expect(wrapper.get('[aria-label="Workout"]').text()).toContain("Endurance");
  });
});
