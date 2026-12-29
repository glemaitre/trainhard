import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { afterEach, describe, expect, it } from "vitest";
import type { Athlete, CoachTeam } from "../lib/api";
import AthleteCard from "./AthleteCard.vue";

enableAutoUnmount(afterEach);

const teams: CoachTeam[] = [
  { id: "team-1", name: "Road Squad", color: "#0ea5e9", created_at: "2026-01-01" },
  { id: "team-2", name: "Gravel & Ultra", color: "#10b981", created_at: "2026-01-01" },
];

const athlete: Athlete = {
  athlete_id: "athlete-1",
  tp_athlete_id: 42,
  first_name: "Léa",
  last_name: "Martin",
  email: "lea@example.com",
  workout_count: 12,
  has_owner: true,
  can_sync: true,
  team_id: "team-1",
  last_ride_day: "2026-08-23",
  ftp_watts: 285,
  ctl: 52.4,
  tsb: 14.3,
};

async function mountCard(overrides: Partial<Athlete> = {}): Promise<{
  wrapper: ReturnType<typeof mount>;
  router: Router;
}> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/athletes/:athleteId", name: "athlete", component: { template: "<div />" } },
    ],
  });
  await router.push("/");
  await router.isReady();
  const wrapper = mount(AthleteCard, {
    attachTo: document.body,
    props: { athlete: { ...athlete, ...overrides }, teams },
    global: { plugins: [router] },
  });
  return { wrapper, router };
}

async function openMenu(wrapper: ReturnType<typeof mount>) {
  await wrapper.get('button[aria-label="Actions for Léa Martin"]').trigger("click");
  await flushPromises();
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("AthleteCard", () => {
  it("renders the approved card anatomy and a real athlete link", async () => {
    const { wrapper, router } = await mountCard();

    expect(wrapper.text()).toContain("Léa Martin");
    expect(wrapper.text()).toContain("12 workouts synced");
    expect(wrapper.text()).toContain("Last ride");
    expect(wrapper.text()).toContain("Road Squad");
    expect(wrapper.text()).toContain("285 W");
    expect(wrapper.text()).toContain("52.4");
    expect(wrapper.text()).toContain("+14.3");
    expect(wrapper.get(".positive").text()).toBe("+14.3");
    expect(wrapper.findAll(".kv-icon")).toHaveLength(2);
    expect(wrapper.findAll(".metric-icon")).toHaveLength(2);
    const link = wrapper.get('a[aria-label="Open Léa Martin"]');
    expect(link.attributes("href")).toBe("/athletes/athlete-1");
    await link.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.params.athleteId).toBe("athlete-1");
  });

  it("opens settings, sync, and team actions without navigating from the menu trigger", async () => {
    const { wrapper, router } = await mountCard();
    await openMenu(wrapper);

    expect(router.currentRoute.value.path).toBe("/");
    expect(wrapper.get(".menu-trigger").text()).toBe("⋮");
    const settings = wrapper.get('a[role="menuitem"]');
    expect(settings.text()).toBe("Athlete settings");
    expect(settings.attributes("href")).toBe("/athletes/athlete-1?section=settings");
    const sync = wrapper
      .findAll('button[role="menuitem"]')
      .find((row) => row.text() === "Sync athlete")!;
    await sync.trigger("click");
    expect(wrapper.emitted("sync")).toEqual([["athlete-1"]]);

    await openMenu(wrapper);
    const gravel = wrapper
      .findAll('button[role="menuitem"]')
      .find((row) => row.text().includes("Gravel & Ultra"))!;
    await gravel.trigger("click");
    expect(wrapper.emitted("setTeam")).toEqual([["athlete-1", "team-2"]]);
  });

  it("disables sync while requested and marks the current team", async () => {
    const { wrapper } = await mountCard();
    await wrapper.setProps({ syncDisabled: true });
    await openMenu(wrapper);

    const sync = wrapper.findAll("button").find((row) => row.text() === "Sync athlete")!;
    expect(sync.attributes("disabled")).toBeDefined();
    const road = wrapper
      .findAll('button[role="menuitem"]')
      .find((row) => row.text().includes("Road Squad"))!;
    expect(road.get(".menu-check").text()).toBe("✓");
    expect(road.text()).toContain("(current)");
  });

  it("offers claim links only for unowned athletes and renders CopyLink", async () => {
    const { wrapper } = await mountCard({
      has_owner: false,
      can_sync: false,
      team_id: null,
      workout_count: 1,
    });
    expect(wrapper.text()).toContain("No account");
    expect(wrapper.text()).toContain("1 workout synced");
    expect(wrapper.text()).not.toContain("Imported, no account yet");
    expect(wrapper.text().match(/No account/g)).toHaveLength(1);
    expect(wrapper.text()).toContain("Unassigned");
    await openMenu(wrapper);

    expect(wrapper.findAll("button").some((row) => row.text() === "Sync athlete")).toBe(false);
    const claim = wrapper.findAll("button").find((row) => row.text() === "Send claim link")!;
    await claim.trigger("click");
    expect(wrapper.emitted("claim")).toEqual([["athlete-1"]]);

    await wrapper.setProps({ claimUrl: "/invite/abc", claimPending: true });
    await openMenu(wrapper);
    expect(wrapper.text()).toContain("New claim link");
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc`);
    expect(wrapper.text()).toContain("Copy");
  });

  it("uses the imported empty subtitle only for unowned athletes without workouts", async () => {
    const { wrapper } = await mountCard({ has_owner: false, workout_count: 0 });
    expect(wrapper.get(".subtitle").text()).toBe("Imported, no rides yet");
    expect(wrapper.text().match(/No account/g)).toHaveLength(1);

    await wrapper.setProps({ athlete: { ...athlete, has_owner: true, workout_count: 0 } });
    expect(wrapper.get(".subtitle").text()).toBe("0 workouts synced");
    expect(wrapper.text()).not.toContain("Imported, no rides yet");
  });

  it("shows empty triage and only live sync status pills", async () => {
    const { wrapper } = await mountCard({
      last_ride_day: null,
      ftp_watts: null,
      ctl: null,
      tsb: null,
      can_sync: false,
      team_id: null,
    });
    expect(wrapper.text()).toContain("No rides synced yet");
    expect(wrapper.text()).not.toContain("No sync source");
    expect(wrapper.text()).not.toContain("Skipped");
    expect(wrapper.text()).toContain("Unassigned");
    expect(wrapper.find(".status").exists()).toBe(false);

    await wrapper.setProps({ syncStatus: "skipped" });
    expect(wrapper.get(".status").text()).toBe("Skipped");
    expect(wrapper.get(".status").attributes("title")).toBe(
      "No sync source or integration permission"
    );
    await wrapper.setProps({ syncStatus: "syncing" });
    expect(wrapper.text()).toContain("Syncing…");
    await wrapper.setProps({ syncStatus: "done" });
    expect(wrapper.text()).toContain("Synced");
    await wrapper.setProps({ syncStatus: "error", syncError: "Cookie expired" });
    expect(wrapper.text()).toContain("Sync failed");
    expect(wrapper.get(".status-failed").attributes("title")).toBe("Cookie expired");
  });
});
