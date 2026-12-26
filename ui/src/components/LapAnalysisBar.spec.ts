import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import LapAnalysisBar from "./LapAnalysisBar.vue";

const deviceLaps = [
  { start: 0, end: 60, group: 0, normalizedPower: 200 },
  { start: 60, end: 120, group: 1, normalizedPower: 250 },
];
// A lead-in, then two rounds of the same one-minute effort and recovery.
const detectedLaps = [
  { start: 0, end: 40, group: null, normalizedPower: 180 },
  { start: 40, end: 80, group: 0, normalizedPower: 300 },
  { start: 80, end: 120, group: 1, normalizedPower: 190 },
];

function mountBar(
  overrides: Record<string, unknown> = {},
  source: "device" | "detected" = "detected",
  selectedIndex: number | null = null
) {
  return mount(LapAnalysisBar, {
    props: {
      source,
      selectedIndex,
      deviceLaps,
      detectedLaps,
      totalDuration: 120,
      xs: [0, 60, 120],
      ys: [100, 200, 150],
      unit: "W",
      metric: "Power",
      showNormalizedPower: true,
      fullNormalizedPower: 210,
      ...overrides,
    },
  });
}

describe("LapAnalysisBar", () => {
  it("titles the section and puts the source toggle on the heading row", () => {
    const wrapper = mountBar();

    expect(wrapper.get(".heading h2").text()).toBe("Laps analysis");
    expect(wrapper.find(".heading [role='tablist']").exists()).toBe(true);
    expect(wrapper.findAll('[role="tab"]').map((tab) => tab.text())).toEqual([
      "Automatic",
      "Manual",
    ]);
    expect(wrapper.get('[role="tab"][aria-selected="true"]').text()).toBe("Automatic");
    expect(wrapper.findAll(".seg")).toHaveLength(3);
  });

  it("tabulates full-ride stats by default", () => {
    const wrapper = mountBar();

    expect(wrapper.get(".stats caption").text()).toBe("Full ride");
    expect(wrapper.findAll(".stats thead th").map((cell) => cell.text())).toEqual([
      "Min",
      "Max",
      "Mean",
      "Median",
      "Std",
      "Duration",
      "NP",
    ]);
    expect(wrapper.findAll(".stats tbody td").map((cell) => cell.text())).toEqual([
      "100 W",
      "200 W",
      "150 W",
      "150 W",
      "40.8 W",
      "2:00",
      "210 W",
    ]);
  });

  it("formats ride and lap power with the ride-day weight", () => {
    const wrapper = mountBar({ perKg: true, weightKg: 50 });

    expect(wrapper.findAll(".stats tbody td").map((cell) => cell.text())).toEqual([
      "2.00 W/kg",
      "4.00 W/kg",
      "3.00 W/kg",
      "3.00 W/kg",
      "0.82 W/kg",
      "2:00",
      "4.20 W/kg",
    ]);
  });

  it("tabulates the selected lap, including its normalized power", async () => {
    const wrapper = mountBar({}, "device", 1);

    expect(wrapper.get(".stats caption").text()).toBe("Lap 2");
    const cells = wrapper.findAll(".stats tbody td").map((cell) => cell.text());
    expect(cells[0]).toBe("150 W");
    expect(cells[1]).toBe("200 W");
    expect(cells.at(-1)).toBe("250 W");
    await wrapper.setProps({ selectedIndex: null });
    expect(wrapper.get(".stats caption").text()).toBe("Full ride");
  });

  it("tabulates a window drawn with the chart cursors, which carries no NP", () => {
    const wrapper = mountBar({ range: { start: 60, end: 120 } });

    expect(wrapper.get(".stats caption").text()).toBe("1m – 2m");
    const cells = wrapper.findAll(".stats tbody td").map((cell) => cell.text());
    expect(cells[0]).toBe("150 W");
    expect(cells[2]).toBe("175 W");
    expect(cells.at(-1)).toBe("—");
  });

  it("prefers the selected lap over the cursor window", () => {
    const wrapper = mountBar({ range: { start: 0, end: 120 } }, "device", 1);

    expect(wrapper.get(".stats caption").text()).toBe("Lap 2");
    expect(wrapper.findAll(".stats tbody td").at(-1)?.text()).toBe("250 W");
  });

  it("emits a lap selection and clears it on a second click", async () => {
    const wrapper = mountBar();
    const segs = wrapper.findAll(".seg");

    expect(segs).toHaveLength(3);
    await segs[1].trigger("click");
    expect(wrapper.emitted("update:selectedIndex")?.[0]).toEqual([1]);

    await wrapper.setProps({ selectedIndex: 1 });
    await segs[1].trigger("click");
    expect(wrapper.emitted("update:selectedIndex")?.[1]).toEqual([null]);
  });

  it("switches source and shows device segments", async () => {
    const wrapper = mountBar();

    await wrapper.get('[role="tab"][aria-selected="false"]').trigger("click");
    expect(wrapper.emitted("update:source")?.[0]).toEqual(["device"]);

    await wrapper.setProps({ source: "device" });
    expect(wrapper.findAll(".seg")).toHaveLength(2);
  });

  it("gives repeated steps one colour and unprescribed time a neutral one", () => {
    const wrapper = mountBar({
      detectedLaps: [
        { start: 0, end: 20, group: null },
        { start: 20, end: 40, group: 0 },
        { start: 40, end: 60, group: 1 },
        { start: 60, end: 80, group: 0 },
        { start: 80, end: 120, group: 1 },
      ],
    });

    expect(
      wrapper.findAll(".seg").map((seg) => seg.classes().find((name) => name.startsWith("tone-")))
    ).toEqual(["tone-none", "tone-0", "tone-1", "tone-0", "tone-1"]);
  });

  it("wraps step colours once every group has a distinct tone", () => {
    const wrapper = mountBar({
      detectedLaps: [
        { start: 0, end: 60, group: 5 },
        { start: 60, end: 120, group: 6 },
      ],
    });

    expect(
      wrapper.findAll(".seg").map((seg) => seg.classes().find((name) => name.startsWith("tone-")))
    ).toEqual(["tone-5", "tone-0"]);
  });

  it("insets the selector rows by the chart's plot area", () => {
    const wrapper = mountBar({ axisInset: { left: 42, right: 13 } });

    expect(wrapper.get(".selector").attributes("style")).toContain("padding-left: 42px");
    expect(wrapper.get(".selector").attributes("style")).toContain("padding-right: 13px");
  });

  it("labels the selector with the bounds of the ride's time axis", () => {
    const wrapper = mountBar({ totalDuration: 5400 });

    expect(wrapper.findAll(".axis span").map((cell) => cell.text())).toEqual([
      "0m",
      "Time",
      "1:30",
    ]);
  });

  it("places laps by distance when the chart above is in distance mode", () => {
    const wrapper = mountBar({
      xDomain: "distance",
      xs: [0, 60, 120],
      distanceXs: [0, 10000, 40000],
      detectedLaps: [
        { start: 0, end: 60, group: 0 },
        { start: 60, end: 120, group: 1 },
      ],
    });

    const segs = wrapper.findAll(".seg");
    expect(segs[0].attributes("style")).toContain("left: 0%");
    expect(segs[0].attributes("style")).toContain("width: 25%");
    expect(segs[1].attributes("style")).toContain("left: 25%");
    expect(segs[1].attributes("style")).toContain("width: 75%");
    expect(wrapper.findAll(".axis span").map((cell) => cell.text())).toEqual([
      "0.0 km",
      "Distance",
      "40 km",
    ]);
  });

  it("keeps the source toggle and disables the missing set", () => {
    const wrapper = mountBar({ detectedLaps: [] });

    expect(wrapper.find('[role="tablist"]').exists()).toBe(true);
    const tabs = wrapper.findAll('[role="tab"]');
    expect(tabs[0].attributes("disabled")).toBeDefined();
    expect(tabs[1].attributes("aria-selected")).toBe("true");
  });

  it("selects laps from the track alone", () => {
    const wrapper = mountBar({}, "detected", 1);

    expect(wrapper.find(".selector .full-ride").exists()).toBe(false);
    expect(wrapper.find(".selector .track").exists()).toBe(true);
  });
});
