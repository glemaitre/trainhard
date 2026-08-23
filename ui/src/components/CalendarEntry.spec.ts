import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import CalendarEntry from "./CalendarEntry.vue";

function mountEntry(props: InstanceType<typeof CalendarEntry>["$props"]) {
  return mount(CalendarEntry, { props });
}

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
    expect(wrapper.get(".stats").text()).toContain("92");
    await wrapper.get(".entry").trigger("click");
    await wrapper.get(".entry").trigger("keydown", { key: "Enter" });
    expect(wrapper.emitted("open")).toHaveLength(2);
  });

  it("offers removal on a plan that has no ride yet", async () => {
    const wrapper = mountEntry({ kind: "planned", label: "Endurance 2h" });

    await wrapper.get('[aria-label="Remove planned workout"]').trigger("click");

    expect(wrapper.emitted("remove")).toHaveLength(1);
    expect(wrapper.emitted("open")).toBeUndefined();
  });

  it("keeps an unplanned ride free of a remove control", () => {
    const wrapper = mountEntry({
      kind: "actual",
      label: "Commute",
      distanceM: 12000,
      durationH: 0.6,
      tss: 28,
    });

    expect(wrapper.get(".entry").classes()).toContain("actual");
    expect(wrapper.find('[aria-label="Remove planned workout"]').exists()).toBe(false);
    expect(wrapper.get(".stats").text()).toContain("12");
    expect(wrapper.get(".stats").text()).toContain("28");
  });
});
