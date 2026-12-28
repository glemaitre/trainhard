import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityDescriptor } from "../../lib/activity";
import ActivityDetailDrawer from "./ActivityDetailDrawer.vue";
import { COMPACT_RIDE_STORAGE_KEY } from "../useCompactRide";

const activities: ActivityDescriptor[] = [
  {
    key: "planned-9",
    kind: "planned",
    athleteId: "a1",
    plannedId: 9,
    workoutId: null,
    day: "2026-08-23",
    title: "Sweet spot",
    group: null,
  },
  {
    key: "workout-44",
    kind: "workout",
    athleteId: "a1",
    workoutId: 44,
    day: "2026-08-24",
    title: "Endurance",
    group: null,
  },
];

const writeText = vi.fn().mockResolvedValue(undefined);
const wrappers: ReturnType<typeof mount>[] = [];

async function mountDrawer(activity = activities[0]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      {
        path: "/workouts/:workoutId",
        name: "workout",
        component: { template: "<div />" },
      },
      {
        path: "/athletes/:athleteId/planned-workouts/:plannedId",
        name: "planned-session",
        component: { template: "<div />" },
      },
      {
        path: "/athletes/:athleteId/recovery/:date",
        name: "recovery-day",
        component: { template: "<div />" },
      },
    ],
  });
  await router.push("/");
  await router.isReady();
  const wrapper = mount(ActivityDetailDrawer, {
    props: { open: true, activity, activities },
    global: {
      plugins: [router],
      stubs: {
        PlannedSessionDetail: {
          name: "PlannedSessionDetail",
          template: '<div class="planned-detail" />',
          emits: [
            "update:editing",
            "update:title",
            "update:day",
            "update:editable",
            "update:canSave",
            "update:dirty",
          ],
          setup(
            _: unknown,
            {
              emit,
              expose,
            }: {
              emit: (
                event:
                  | "update:title"
                  | "update:day"
                  | "update:editable"
                  | "update:canSave"
                  | "update:dirty"
                  | "update:editing",
                value: string | boolean
              ) => void;
              expose: (exposed: Record<string, unknown>) => void;
            }
          ) {
            expose({
              save: () => Promise.resolve(),
              setTitle: (value: string) => emit("update:title", value),
              setDay: (value: string) => emit("update:day", value),
              beginEdit: () => emit("update:editing", true),
            });
            emit("update:title", "Sweet spot");
            emit("update:editable", true);
            emit("update:canSave", false);
            emit("update:dirty", false);
          },
        },
        WorkoutView: {
          name: "WorkoutView",
          props: {
            embedded: { type: Boolean, default: false },
            workoutId: { type: String, default: "" },
          },
          template: '<div class="workout-detail" />',
          emits: ["when", "update:editing", "update:title", "update:editable"],
          setup(
            _: unknown,
            {
              emit,
              expose,
            }: {
              emit: (
                event: "when" | "update:title" | "update:editable",
                value: string | boolean
              ) => void;
              expose: (exposed: Record<string, unknown>) => void;
            }
          ) {
            expose({
              save: () => Promise.resolve(),
              setTitle: (value: string) => emit("update:title", value),
            });
            emit("when", "Mon, Aug 24, 2026, 5:26 AM");
            emit("update:title", "Endurance");
            emit("update:editable", true);
          },
        },
        RecoveryView: { name: "RecoveryView", template: '<div class="recovery-detail" />' },
      },
    },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  await flushPromises();
  return { wrapper, router };
}

function toolbarButton(label: string): HTMLButtonElement {
  return document.body.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!;
}

beforeEach(() => {
  localStorage.clear();
  writeText.mockClear();
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
});

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
  localStorage.clear();
  vi.unstubAllGlobals();
});

