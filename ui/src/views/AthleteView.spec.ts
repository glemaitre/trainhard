import { flushPromises, shallowMount } from "@vue/test-utils";
import { defineComponent, nextTick } from "vue";
import { useRoute } from "vue-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AthleteView from "./AthleteView.vue";
import { usePowerUnit } from "../composables/usePowerUnit";
import ProfilePowerCard from "../components/ProfilePowerCard.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import type { SyncProgressEvent } from "../lib/api";

const apiMock = vi.hoisted(() => ({
  athlete: vi.fn(),
  thresholdHistory: vi.fn(),
  athletePmc: vi.fn(),
  effectiveThresholds: vi.fn(),
  recoveryDays: vi.fn(),
  syncStatus: vi.fn(),
  syncAthleteStream: vi.fn(),
  athletePowerCurve: vi.fn(),
  athleteHrCurve: vi.fn(),
  athleteMap: vi.fn(),
  athleteFtp: vi.fn(),
  athleteDurability: vi.fn(),
  athleteHrMax: vi.fn(),
  athleteHrDistribution: vi.fn(),
}));

vi.mock("../lib/api", () => ({ api: apiMock }));
vi.mock("../lib/auth", async () => {
  const { ref } = await import("vue");
  return {
    currentUser: ref(null),
    viewMode: ref("coach"),
    getViewMode: () => "coach",
    resolveViewMode: () => "coach",
    patchRoles: vi.fn(),
  };
});
vi.mock("../composables/useBreadcrumb", () => ({
  clearCrumb: vi.fn(),
  setCrumb: vi.fn(),
  workspaceCrumbSelects: () => ({}),
}));
vi.mock("../composables/usePowerUnit", async () => {
  const { ref } = await import("vue");
  const perKg = ref(false);
  return { usePowerUnit: () => ({ perKg }) };
});
vi.mock("vue-router", async () => {
  const { reactive } = await import("vue");
  const route = reactive({ query: {} as Record<string, string>, hash: "" });
  return {
    useRoute: () => route,
    useRouter: () => ({
      replace: vi.fn((to: { query?: Record<string, string>; hash?: string }) => {
        route.query = to.query ?? {};
        route.hash = to.hash ?? "";
        return Promise.resolve();
      }),
    }),
  };
});

const WorkspaceLayoutStub = defineComponent({
  props: { action: { type: Object, default: null } },
  emits: ["action"],
  template: `
    <div>
      <button data-testid="sync-action" @click="$emit('action')">{{ action?.label }}</button>
      <slot name="panel-stats" :collapsed="false" />
      <slot />
    </div>
  `,
});

