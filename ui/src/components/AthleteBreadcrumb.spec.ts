import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it, vi } from "vitest";
import type { Athlete } from "../lib/api";
import AthleteBreadcrumb from "./AthleteBreadcrumb.vue";
import BreadcrumbSelect from "./BreadcrumbSelect.vue";

const athletes: Athlete[] = [
  {
    athlete_id: "athlete-1",
    tp_athlete_id: null,
    first_name: "Zoe",
    last_name: "Young",
    email: null,
    workout_count: 1,
  },
  {
    athlete_id: "athlete-2",
    tp_athlete_id: null,
    first_name: "Alex",
    last_name: "Anders",
    email: null,
    workout_count: 2,
  },
  {
    athlete_id: "athlete-3",
    tp_athlete_id: null,
    first_name: "Bea",
    last_name: "Brown",
    email: null,
    workout_count: 3,
  },
  {
    athlete_id: "athlete-4",
    tp_athlete_id: null,
    first_name: "Cal",
    last_name: "Clark",
    email: null,
    workout_count: 4,
  },
  {
    athlete_id: "athlete-5",
    tp_athlete_id: null,
    first_name: "Dee",
    last_name: "Davis",
    email: null,
    workout_count: 5,
  },
  {
    athlete_id: "athlete-6",
    tp_athlete_id: null,
    first_name: "Eli",
    last_name: "Evans",
    email: null,
    workout_count: 6,
  },
];

async function mountBreadcrumb(extraProps: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/athletes", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", component: { template: "<div />" } },
    ],
  });
  await router.push("/athletes/athlete-1");
  await router.isReady();

  const wrapper = mount(AthleteBreadcrumb, {
    props: {
      athlete: {
        athleteId: "athlete-1",
        label: "Zoe Young",
        to: "/athletes/athlete-1",
      },
      current: "Morning Ride",
      athletes,
      loading: false,
      error: null,
      ...extraProps,
    },
    global: { plugins: [router] },
  });
  return { wrapper, router };
}

describe("AthleteBreadcrumb", () => {
  it("shows the selected athlete and a scroll-limited sorted picker", async () => {
    const { wrapper } = await mountBreadcrumb();

    expect(wrapper.text()).toContain("Athletes");
    expect(wrapper.text()).toContain("Zoe Young");
    expect(wrapper.text()).toContain("Morning Ride");

    await wrapper.get(".athlete-trigger").trigger("click");

    const options = wrapper.findAll(".athlete-option");
    expect(options).toHaveLength(6);
    expect(options[0].text()).toContain("Alex Anders");
    expect(wrapper.get(".dropdown-panel").classes()).toContain("align-right");
    expect(wrapper.get(".athlete-option.selected").text()).toBe("Zoe Young");
    expect(wrapper.find(".fa-check").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Open athlete page");
    expect(wrapper.get(".dropdown-body").attributes("style")).toContain("max-height: 13.75rem");
    expect(wrapper.emitted("open")).toHaveLength(1);
  });

  it("switches athlete through routing and closes the menu", async () => {
    const { wrapper, router } = await mountBreadcrumb();
    await wrapper.get(".athlete-trigger").trigger("click");

    const target = wrapper
      .findAll(".athlete-option")
      .find((option) => option.text().includes("Bea Brown"));
    await target!.trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.path).toBe("/athletes/athlete-3");
    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
  });

  it("omits the workspace segments when no selector is provided", async () => {
    const { wrapper } = await mountBreadcrumb();

    expect(wrapper.findAllComponents(BreadcrumbSelect)).toHaveLength(0);
  });

  it("shows the active tab and side-panel segments", async () => {
    const select = vi.fn();
    const { wrapper } = await mountBreadcrumb({
      tab: {
        activeKey: "analysis",
        label: "Analysis",
        options: [
          { key: "overview", label: "Overview" },
          { key: "analysis", label: "Analysis" },
        ],
        select,
      },
      block: {
        activeKey: "power-curve",
        label: "Power curve",
        options: [{ key: "power-curve", label: "Power curve" }],
        select,
      },
      entry: {
        activeKey: "power-curve-history",
        label: "History",
        options: [{ key: "power-curve-history", label: "History" }],
        select,
      },
    });

    const segments = wrapper.findAllComponents(BreadcrumbSelect);
    expect(segments).toHaveLength(3);
    expect(segments[0].text()).toContain("Analysis");
    expect(segments[1].text()).toContain("Power curve");
    expect(segments[2].text()).toContain("History");
  });
});
