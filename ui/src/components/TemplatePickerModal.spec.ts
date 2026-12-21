import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
import { timeStep } from "../lib/blockLayout";
import type { PlannedRoute } from "../lib/plannedRoute";
import PlannedRouteCard from "./PlannedRouteCard.vue";
import PlannedWorkoutEditor from "./PlannedWorkoutEditor.vue";
import TemplatePickerModal from "./TemplatePickerModal.vue";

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
          end: { kind: "time", duration_s: 300 },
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

const templates = [
  template("endurance", "Long ride"),
  template("sprint", "Sprints"),
  template("power_interval", "VO2 set"),
  template("cadence_force", "High cadence"),
];

const plannedRoute: PlannedRoute = {
  version: 1,
  waypoints: [
    { lat: 46, lng: 7 },
    { lat: 46.1, lng: 7.1 },
  ],
  points: [
    { lat: 46, lng: 7, distance_m: 0, elevation_m: 500 },
    { lat: 46.1, lng: 7.1, distance_m: 15000, elevation_m: 550 },
  ],
  distance_m: 15000,
  ascent_m: 50,
  descent_m: 0,
};

const wrappers: ReturnType<typeof mount>[] = [];

async function mountPicker() {
  const createPlanned = vi.fn().mockResolvedValue(undefined);
  const loadTemplates = vi.fn().mockResolvedValue(templates);
  const wrapper = mount(TemplatePickerModal, {
    props: { open: true, day: "2026-08-24", loadTemplates, createPlanned },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  await flushPromises();
  return { wrapper, createPlanned, loadTemplates };
}

function dayLabel(): string {
  return document.body.querySelector(".drawer-title .date-trigger")!.textContent!.trim();
}

async function pickDay(value: string) {
  const field = new DOMWrapper(
    document.body.querySelector<HTMLInputElement>(".drawer-title .date-field")!
  );
  await field.setValue(value);
  await field.trigger("change");
}

async function openGroup(label: string) {
  const trigger = [
    ...document.body.querySelectorAll<HTMLButtonElement>(".picker-list .group-trigger"),
  ].find((button) => button.getAttribute("aria-label") === label)!;
  await new DOMWrapper(trigger).trigger("click");
  await flushPromises();
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("TemplatePickerModal", () => {
  it("offers one dropdown button per group listing its workout templates", async () => {
    await mountPicker();

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Add workout, Mon, Aug 24, 2026"
    );
    expect(document.body.querySelector(".drawer-title h2")?.textContent).toBe("Add workout");
    expect(dayLabel()).toBe("Mon, Aug 24, 2026");
    const triggers = [
      ...document.body.querySelectorAll<HTMLButtonElement>(".picker-list .group-trigger"),
    ];
    expect(triggers.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Endurance",
      "Power interval",
      "Cadence / Force",
      "Sprint",
    ]);
    expect(document.body.querySelector(".template-section .hint")?.textContent).toContain(
      "Choose a template to prefill this workout"
    );
    expect(document.body.textContent).not.toContain("Long ride");

    await openGroup("Endurance");
    const options = [...document.body.querySelectorAll<HTMLButtonElement>(".template")];
    expect(options).toHaveLength(1);
    expect(options[0].textContent).toContain("Long ride");
    expect(options[0].textContent).toContain("60 min · 81 TSS · 0.90 IF");
  });

  it("leaves closing to the drawer arrows and keeps a plus CTA", async () => {
    await mountPicker();

    const toolbar = document.body.querySelector(".controls")!;
    expect(toolbar.textContent).not.toContain("Cancel");
    expect(toolbar.querySelector('[aria-label="Close"]')).not.toBeNull();

    const cta = document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')!;
    expect(cta.getAttribute("aria-label")).toBe("Add to calendar");
    expect(cta.querySelector("i")?.className).toBe("fa-solid fa-plus");
  });

  it("stays mounted while closed so the drawer can animate out and back in", async () => {
    const { wrapper, loadTemplates } = await mountPicker();
    await openGroup("Endurance");
    document.body.querySelector<HTMLButtonElement>(".template")?.click();
    await flushPromises();
    expect(document.body.querySelector(".group-trigger.active")?.textContent).toContain(
      "Long ride"
    );

    document.body.querySelector<HTMLButtonElement>('[aria-label="Close"]')?.click();
    await flushPromises();
    expect(wrapper.emitted("cancel")).toHaveLength(1);

    await wrapper.setProps({ open: false, day: null });
    await wrapper.setProps({ open: true, day: "2026-08-25" });
    await flushPromises();

    expect(dayLabel()).toBe("Tue, Aug 25, 2026");
    expect(document.body.querySelector(".group-trigger.active")).toBeNull();
    expect(loadTemplates).toHaveBeenCalledTimes(2);
  });

  it("moves the selected calendar day with Notion-style arrows", async () => {
    const { createPlanned } = await mountPicker();

    await new DOMWrapper(
      document.body.querySelector<HTMLButtonElement>('[aria-label="Previous day"]')!
    ).trigger("click");
    expect(dayLabel()).toBe("Sun, Aug 23, 2026");

    const next = new DOMWrapper(
      document.body.querySelector<HTMLButtonElement>('[aria-label="Next day"]')!
    );
    await next.trigger("click");
    await next.trigger("click");
    expect(dayLabel()).toBe("Tue, Aug 25, 2026");

    await openGroup("Endurance");
    document.body.querySelector<HTMLButtonElement>(".template")?.click();
    await flushPromises();
    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();
    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({ planned_day: "2026-08-25" })
    );
  });

  it("changes the selected day from the header calendar", async () => {
    const { wrapper, createPlanned } = await mountPicker();

    await pickDay("2026-09-01");
    expect(dayLabel()).toBe("Tue, Sep 1, 2026");

    const editor = wrapper.getComponent(PlannedWorkoutEditor);
    editor.vm.$emit("update:modelValue", {
      ...editor.props("modelValue"),
      name: "Tuesday ride",
    });
    await flushPromises();
    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({ planned_day: "2026-09-01", name: "Tuesday ride" })
    );
  });

  it("starts with an empty form and creates a session without a template", async () => {
    const { wrapper, createPlanned } = await mountPicker();

    const workout = document.body.querySelector('[aria-label="Workout"]')!;
    const summary = document.body.querySelector('[aria-label="Workout summary"]')!;
    expect(workout.textContent).toContain("Untitled");
    expect(workout.querySelector(".title-section")?.textContent).toContain("Untitled");
    const idleTitle = workout.querySelector(".title-value") as HTMLElement;
    expect(getComputedStyle(idleTitle).textDecorationLine).not.toBe("underline");
    expect(workout.querySelector(".ride-type .picker-list")).toBeNull();
    expect(workout.querySelector(".ride-type")?.textContent).toContain("Endurance");
    expect(document.body.querySelector('[aria-label="Done editing route"]')).not.toBeNull();
    expect(summary.textContent).toContain("Endurance");
    expect(summary.textContent).toContain("1h00");
    expect(summary.querySelector(".block-layout")).toBeNull();
    expect(document.body.querySelector('[aria-label="Workout"] .more .text')?.textContent).toBe(
      "See more"
    );
    expect(
      document.body.querySelector<HTMLButtonElement>('[data-testid="clear-template"]')?.disabled
    ).toBe(true);

    document.body.querySelector<HTMLButtonElement>('[aria-label="Edit"]')?.click();
    await flushPromises();

    await new DOMWrapper(
      document.body.querySelector<HTMLButtonElement>('[aria-label="Group: Endurance"]')!
    ).trigger("click");
    [...document.body.querySelectorAll<HTMLButtonElement>(".menu-select .option")]
      .find((button) => button.textContent?.includes("Sprint"))
      ?.click();
    await flushPromises();
    expect(workout.querySelector(".ride-type")?.textContent).toContain("Sprint");
    await new DOMWrapper(document.body.querySelector('[aria-label="Title"]')!).setValue(
      "Solo ride"
    );
    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", plannedRoute);
    await flushPromises();

    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({
        planned_day: "2026-08-24",
        group: "sprint",
        name: "Solo ride",
        notes: "- **Default power** — 57.5% MAP",
        planned_route: plannedRoute,
        distance_m: 15000,
        block_layout: expect.objectContaining({
          nodes: [],
          default_power: { basis: "map", value: 0.575 },
        }),
      })
    );
    expect(createPlanned.mock.calls[0][0]).not.toHaveProperty("template_id");
  });

  it("restores the template distance when the drawn route is cleared", async () => {
    const { wrapper, createPlanned } = await mountPicker();
    await openGroup("Endurance");
    [...document.body.querySelectorAll<HTMLButtonElement>(".template")]
      .find((button) => button.textContent?.includes("Long ride"))
      ?.click();
    await flushPromises();

    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", plannedRoute);
    await flushPromises();
    wrapper.findComponent(PlannedRouteCard).vm.$emit("update:modelValue", null);
    await flushPromises();

    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({
        template_id: "endurance-id",
        planned_route: null,
        distance_m: 30000,
      })
    );
  });

  it("creates from the template with instance overrides", async () => {
    const { createPlanned } = await mountPicker();
    await openGroup("Power interval");
    [...document.body.querySelectorAll<HTMLButtonElement>(".template")]
      .find((button) => button.textContent?.includes("VO2 set"))
      ?.click();
    await flushPromises();

    expect(
      [...document.body.querySelectorAll<HTMLButtonElement>(".group-trigger")].find(
        (button) => button.getAttribute("aria-label") === "Power interval"
      )?.textContent
    ).toContain("VO2 set");
    expect(document.body.querySelector(".ride-type")?.textContent).toContain("VO2 set");
    expect(document.body.querySelector(".ride-type")?.textContent).toContain("Power interval");
    expect(document.body.querySelector(".block-layout h3")?.textContent).toBe("Block layout");
    expect(document.body.querySelector('[aria-label="Workout"] .more .text')?.textContent).toBe(
      "See less"
    );

    document.body.querySelector<HTMLButtonElement>('[aria-label="Edit"]')?.click();
    await flushPromises();
    await new DOMWrapper(document.body.querySelector('[aria-label="Title"]')!).setValue(
      "Tuesday VO2"
    );
    expect(document.body.querySelector(".ride-type")?.textContent).toContain("VO2 set");
    await new DOMWrapper(
      document.body.querySelector('[aria-label="Total time minutes"]')!
    ).setValue("15");
    await new DOMWrapper(
      document.body.querySelector('[aria-label="Distance in kilometres"]')!
    ).setValue("42");

    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({
        planned_day: "2026-08-24",
        template_id: "power_interval-id",
        name: "Tuesday VO2",
        total_duration_s: 4500,
        distance_m: 42000,
        notes: "- **Z3 · Tempo** — 5m; power 90% FTP\n- **Default power** — 57.5% MAP",
        block_layout: expect.objectContaining({
          nodes: [expect.objectContaining({ power: { basis: "ftp", value: 0.9 } })],
        }),
      })
    );
  });

  it("regenerates a from-scratch description until it is customized", async () => {
    const { wrapper } = await mountPicker();
    const editor = wrapper.getComponent(PlannedWorkoutEditor);
    expect(editor.props("modelValue").notes).toBe("- **Default power** — 57.5% MAP");

    editor.vm.$emit("update:modelValue", {
      ...editor.props("modelValue"),
      block_layout: {
        ...editor.props("modelValue").block_layout!,
        nodes: [timeStep(600, "ftp", 0.8)],
      },
    });
    await flushPromises();
    expect(editor.props("modelValue").notes).toContain("- **Z3 · Tempo** — 10m; power 80% FTP");

    editor.vm.$emit("update:modelValue", {
      ...editor.props("modelValue"),
      notes: "Custom instructions",
    });
    await flushPromises();
    editor.vm.$emit("update:modelValue", {
      ...editor.props("modelValue"),
      block_layout: {
        ...editor.props("modelValue").block_layout!,
        nodes: [timeStep(300, "ftp", 1)],
      },
    });
    await flushPromises();
    expect(editor.props("modelValue").notes).toBe("Custom instructions");
  });

  it("clears the selected template and blocks back to the empty drawer", async () => {
    await mountPicker();
    await openGroup("Endurance");
    document.body.querySelector<HTMLButtonElement>(".template")?.click();
    await flushPromises();

    const clear = document.body.querySelector<HTMLButtonElement>('[data-testid="clear-template"]')!;
    expect(clear.disabled).toBe(false);
    expect(document.body.querySelector(".group-trigger.active")?.textContent).toContain(
      "Long ride"
    );
    expect(document.body.querySelector(".block-layout h3")?.textContent).toBe("Block layout");

    clear.click();
    await flushPromises();

    expect(document.body.querySelector(".group-trigger.active")).toBeNull();
    expect(document.body.querySelector('[aria-label="Workout"]')?.textContent).toContain(
      "Untitled"
    );
    expect(document.body.querySelector('[aria-label="Workout summary"]')?.textContent).toContain(
      "Endurance"
    );
    expect(document.body.querySelector('[aria-label="Workout summary"] .block-layout')).toBeNull();
    expect(document.body.querySelector('[aria-label="Workout"] .more .text')?.textContent).toBe(
      "See more"
    );
    expect(clear.disabled).toBe(true);
  });

  it("opens a custom draft from a prefill without binding a template", async () => {
    const createPlanned = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(TemplatePickerModal, {
      props: {
        open: true,
        day: "2026-08-24",
        loadTemplates: vi.fn().mockResolvedValue(templates),
        createPlanned,
        prefill: {
          group: "power_interval",
          patch: {
            name: "Sweet spot",
            total_duration_s: 5400,
            distance_m: 40000,
            block_layout: {
              nodes: [timeStep(1200, "ftp", 0.88)],
              duration_behavior: "fill",
              default_power: { basis: "map", value: 0.575 },
            },
            notes: "Keep cadence high",
          },
        },
      },
      attachTo: document.body,
    });
    wrappers.push(wrapper);
    await flushPromises();

    const workout = document.body.querySelector('[aria-label="Workout"]')!;
    expect(workout.textContent).toContain("Sweet spot");
    expect(workout.querySelector(".ride-type")?.textContent).toContain("Power interval");
    expect(document.body.querySelector('[aria-label="Workout summary"]')?.textContent).toContain(
      "1h30"
    );
    expect(document.body.querySelector(".group-trigger.active")).toBeNull();
    expect(document.body.querySelector(".block-layout h3")?.textContent).toBe("Block layout");

    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();

    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({
        planned_day: "2026-08-24",
        group: "power_interval",
        name: "Sweet spot",
        total_duration_s: 5400,
        distance_m: 40000,
        notes: "Keep cadence high",
      })
    );
    expect(createPlanned.mock.calls[0][0]).not.toHaveProperty("template_id");
  });
});
