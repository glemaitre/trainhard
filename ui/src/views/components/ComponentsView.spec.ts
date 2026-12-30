import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it, vi } from "vitest";
import ComponentsView from "./ComponentsView.vue";

vi.mock("vue-chartjs", async () => {
  const { defineComponent } = await import("vue");
  return {
    Line: defineComponent({
      name: "LineChartStub",
      props: ["data", "options"],
      template: "<div />",
    }),
  };
});

async function mountCatalog(hash = "") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/components", name: "components", component: ComponentsView },
      { path: "/athletes", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
      { path: "/coach/profile", component: { template: "<div />" } },
      { path: "/workouts/:workoutId", name: "workout", component: { template: "<div />" } },
      {
        path: "/athletes/:athleteId/recovery/:date",
        name: "recovery-day",
        component: { template: "<div />" },
      },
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
      "Athlete card",
      "Inputs",
      "Markdown",
      "Workout notes",
      "Calendar entry",
      "Block layout",
      "Lap analysis",
      "Compact ride curves",
      "Route records",
      "Recovery",
      "Weight",
      "Thresholds",
      "Power unit",
      "Effort slider",
      "Durability",
      "Physiology",
      "Typography",
      "Welcome",
      "Coaching",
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

  it("shows the athlete card playground", async () => {
    const { wrapper } = await mountCatalog("#athlete-card");

    expect(wrapper.text()).toContain("Léa Martin");
    expect(wrapper.text()).toContain("Road Squad");
    expect(wrapper.text()).toContain("Fixture-only actions");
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

  it("shows the durability playground", async () => {
    const { wrapper } = await mountCatalog("#durability");

    expect(wrapper.text()).toContain("FTP");
    expect(wrapper.text()).toContain("MAP");
    expect(wrapper.findAll("tbody tr")).toHaveLength(4);
  });

  it("shows and switches the physiology playground", async () => {
    const { wrapper } = await mountCatalog("#physiology");

    expect(wrapper.text()).toContain("Level 1 · Power-only");
    expect(wrapper.text()).toContain("Static fixtures · no API calls");
    await wrapper.get("#physiology-fixture-3").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Level 3 · Lab-calibrated");
    wrapper.unmount();
  });

  it("shows the recovery playground", async () => {
    const { wrapper } = await mountCatalog("#recovery");
    expect(wrapper.text()).toContain("Nightly Recharge");
    expect(wrapper.findAll(".battery")).toHaveLength(8);
  });

  it("shows the weight playground", async () => {
    const { wrapper } = await mountCatalog("#weight");

    expect(wrapper.text()).toContain("Weight");
    expect(wrapper.find('[aria-label="Time of interest"]').exists()).toBe(true);
  });

  it("shows both threshold card playgrounds", async () => {
    const { wrapper } = await mountCatalog("#thresholds");

    expect(wrapper.text()).toContain("Power thresholds");
    expect(wrapper.text()).toContain("Heart rate thresholds");
    expect(wrapper.find(".domain-bar").exists()).toBe(true);
  });

  it("shows the power-unit playground", async () => {
    const { wrapper } = await mountCatalog("#power-unit");

    expect(wrapper.text()).toContain("Current weight: 72.4 kg");
    expect(wrapper.text()).not.toContain("Set your weight in the profile to use W/kg");

    await wrapper.findAll(".floating-tooltip")[1].trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toBe(
      "Set your weight in the profile to use W/kg"
    );
    wrapper.unmount();
  });

  it("shows the inputs playground", async () => {
    const { wrapper } = await mountCatalog("#inputs");

    expect(wrapper.get('[aria-label="Title"]').element).toBeTruthy();
    expect((wrapper.get('[aria-label="Age"]').element as HTMLInputElement).value).toBe("34");
    expect((wrapper.get('[aria-label="Duration hours"]').element as HTMLInputElement).value).toBe(
      "01"
    );
    expect(
      (wrapper.get('[aria-label="Empty duration minutes"]').element as HTMLInputElement).value
    ).toBe("");
    expect(wrapper.text()).toContain("Date");
    expect(wrapper.find('input[type="date"]').exists()).toBe(true);
  });

  it("shows the markdown playground", async () => {
    const { wrapper } = await mountCatalog("#markdown");

    expect(wrapper.get('[aria-label="Playground description"]').element).toBeTruthy();
    expect(wrapper.get(".prose").html()).toContain("<strong>Z2</strong>");
  });

  it("shows the workout notes playground", async () => {
    const { wrapper } = await mountCatalog("#workout-notes");

    expect(wrapper.text()).toContain("Ride type");
    expect(wrapper.text()).toContain("Long ride");
  });

  it("shows the Block layout playground", async () => {
    const { wrapper } = await mountCatalog("#block-layout");

    const profile = wrapper.findAll('[aria-label="Workout power profile"]')[0];
    expect(profile.findAll(".block").length).toBe(9);
    expect(wrapper.get('[aria-label="Workout summary"]').text()).toContain("TSS");

    const more = wrapper.get('[aria-label="Workout"] button.more');
    if (more.get(".text").text() === "See more") await more.trigger("click");
    await wrapper.get('[aria-label="Edit repeated block"]').trigger("click");
    const repeat = wrapper.get('[aria-label="Repeat count"]').element as HTMLInputElement;
    expect(repeat.value).toBe("3");
    expect(wrapper.findAll('[aria-label="Power basis"]').length).toBeGreaterThan(0);
  });
});