describe("ActivityDetailDrawer", () => {
  it("keeps a completed ride embedded with no Compact view switch", async () => {
    localStorage.setItem(COMPACT_RIDE_STORAGE_KEY, JSON.stringify({ view: "compact" }));
    const { wrapper } = await mountDrawer(activities[1]);
    const workout = wrapper.findComponent({ name: "WorkoutView" });

    expect(workout.props("embedded")).toBe(true);
    expect(workout.props("workoutId")).toBe("44");
    expect(wrapper.find(".ride-view-switch").exists()).toBe(false);
    expect(wrapper.find(".panel-view").exists()).toBe(false);
  });

  it("renders planned details and navigates through the listed activities", async () => {
    const { wrapper } = await mountDrawer();

    expect(document.body.querySelector(".planned-detail")).not.toBeNull();
    expect(toolbarButton("Save").disabled).toBe(true);
    expect(toolbarButton("Previous activity").disabled).toBe(true);
    expect(toolbarButton("Next activity").disabled).toBe(false);

    toolbarButton("Next activity").click();
    await flushPromises();
    expect(wrapper.emitted("select")?.[0]).toEqual([activities[1]]);
  });

  it("edits the planned title in the drawer heading", async () => {
    const { wrapper } = await mountDrawer();
    const detail = wrapper.findComponent({ name: "PlannedSessionDetail" });

    expect(document.body.querySelector(".drawer-title strong.editable")!.textContent).toContain(
      "Sweet spot"
    );

    detail.vm.$emit("update:editing", true);
    await flushPromises();

    const input = document.body.querySelector<HTMLInputElement>(
      '.drawer-title [aria-label="Title"]'
    )!;
    expect(input.value).toBe("Sweet spot");
    input.value = "Easy spin";
    input.dispatchEvent(new Event("input"));
    await flushPromises();
    expect(input.value).toBe("Easy spin");

    detail.vm.$emit("update:editing", false);
    await flushPromises();
    expect(document.body.querySelector(".drawer-title strong")!.textContent).toContain("Easy spin");
  });

  it("edits the done workout title in the drawer heading", async () => {
    const { wrapper } = await mountDrawer(activities[1]);
    const detail = wrapper.findComponent({ name: "WorkoutView" });

    expect(document.body.querySelector(".drawer-title strong.editable")!.textContent).toContain(
      "Endurance"
    );

    detail.vm.$emit("update:editing", true);
    await flushPromises();

    const input = document.body.querySelector<HTMLInputElement>(
      '.drawer-title [aria-label="Title"]'
    )!;
    expect(input.value).toBe("Endurance");
    input.value = "Coffee ride";
    input.dispatchEvent(new Event("input"));
    await flushPromises();

    detail.vm.$emit("update:editing", false);
    await flushPromises();
    expect(document.body.querySelector(".drawer-title strong")!.textContent).toContain(
      "Coffee ride"
    );
  });

  it("labels the title row with the start time reported by the workout", async () => {
    await mountDrawer(activities[1]);

    const when = document.body.querySelector(".drawer-title .when")!;
    expect(when.textContent).toBe("Mon, Aug 24, 2026, 5:26 AM");
  });

  it("falls back to the planned day when there is no start time", async () => {
    await mountDrawer();

    const when = document.body.querySelector(".drawer-title .when")!;
    expect(when.textContent).toContain("Sun, Aug 23, 2026");
  });

  it("changes an editable planned day from the drawer header calendar", async () => {
    const { wrapper } = await mountDrawer();
    const trigger = document.body.querySelector(".drawer-title .date-trigger")!;
    const field = document.body.querySelector<HTMLInputElement>(".drawer-title .date-field")!;

    expect(trigger.textContent).toContain("Sun, Aug 23, 2026");
    field.value = "2026-09-01";
    field.dispatchEvent(new Event("change"));
    await flushPromises();

    expect(
      wrapper.findComponent({ name: "PlannedSessionDetail" }).emitted("update:day")
    ).toContainEqual(["2026-09-01"]);
    expect(document.body.querySelector(".drawer-title .date-trigger")?.textContent).toContain(
      "Tue, Sep 1, 2026"
    );
  });

  it("keeps completed activity dates as read-only text", async () => {
    await mountDrawer(activities[1]);

    expect(document.body.querySelector(".drawer-title .date-trigger")).toBeNull();
    expect(document.body.querySelector(".drawer-title .when")?.textContent).toContain(
      "Mon, Aug 24, 2026"
    );
  });

  it("expands a recovery day to the canonical recovery page", async () => {
    const recovery: ActivityDescriptor = {
      key: "recovery-2026-08-20",
      kind: "recovery",
      athleteId: "a1",
      date: "2026-08-20",
      day: "2026-08-20",
      title: "Recovery",
    };
    const { wrapper, router } = await mountDrawer(recovery);

    expect(document.body.querySelector(".recovery-detail")).not.toBeNull();
    toolbarButton("Open in full page").click();
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/athletes/a1/recovery/2026-08-20");
    expect(wrapper.emitted("close")).toHaveLength(1);
  });

  it("expands to the canonical planned-session page", async () => {
    const { wrapper, router } = await mountDrawer();

    toolbarButton("Open in full page").click();
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/athletes/a1/planned-workouts/9");
    expect(wrapper.emitted("close")).toHaveLength(1);
  });

  it("copies an absolute canonical workout link", async () => {
    await mountDrawer(activities[1]);

    toolbarButton("Copy activity link").click();
    await flushPromises();

    expect(writeText).toHaveBeenCalledWith(expect.stringMatching(/\/workouts\/44$/));
    expect(document.body.textContent).toContain("Link copied");
  });

  it("starts title edit from the underlined heading", async () => {
    await mountDrawer();

    document.body.querySelector<HTMLElement>(".drawer-title strong.editable")!.click();
    await flushPromises();

    expect(document.body.querySelector('.drawer-title [aria-label="Title"]')).not.toBeNull();
  });

  it("enables toolbar Save when the planned session can save", async () => {
    const { wrapper } = await mountDrawer();
    const detail = wrapper.findComponent({ name: "PlannedSessionDetail" });

    expect(toolbarButton("Save").disabled).toBe(true);
    detail.vm.$emit("update:canSave", true);
    await flushPromises();
    expect(toolbarButton("Save").disabled).toBe(false);
  });
});