const athleteId = "13ce7507-448e-5483-8843-7ac4fc555398";

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe("AthleteView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useRoute().query = {};
    useRoute().hash = "";
    usePowerUnit().perKg.value = false;
    apiMock.athlete.mockResolvedValue({
      athlete_id: athleteId,
      tp_athlete_id: 4242,
      polar_user_id: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 0,
      settings: null,
      hr_source: null,
      weight_kg: 72.4,
      weight_source: "manual",
    });
    apiMock.thresholdHistory.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 10 });
    apiMock.athletePmc.mockResolvedValue({ points: [], ride_count: 0 });
    apiMock.effectiveThresholds.mockResolvedValue({
      ftp: null,
      map: null,
      hr_max: null,
      weight_kg: null,
    });
    apiMock.recoveryDays.mockResolvedValue([]);
    apiMock.syncStatus.mockResolvedValue({ status: "idle", message: "No sync recorded" });
    apiMock.athletePowerCurve.mockResolvedValue({ points: [], ride_count: 0 });
    apiMock.athleteHrCurve.mockResolvedValue({ points: [], ride_count: 0 });
    apiMock.athleteMap.mockResolvedValue({ points: [], candidates: [] });
    apiMock.athleteFtp.mockResolvedValue({ points: [], fit_points: [] });
    apiMock.athleteDurability.mockResolvedValue({ levels: [], ride_count: 0 });
    apiMock.athleteHrMax.mockResolvedValue({ observed: null, periods: {} });
    apiMock.athleteHrDistribution.mockResolvedValue({ seconds_per_bpm: [], periods: [] });
  });

  it("shows an incomplete button and does not reload after a cut stream", async () => {
    apiMock.syncAthleteStream.mockImplementation(
      (_id: string, onEvent: (event: SyncProgressEvent) => void) => {
        onEvent({ kind: "start", message: "Syncing TrainingPeaks" });
        onEvent({ kind: "item", message: "One workout", current: 1, total: 1 });
        return Promise.resolve();
      }
    );
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });

    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();
    const button = wrapper.find('[data-testid="sync-action"]');
    expect(button.exists()).toBe(true);
    await button.trigger("click");

    await vi.waitFor(() => {
      expect(wrapper.find('[data-testid="sync-action"]').text()).toContain(
        "Sync incomplete: Lost the sync progress"
      );
    });
    expect(apiMock.athlete).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("refetches per-kg charts and watt editor estimates when the unit changes", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();
    apiMock.athletePowerCurve.mockClear();
    apiMock.athleteMap.mockClear();
    apiMock.athleteFtp.mockClear();
    apiMock.athleteDurability.mockClear();

    usePowerUnit().perKg.value = true;

    await vi.waitFor(() => {
      expect(apiMock.athletePowerCurve).toHaveBeenCalled();
      expect(apiMock.athleteMap).toHaveBeenCalledTimes(2);
      expect(apiMock.athleteFtp).toHaveBeenCalledTimes(2);
      expect(apiMock.athleteDurability).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ perKg: true, workUnit: "kj_per_kg" })
      );
    });
    expect(wrapper.getComponent(WorkspaceStatsPane).props("perKg")).toBe(true);
    expect(wrapper.getComponent(WorkspaceStatsPane).props("weightKg")).toBe(72.4);
    expect(apiMock.athletePowerCurve.mock.calls[0][1]).toMatchObject({ perKg: true });
    expect(apiMock.athleteMap.mock.calls.some((call) => call[1]?.perKg === true)).toBe(true);
    expect(apiMock.athleteFtp.mock.calls.some((call) => call[1]?.perKg === true)).toBe(true);
    expect(apiMock.athleteMap.mock.calls.some((call) => call[1]?.perKg == null)).toBe(true);
    expect(apiMock.athleteFtp.mock.calls.some((call) => call[1]?.perKg == null)).toBe(true);
    wrapper.unmount();
  });

  it("does not fetch profile data in Planning and reloads it on return", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();

    useRoute().query.section = "planning";
    await nextTick();
    await flushPromises();
    apiMock.athletePowerCurve.mockClear();
    apiMock.athleteMap.mockClear();
    apiMock.athleteFtp.mockClear();
    apiMock.athleteDurability.mockClear();

    usePowerUnit().perKg.value = true;
    await nextTick();
    await flushPromises();
    expect(apiMock.athletePowerCurve).not.toHaveBeenCalled();
    expect(apiMock.athleteMap).not.toHaveBeenCalled();
    expect(apiMock.athleteFtp).not.toHaveBeenCalled();
    expect(apiMock.athleteDurability).not.toHaveBeenCalled();

    useRoute().query.section = "profile";
    await nextTick();
    await vi.waitFor(() => {
      expect(apiMock.athletePowerCurve).toHaveBeenCalled();
      expect(apiMock.athleteMap).toHaveBeenCalledTimes(2);
      expect(apiMock.athleteFtp).toHaveBeenCalledTimes(2);
      expect(apiMock.athleteDurability).toHaveBeenCalled();
    });
    expect(apiMock.athletePowerCurve.mock.calls[0][1]).toMatchObject({ perKg: true });
    wrapper.unmount();
  });

  it("ignores replies from the previous power unit", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();

    const staleCurve = deferred<unknown>();
    const currentCurve = deferred<unknown>();
    const staleMap = deferred<unknown>();
    const currentMap = deferred<unknown>();
    const staleFtp = deferred<unknown>();
    const currentFtp = deferred<unknown>();
    const staleDurability = deferred<unknown>();
    const currentDurability = deferred<unknown>();
    apiMock.athletePowerCurve.mockImplementation((_id, opts) =>
      opts?.perKg ? staleCurve.promise : currentCurve.promise
    );
    apiMock.athleteMap.mockImplementation((_id, opts) =>
      opts?.perKg ? staleMap.promise : currentMap.promise
    );
    apiMock.athleteFtp.mockImplementation((_id, opts) =>
      opts?.perKg ? staleFtp.promise : currentFtp.promise
    );
    apiMock.athleteDurability.mockImplementation((_id, opts) =>
      opts?.perKg ? staleDurability.promise : currentDurability.promise
    );

    usePowerUnit().perKg.value = true;
    await nextTick();
    usePowerUnit().perKg.value = false;
    await nextTick();

    currentCurve.resolve({ points: [{ duration_s: 60, max_power: 400 }], ride_count: 1 });
    currentMap.resolve({ map_power: 320, fit_points: [], candidates: [] });
    currentFtp.resolve({ ftp_20min: 250, fit_points: [] });
    currentDurability.resolve({ ride_count: 3, levels: [] });
    await flushPromises();

    staleCurve.resolve({ points: [{ duration_s: 60, max_power: 999 }], ride_count: 1 });
    staleMap.resolve({ map_power: 999, fit_points: [], candidates: [] });
    staleFtp.resolve({ ftp_20min: 999, fit_points: [] });
    staleDurability.resolve({ ride_count: 99, levels: [] });
    await flushPromises();

    const card = wrapper.getComponent(ProfilePowerCard);
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(400);
    expect(card.props("ftpChartData")!.ftp_20min).toBe(250);
    expect(card.props("mapChartData")!.map_power).toBe(320);
    expect(card.props("ftpData")!.ftp_20min).toBe(250);
    expect(card.props("mapData")!.map_power).toBe(320);
    expect(card.props("durabilityData")!.ride_count).toBe(3);
    wrapper.unmount();
  });

  it("refetches only the curve whose effort changed", async () => {
    apiMock.athletePowerCurve.mockResolvedValue({
      points: [{ duration_s: 60, max_power: 400, ride_count: 1 }],
      ride_count: 1,
      max_work: 1500,
      history_max_work: 2300,
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athletePowerCurve).toHaveBeenCalled());
    await flushPromises();
    const card = wrapper.getComponent(ProfilePowerCard);
    expect(card.props("powerCurveEffortMax")).toBe(2300);
    expect(card.props("powerCurveMaxWorks")).toEqual({ "pcw-1": 1500 });
    apiMock.athletePowerCurve.mockClear();

    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 500 },
    ]);

    await vi.waitFor(() =>
      expect(apiMock.athletePowerCurve).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ period: "3m", afterKj: 500 })
      )
    );
    expect(apiMock.athletePowerCurve).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("snaps each curve's effort to the new unit on a power-unit switch", async () => {
    apiMock.athletePowerCurve.mockImplementation((_id, opts) =>
      Promise.resolve({
        points: [{ duration_s: 60, max_power: 400, ride_count: 1 }],
        ride_count: 1,
        max_work: opts?.afterKjPerKg != null ? 20 : 1500,
        history_max_work: opts?.afterKjPerKg != null ? 25 : 2300,
      })
    );
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athletePowerCurve).toHaveBeenCalled());
    await flushPromises();
    const card = wrapper.getComponent(ProfilePowerCard);
    apiMock.athletePowerCurve.mockClear();

    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 1500 },
    ]);
    await vi.waitFor(() =>
      expect(apiMock.athletePowerCurve).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ period: "3m", afterKj: 1500 })
      )
    );
    apiMock.athletePowerCurve.mockClear();

    usePowerUnit().perKg.value = true;
    await vi.waitFor(() =>
      expect(apiMock.athletePowerCurve).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ period: "3m", perKg: true, afterKjPerKg: 20 })
      )
    );
    const windows = wrapper.getComponent(ProfilePowerCard).props("powerCurveWindows") as {
      afterWork: number;
    }[];
    expect(windows[0]!.afterWork).toBe(20 * 72.4);
    wrapper.unmount();
  });

  it("refetches durability once when its time of interest changes", async () => {
    apiMock.athleteDurability.mockResolvedValue({ ride_count: 2, levels: [] });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athleteDurability).toHaveBeenCalled());
    await flushPromises();
    expect(apiMock.athleteDurability).toHaveBeenLastCalledWith(
      athleteId,
      expect.objectContaining({ period: "3m", workUnit: "kj", perKg: false })
    );
    apiMock.athleteDurability.mockClear();

    wrapper.getComponent(ProfilePowerCard).vm.$emit("update:durabilityWindow", { preset: "6m" });

    await vi.waitFor(() =>
      expect(apiMock.athleteDurability).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ period: "6m" })
      )
    );
    expect(apiMock.athleteDurability).toHaveBeenCalledTimes(1);
    expect(wrapper.getComponent(ProfilePowerCard).props("durabilityWindow")).toEqual({
      preset: "6m",
    });
    wrapper.unmount();
  });

  it("clears profile power data when switching athletes", async () => {
    const otherId = "other-athlete";
    const nextAthlete = deferred<unknown>();
    const nextDurability = deferred<unknown>();
    const athleteDetail = (id: string) => ({
      athlete_id: id,
      tp_athlete_id: null,
      polar_user_id: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 1,
      settings: null,
      hr_source: null,
      weight_kg: 72.4,
      weight_source: "manual",
      ftp_watts: null,
      map_watts: null,
      ftp_source: null,
      map_source: null,
      thresholds_updated_at: null,
      hr_max_bpm: null,
    });
    apiMock.athlete.mockImplementation((id: string) =>
      id === otherId ? nextAthlete.promise : Promise.resolve(athleteDetail(id))
    );
    apiMock.athleteDurability.mockImplementation((id: string) =>
      id === otherId ? nextDurability.promise : Promise.resolve({ levels: [], ride_count: 4 })
    );
    apiMock.athletePowerCurve.mockImplementation((id: string) =>
      Promise.resolve({
        points: [{ duration_s: 60, max_power: id === otherId ? 350 : 400 }],
        ride_count: 1,
      })
    );
    apiMock.athleteMap.mockImplementation((id: string) =>
      Promise.resolve({
        map_power: id === otherId ? 300 : 320,
        fit_points: [],
        candidates: [],
      })
    );
    apiMock.athleteFtp.mockImplementation((id: string) =>
      Promise.resolve({ ftp_20min: id === otherId ? 230 : 250, fit_points: [] })
    );
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.athleteDurability).toHaveBeenCalled());
    await flushPromises();
    let card = wrapper.getComponent(ProfilePowerCard);
    expect(card.props("durabilityData")?.ride_count).toBe(4);
    expect(card.props("ftpData")?.ftp_20min).toBe(250);
    expect(card.props("mapData")?.map_power).toBe(320);
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(400);

    await wrapper.setProps({ athleteId: otherId });
    await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalledWith(otherId));
    await flushPromises();
    expect(wrapper.findComponent(ProfilePowerCard).exists()).toBe(false);

    nextAthlete.resolve(athleteDetail(otherId));
    await vi.waitFor(() =>
      expect(apiMock.athleteDurability).toHaveBeenCalledWith(otherId, expect.anything())
    );
    await flushPromises();
    card = wrapper.getComponent(ProfilePowerCard);
    expect(card.props("durabilityData")).toBeNull();
    expect(card.props("ftpData")?.ftp_20min).toBe(230);
    expect(card.props("mapData")?.map_power).toBe(300);
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(350);

    nextDurability.resolve({ levels: [], ride_count: 9 });
    await vi.waitFor(() =>
      expect(wrapper.getComponent(ProfilePowerCard).props("durabilityData")?.ride_count).toBe(9)
    );
    wrapper.unmount();
  });
});
