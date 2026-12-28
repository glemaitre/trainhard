import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { describe, expect, it } from "vitest";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import FloatingTooltip from "./FloatingTooltip.vue";

describe("ChartLegendSelect", () => {
  it("puts a single range on the title row", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: { title: "Fitness–Fatigue", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
    });

    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.text()).toContain("Fitness–Fatigue");
    expect(trigger.findAll(".date").map((date) => date.text())).toEqual([
      "May 24, 2026",
      "Aug 22, 2026",
    ]);
    expect(trigger.find(".series").exists()).toBe(false);
  });

  it("stacks coloured windows under the metric title", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Mean Max Power",
        series: [
          { color: "var(--data-brand)", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
          { color: "var(--data-sky)", range: { start: "Aug 22, 2025", end: "Aug 22, 2026" } },
        ],
      },
    });

    const trigger = wrapper.get("[data-dropdown-trigger]");
    expect(trigger.get(".head").text()).toContain("Mean Max Power");
    expect(trigger.get(".head").text()).not.toContain("from");
    const rows = trigger.findAll(".series");
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain("May 24, 2026");
    expect(rows[1].text()).toContain("Aug 22, 2025");
  });

  it("shows an effort chip on legend rows", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Mean Max Power",
        series: [
          {
            color: "var(--data-brand)",
            range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
            chip: "≥1,000 kJ",
          },
        ],
      },
    });

    expect(wrapper.get("[data-dropdown-trigger] .series .chip").text()).toBe("≥1,000 kJ");
  });

  it("keeps the info control out of the trigger and on the title row", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: { title: "Fitness–Fatigue", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
      slots: {
        info: `
          <FloatingTooltip text="Model details">
            <button type="button" class="model-info-button" aria-label="Model details">
              <i class="fa-solid fa-circle-info"></i>
            </button>
          </FloatingTooltip>
        `,
      },
      global: { components: { FloatingTooltip } },
    });

    expect(wrapper.get(".info .model-info-button").attributes("aria-label")).toBe("Model details");
    expect(wrapper.get(".info").findComponent(FloatingTooltip).props("text")).toBe("Model details");
    expect(wrapper.get("[data-dropdown-trigger]").find(".model-info-button").exists()).toBe(false);
  });

  it("expands in place with one title and closes through its title", async () => {
    const wrapper = mount(ChartLegendSelect, {
      attachTo: document.body,
      props: { title: "Fitness–Fatigue", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
      slots: { default: '<p class="editor-body">Settings</p>' },
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");

    const panel = wrapper.get(".dropdown-panel");
    expect(panel.classes()).toContain("in-place");
    expect(panel.attributes("role")).toBe("group");
    expect(wrapper.get("[data-dropdown-trigger]").attributes("aria-haspopup")).toBeUndefined();
    expect(wrapper.get("[data-dropdown-trigger]").classes()).toContain("open");
    expect(panel.findAll(".head")).toHaveLength(1);
    expect(panel.get(".head").text()).toContain("Fitness–Fatigue");
    const header = panel.get(".header");
    expect(header.attributes("aria-expanded")).toBe("true");
    expect(header.attributes("aria-controls")).toBe(panel.attributes("id"));
    expect(panel.get(".editor-body").text()).toBe("Settings");

    await header.trigger("click");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
    wrapper.unmount();
  });

  it("closes on Escape and returns focus to the legend", async () => {
    const wrapper = mount(ChartLegendSelect, {
      attachTo: document.body,
      props: { title: "Weight" },
      slots: { default: "<p>Settings</p>" },
    });
    const trigger = wrapper.get<HTMLButtonElement>("[data-dropdown-trigger]");

    await trigger.trigger("click");
    expect(document.activeElement).toBe(wrapper.get(".header").element);

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await nextTick();

    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
    expect(document.activeElement).toBe(trigger.element);
    wrapper.unmount();
  });

  it("closes on an outside click but keeps its contents open on an inside one", async () => {
    const wrapper = mount(ChartLegendSelect, {
      attachTo: document.body,
      props: { title: "Weight" },
      slots: { default: '<button class="inside" type="button">Pick</button>' },
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.get(".inside").trigger("pointerdown");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(true);

    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    await nextTick();
    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
    wrapper.unmount();
  });

  it("renders only the title when non-interactive", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Power",
        interactive: false,
        range: { start: "May 24, 2026", end: "Aug 22, 2026" },
        suffix: "W",
        series: [
          { color: "var(--data-brand)", range: { start: "May 24, 2026", end: "Aug 22, 2026" } },
        ],
      },
      slots: { default: "<p>Settings</p>" },
    });

    expect(wrapper.get(".static-title").text()).toBe("Power");
    expect(wrapper.text()).toBe("Power");
    expect(wrapper.find("[data-dropdown-trigger]").exists()).toBe(false);
  });

  it("shows a labelled fixed ride row instead of the from–to phrase", () => {
    const wrapper = mount(ChartLegendSelect, {
      props: {
        title: "Mean Max Power",
        series: [
          {
            color: "var(--data-brand)",
            label: "This ride",
            range: { start: "Aug 19, 2026", end: "Aug 19, 2026" },
          },
        ],
      },
    });

    const row = wrapper.get("[data-dropdown-trigger] .series");
    expect(row.text()).toContain("This ride");
    expect(row.text()).toContain("Aug 19, 2026");
    expect(row.text()).not.toContain("from");
  });
});
