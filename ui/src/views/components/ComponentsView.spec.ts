import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it } from "vitest";
import ComponentsView from "./ComponentsView.vue";

async function mountCatalog(hash = "") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/components", name: "components", component: ComponentsView },
      { path: "/athletes", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", component: { template: "<div />" } },
      { path: "/coach/profile", component: { template: "<div />" } },
      { path: "/workouts/:workoutId", name: "workout", component: { template: "<div />" } },
    ],
  });
  await router.push(`/components${hash}`);
  await router.isReady();

  const wrapper = mount(ComponentsView, {
    global: { plugins: [router] },
  });
  return { wrapper, router };
}

describe("ComponentsView", () => {
  it("renders the catalog heading and primitive tabs", async () => {
    const { wrapper } = await mountCatalog();

    expect(wrapper.get("h1").text()).toBe("Components library");
    expect(wrapper.findAll(".tab").map((tab) => tab.text())).toEqual([
      "Dropdown",
      "Breadcrumb",
      "User menu",
      "Workspace",
      "Card",
      "Calendar entry",
      "Prescription",
      "Typography",
    ]);
    expect(wrapper.text()).toContain("Short menu (left align)");
    expect(wrapper.text()).toContain("Open menu");
  });

  it("switches playgrounds from the hash", async () => {
    const { wrapper, router } = await mountCatalog();

    const typography = wrapper.findAll(".tab").find((tab) => tab.text() === "Typography");
    await typography!.trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.hash).toBe("#typography");
    expect(wrapper.text()).toContain("--text-size-base");
    expect(wrapper.text()).toContain("--font-weight-semibold");
    expect(wrapper.text()).not.toContain("Open menu");
  });

  it("shows the calendar entry playground", async () => {
    const { wrapper } = await mountCatalog("#calendar-entry");

    expect(wrapper.findAll(".entry").length).toBeGreaterThan(0);
    expect(wrapper.text()).toContain("Sweet spot 2x20");
    await wrapper.findAll(".entry")[0].trigger("click");
    await flushPromises();
    expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain("Endurance 2h");
    wrapper.unmount();
  });
});
