import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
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
    prescription: {
      nodes: [
        {
          type: "step",
          label: "Work",
          end: { kind: "time", duration_s: 300 },
          power: { basis: "ftp", value: 0.9 },
          cadence: null,
        },
      ],
      duration_behavior: "fill",
      remaining_target: { basis: "free", value: null },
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

const wrappers: ReturnType<typeof mount>[] = [];

async function mountPicker() {
  const createPlanned = vi.fn().mockResolvedValue(undefined);
  const wrapper = mount(TemplatePickerModal, {
    props: {
      day: "2026-08-24",
      loadTemplates: vi.fn().mockResolvedValue(templates),
      createPlanned,
    },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  await flushPromises();
  return { wrapper, createPlanned };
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
  it("offers one dropdown button per group listing its workout sessions", async () => {
    await mountPicker();

    expect(document.body.querySelector('[role="dialog"]')?.getAttribute("aria-label")).toBe(
      "Mon, Aug 24, 2026"
    );
    const triggers = [
      ...document.body.querySelectorAll<HTMLButtonElement>(".picker-list .group-trigger"),
    ];
    expect(triggers.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Endurance",
      "Sprint",
      "Power interval",
      "Cadence / Force",
    ]);
    expect(document.body.textContent).not.toContain("Long ride");

    await openGroup("Endurance");
    const options = [...document.body.querySelectorAll<HTMLButtonElement>(".template")];
    expect(options).toHaveLength(1);
    expect(options[0].textContent).toContain("Long ride");
    expect(options[0].textContent).toContain("60 min · 81 TSS");
  });

  it("moves the selected calendar day with Notion-style arrows", async () => {
    const { createPlanned } = await mountPicker();

    await new DOMWrapper(
      document.body.querySelector<HTMLButtonElement>('[aria-label="Previous day"]')!
    ).trigger("click");
    expect(document.body.querySelector(".drawer-title h2")?.textContent).toBe("Sun, Aug 23, 2026");

    const next = new DOMWrapper(
      document.body.querySelector<HTMLButtonElement>('[aria-label="Next day"]')!
    );
    await next.trigger("click");
    await next.trigger("click");
    expect(document.body.querySelector(".drawer-title h2")?.textContent).toBe("Tue, Aug 25, 2026");

    await openGroup("Endurance");
    document.body.querySelector<HTMLButtonElement>(".template")?.click();
    await flushPromises();
    document.body.querySelector<HTMLButtonElement>('[data-testid="add-to-calendar"]')?.click();
    await flushPromises();
    expect(createPlanned).toHaveBeenCalledWith(
      expect.objectContaining({ planned_day: "2026-08-25" })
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

    await new DOMWrapper(document.body.querySelector("input[required]")!).setValue("Tuesday VO2");
    await new DOMWrapper(
      document.body.querySelector('[aria-label="Total time in minutes"]')!
    ).setValue("75");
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
        notes: null,
        prescription: expect.objectContaining({
          nodes: [expect.objectContaining({ label: "Z3 · Tempo" })],
        }),
      })
    );
  });
});
