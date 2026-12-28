import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import CalendarEntry from "./CalendarEntry.vue";

function mountEntry(props: InstanceType<typeof CalendarEntry>["$props"]) {
  return mount(CalendarEntry, { props, attachTo: document.body });
}

async function openActions(wrapper: ReturnType<typeof mountEntry>) {
  await wrapper.get('[aria-label="More actions"]').trigger("click");
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("CalendarEntry", () => {
  it("shows title, distance, duration and TSS on a planned session", () => {
    const wrapper = mountEntry({
      kind: "planned",
      label: "Endurance 2h",
      distanceM: 60000,
      durationH: 2,
      tss: 80,
    });

    expect(wrapper.get(".entry").classes()).toContain("planned");
    expect(wrapper.get(".title").text()).toBe("Endurance 2h");
    expect(wrapper.get(".stats").text()).toContain("60");
    expect(wrapper.get(".stats").text()).toContain("2h00");
    expect(wrapper.get(".stats").text()).toContain("80");
    expect(wrapper.find(".fa-route").exists()).toBe(true);
    expect(wrapper.find(".fa-clock").exists()).toBe(true);
    expect(wrapper.find(".fa-bolt").exists()).toBe(true);
    expect(wrapper.get('[aria-label="Planned, not ridden yet"]').classes()).toContain(
      "fa-calendar-day"
    );
  });

  it("keeps the full name in a tooltip when the title is truncated", async () => {
    const label = "Over-unders 4x8min at 105 percent of threshold";
    const wrapper = mountEntry({ kind: "planned", label });

    await wrapper.get(".title-tooltip").trigger("mouseenter");

    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(label);
    expect(wrapper.get(".title").attributes("aria-describedby")).toBe(
      document.body.querySelector('[role="tooltip"]')?.id
    );
  });

  it("shows only the completed TSS on a matched plan", () => {
    const wrapper = mountEntry({
      kind: "matched",
      label: "Sweet spot 2x20",
      tss: 92,
    });

    expect(wrapper.get(".stats").text()).toContain("92");
    expect(wrapper.find("s").exists()).toBe(false);
  });

  it("opens a matched plan from pointer and keyboard", async () => {
    const wrapper = mountEntry({
      kind: "matched",
      label: "Sweet spot 2x20",
      distanceM: 52000,
      durationH: 1.75,
      tss: 92,
    });

    expect(wrapper.get(".entry").classes()).toContain("matched");
    expect(wrapper.get(".title").text()).toBe("Sweet spot 2x20");
    expect(wrapper.find('[aria-label="Completed as planned"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Planned, not ridden yet"]').exists()).toBe(false);
    expect(wrapper.get(".stats").text()).toContain("92");
    await wrapper.get(".title").trigger("click");
    await wrapper.get(".title").trigger("click");
    expect(wrapper.emitted("open")).toHaveLength(2);
  });

  it("opens the overflow menu without opening the session", async () => {
    const wrapper = mountEntry({ kind: "planned", label: "Endurance 2h" });

    await openActions(wrapper);

    expect(wrapper.get('[role="menu"]').text()).toContain("Duplicate");
    expect(wrapper.get('[role="menu"]').text()).toContain("Remove planned workout");
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("duplicates from the overflow menu without opening the session", async () => {
    const wrapper = mountEntry({ kind: "planned", label: "Endurance 2h" });

    await openActions(wrapper);
    await wrapper.get('[role="menuitem"]').trigger("click");

    expect(wrapper.emitted("duplicate")).toHaveLength(1);
    expect(wrapper.emitted("remove")).toBeUndefined();
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("offers removal on a plan that has no ride yet", async () => {
    const wrapper = mountEntry({ kind: "planned", label: "Endurance 2h" });

    await openActions(wrapper);
    await wrapper.get('[aria-label="Remove planned workout"]').trigger("click");

    expect(wrapper.emitted("remove")).toHaveLength(1);
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("offers removal on a completed ride without opening it", async () => {
    const wrapper = mountEntry({
      kind: "actual",
      label: "Commute",
      distanceM: 12000,
      durationH: 0.6,
      tss: 28,
    });

    expect(wrapper.get(".entry").classes()).toContain("actual");
    expect(wrapper.get('[aria-label="Completed"]').classes()).toContain("fa-circle-check");
    expect(wrapper.get(".stats").text()).toContain("12");
    expect(wrapper.get(".stats").text()).toContain("28");
    await openActions(wrapper);
    await wrapper.get('[aria-label="Remove completed workout"]').trigger("click");
    expect(wrapper.emitted("remove")).toHaveLength(1);
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("offers unlinking on a plan that was completed as planned", async () => {
    const wrapper = mountEntry({
      kind: "matched",
      label: "Sweet spot 2x20",
      tss: 92,
    });

    await openActions(wrapper);
    await wrapper.get('[aria-label="Unlink planned workout"]').trigger("click");
    expect(wrapper.emitted("remove")).toHaveLength(1);
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("uses the workout group token without replacing matched status", () => {
    const wrapper = mountEntry({
      kind: "matched",
      label: "Sprint",
      group: "sprint",
    });

    expect(wrapper.get(".entry").classes()).toContain("matched");
    expect(wrapper.get(".group-dot").attributes("style")).toContain(
      "background: var(--workout-group-sprint)"
    );
  });

  it("colours a plan by its group while the icon still says it is not ridden", () => {
    const wrapper = mountEntry({
      kind: "planned",
      label: "Endurance 2h",
      group: "endurance",
    });

    expect(wrapper.get(".group-dot").attributes("style")).toContain(
      "background: var(--workout-group-endurance)"
    );
    expect(wrapper.get('[aria-label="Planned, not ridden yet"]').classes()).toContain(
      "fa-calendar-day"
    );
  });

  it("keeps the legacy status fallback when the group is null", () => {
    const wrapper = mountEntry({ kind: "planned", label: "Legacy", group: null });

    expect(wrapper.get(".entry").attributes("style")).toBeUndefined();
    expect(wrapper.find(".group-dot").exists()).toBe(false);
    expect(wrapper.get(".entry").classes()).toContain("planned");
  });
});
