import { DOMWrapper, flushPromises, shallowMount } from "@vue/test-utils";
import { defineComponent, nextTick, type Component } from "vue";
import { useRoute } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AthleteView from "./AthleteView.vue";
import { usePowerUnit } from "../composables/usePowerUnit";
import ProfileHrCard from "../components/ProfileHrCard.vue";
import TimeWindowSelect from "../components/TimeWindowSelect.vue";
import ProfilePowerCard from "../components/ProfilePowerCard.vue";
import ProfilePowerThresholdsCard from "../components/ProfilePowerThresholdsCard.vue";
import ProfileHrThresholdsCard from "../components/ProfileHrThresholdsCard.vue";
import ProfileWeightCard from "../components/ProfileWeightCard.vue";
import PhysiologyCapacityCard from "../components/PhysiologyCapacityCard.vue";
import WorkspaceStatsPane from "../components/WorkspaceStatsPane.vue";
import type { WorkspaceNavItem } from "../components/WorkspaceLayout.vue";
import type {
  LabTestCreatePayload,
  SyncProgressEvent,
  ThresholdEvent,
  ThresholdMetric,
} from "../lib/api";
import { currentUser, type UserSummary } from "../lib/auth";
import AthleteHomeEmpty from "../components/AthleteHomeEmpty.vue";
import SyncProgressLog from "../components/SyncProgressLog.vue";
import InvitationForm from "../components/InvitationForm.vue";
import AthleteSettings from "../components/AthleteSettings.vue";
import ConfirmDialog from "../components/ConfirmDialog.vue";
import AthleteRequests from "../components/AthleteRequests.vue";
import { timeWindowRangeLabels } from "../lib/timeWindow";
import { labTestFixtures, makePhysiologyFixture } from "./components/physiologyFixtures";

const apiMock = vi.hoisted(() => ({
  athlete: vi.fn(),
  editAthlete: vi.fn(),
  deleteThresholdEvent: vi.fn(),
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
  athletePhysiologyModel: vi.fn(),
  listLabTests: vi.fn(),
  createLabTest: vi.fn(),
  deleteLabTest: vi.fn(),
  athleteHrMax: vi.fn(),
  athleteHrDistribution: vi.fn(),
  listInvitations: vi.fn(),
  createInvitation: vi.fn(),
  listCoaches: vi.fn(),
  removeCoach: vi.fn(),
  setCoachIntegrationPermission: vi.fn(),
  clearIntegrationRequest: vi.fn(),
  listReceivedInvitations: vi.fn(),
  acceptInvitationById: vi.fn(),
  declineInvitationById: vi.fn(),
  replaceInvitationLink: vi.fn(),
  deleteInvitation: vi.fn(),
  getCoachTpCredentials: vi.fn(),
  setCoachTpCredentials: vi.fn(),
  getCoachTpAthletes: vi.fn(),
  connectAthleteTrainingPeaks: vi.fn(),
  requestIntegrationAccess: vi.fn(),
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
  props: {
    action: { type: Object, default: null },
    activeTab: { type: String, default: "" },
    activeAnchor: { type: String, default: "" },
    items: { type: Array, default: () => [] },
  },
  emits: ["action"],
  template: `
    <div>
      <span data-testid="active-tab">{{ activeTab }}</span>
      <span data-testid="active-block">{{ activeAnchor }}</span>
      <button data-testid="sync-action" @click="$emit('action')">{{ action?.label }}</button>
      <slot name="panel-stats" :collapsed="false" />
      <slot />
    </div>
  `,
});

const athleteId = "13ce7507-448e-5483-8843-7ac4fc555398";
let athleteResponse: Record<string, unknown>;

async function expandCard(wrapper: ReturnType<typeof shallowMount>, component: Component) {
  await vi.waitFor(() => expect(wrapper.findComponent(component).exists()).toBe(true));
  if (component === ProfilePowerCard || component === ProfileHrCard) return;
  wrapper.findComponent(component).vm.$emit("expanded", true);
}

async function selectDurabilityTab(wrapper: ReturnType<typeof shallowMount>) {
  await vi.waitFor(() => expect(wrapper.findComponent(ProfilePowerCard).exists()).toBe(true));
  wrapper.getComponent(ProfilePowerCard).vm.$emit("view-change", "durability");
}

async function mountLoadedView() {
  const wrapper = shallowMount(AthleteView, {
    props: { athleteId },
    global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
  });
  await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
  await flushPromises();
  return wrapper;
}

function historyEvent(metric: ThresholdMetric, id = 1): ThresholdEvent {
  return {
    id,
    athlete_id: athleteId,
    metric,
    value: 200,
    source: "manual",
    effective_on: "2026-01-01",
    created_at: "2026-01-01T10:00:00Z",
    updated_at: "2026-01-01T10:00:00Z",
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("AthleteView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentUser.value = null;
    useRoute().query = {};
    useRoute().hash = "";
    usePowerUnit().perKg.value = false;
    athleteResponse = {
      athlete_id: athleteId,
      tp_athlete_id: 4242,
      polar_user_id: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 0,
      settings: null,
      hr_source: null,
      ftp_watts: null,
      map_watts: null,
      hr_max_bpm: null,
      thresholds_updated_at: null,
      weight_kg: 72.4,
      weight_source: "manual",
    };
    apiMock.athlete.mockResolvedValue(athleteResponse);
    apiMock.editAthlete.mockImplementation((_id, body) =>
      Promise.resolve({ ...athleteResponse, ...body })
    );
    apiMock.deleteThresholdEvent.mockResolvedValue(undefined);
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
    apiMock.athletePhysiologyModel.mockResolvedValue({
      athlete_id: athleteId,
      start: null,
      end: null,
      period: null,
      ride_count: 0,
      weight_kg: null,
      available: false,
      profile: null,
      observed_points: [],
      decomposition: [],
      durability_curves: [],
      active_lab_tests: [],
      warnings: [],
    });
    apiMock.listLabTests.mockResolvedValue([]);
    apiMock.createLabTest.mockImplementation((_id, body) =>
      Promise.resolve({
        id: 99,
        athlete_id: athleteId,
        ...body,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      })
    );
    apiMock.deleteLabTest.mockResolvedValue(undefined);
    apiMock.athleteHrMax.mockResolvedValue({ observed: null, periods: {} });
    apiMock.athleteHrDistribution.mockResolvedValue({ seconds_per_bpm: [], periods: [] });
    apiMock.listInvitations.mockResolvedValue([]);
    apiMock.getCoachTpCredentials.mockResolvedValue({
      connected: true,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    });
    apiMock.setCoachTpCredentials.mockResolvedValue({
      connected: true,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    });
    apiMock.getCoachTpAthletes.mockResolvedValue([]);
    apiMock.connectAthleteTrainingPeaks.mockResolvedValue({});
    apiMock.requestIntegrationAccess.mockResolvedValue({});
    apiMock.createInvitation.mockResolvedValue({
      invitation_id: "invite-1",
      accept_url: "/invite/abc123",
      raw_token: "abc123",
      expires_at: "2099-01-01T00:00:00Z",
    });
    apiMock.listCoaches.mockResolvedValue([]);
    apiMock.removeCoach.mockResolvedValue(undefined);
    apiMock.setCoachIntegrationPermission.mockImplementation(
      (_athleteId: string, coachUserId: string, allowed: boolean) =>
        Promise.resolve({
          coach_user_id: coachUserId,
          name: "Anna Costa",
          email: "anna@example.com",
          accepted_at: "2026-03-12T10:00:00Z",
          can_manage_integrations: allowed,
          integrations_requested_at: null,
          is_tp_connector: false,
        })
    );
    apiMock.clearIntegrationRequest.mockResolvedValue(undefined);
    apiMock.listReceivedInvitations.mockResolvedValue([]);
    apiMock.acceptInvitationById.mockResolvedValue({ user: owner });
    apiMock.declineInvitationById.mockResolvedValue(undefined);
    apiMock.replaceInvitationLink.mockResolvedValue({
      invitation_id: "invite-1",
      accept_url: "/invite/newtoken",
      raw_token: "newtoken",
      expires_at: "2099-01-01T00:00:00Z",
    });
    apiMock.deleteInvitation.mockResolvedValue(undefined);
  });

  afterEach(() => {
    currentUser.value = null;
    document.body.querySelectorAll(".confirm-dialog").forEach((node) => node.remove());
  });

  const owner: UserSummary = {
    id: "owner-1",
    email: "pat@example.com",
    first_name: "Pat",
    last_name: "Peak",
    email_verified: true,
    is_coach: false,
    is_athlete: true,
    owned_athlete_id: athleteId,
    coach_athlete_ids: [],
  };

  const coachViewer: UserSummary = {
    id: "coach-1",
    email: "coach@example.com",
    first_name: "Coach",
    last_name: "One",
    email_verified: true,
    is_coach: true,
    is_athlete: false,
    owned_athlete_id: null,
    coach_athlete_ids: [athleteId],
  };

  it("shows an incomplete button and reloads after a cut stream", async () => {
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
    expect(apiMock.athlete).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("defaults to Performance and moves threshold editors and weight to Profile", async () => {
    const wrapper = await mountLoadedView();
    const topTabs = (
      wrapper.getComponent(WorkspaceLayoutStub).props("items") as WorkspaceNavItem[]
    ).filter((item) => item.parentKey == null);
    expect(topTabs.map((tab) => tab.key)).toEqual([
      "profile",
      "performance",
      "planning",
      "settings",
    ]);
    expect(topTabs[3]).toMatchObject({
      key: "settings",
      icon: "fa-solid fa-gear",
      iconOnly: true,
      trailing: true,
    });
    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe("performance");
    expect(wrapper.findComponent(ProfilePowerCard).exists()).toBe(true);
    expect(wrapper.findComponent(ProfileHrCard).exists()).toBe(true);
    expect(wrapper.findComponent(PhysiologyCapacityCard).exists()).toBe(false);
    expect(wrapper.findComponent(ProfilePowerThresholdsCard).exists()).toBe(false);
    expect(wrapper.findComponent(ProfileHrThresholdsCard).exists()).toBe(false);
    expect(wrapper.findComponent(ProfileWeightCard).exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Edit in Profile");

    useRoute().query.section = "profile";
    await nextTick();
    await flushPromises();
    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe("profile");
    expect(wrapper.findComponent(PhysiologyCapacityCard).exists()).toBe(true);
    expect(wrapper.findComponent(ProfilePowerThresholdsCard).exists()).toBe(true);
    expect(wrapper.findComponent(ProfileHrThresholdsCard).exists()).toBe(true);
    expect(wrapper.findComponent(ProfileWeightCard).exists()).toBe(true);
    expect(wrapper.findComponent(ProfilePowerCard).exists()).toBe(false);
    expect(wrapper.findComponent(ProfileHrCard).exists()).toBe(false);
    wrapper.unmount();
  });

  it.each([
    { query: { section: "overview" }, hash: "", section: "performance", block: "fitness-status" },
    { query: {}, hash: "#profile-power-curve", section: "performance", block: "power" },
    { query: {}, hash: "#power", section: "performance", block: "power" },
    { query: {}, hash: "#hr", section: "performance", block: "heart-rate" },
    { query: {}, hash: "#weight", section: "profile", block: "weight" },
    { query: {}, hash: "#ftp", section: "profile", block: "power-estimate" },
    { query: { section: "ftp" }, hash: "", section: "profile", block: "power-estimate" },
    {
      query: { section: "power-approach" },
      hash: "",
      section: "profile",
      block: "power-estimate",
    },
  ])("resolves legacy route $query$hash", async ({ query, hash, section, block }) => {
    useRoute().query = query as Record<string, string>;
    useRoute().hash = hash;
    const wrapper = await mountLoadedView();
    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe(section);
    expect(wrapper.get('[data-testid="active-block"]').text()).toBe(block);
    wrapper.unmount();
  });

  it("switches zone references without an effective date and loads new metric histories", async () => {
    useRoute().query.section = "profile";
    const wrapper = await mountLoadedView();
    const powerCard = wrapper.getComponent(ProfilePowerThresholdsCard);
    powerCard.vm.$emit("update:powerZoneReference", "lactate");
    await flushPromises();

    expect(apiMock.editAthlete).toHaveBeenCalledWith(athleteId, {
      power_zone_reference: "lactate",
    });
    expect(apiMock.editAthlete.mock.calls[0][1]).not.toHaveProperty("threshold_effective_on");
    expect(powerCard.props("powerZoneReference")).toBe("lactate");
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lt1_watts", 1, 10);
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lt1_watts", 1, 100);
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lt2_watts", 1, 10);

    const hrCard = wrapper.getComponent(ProfileHrThresholdsCard);
    hrCard.vm.$emit("update:hrZoneReference", "coggan");
    await flushPromises();
    expect(apiMock.editAthlete).toHaveBeenCalledWith(athleteId, { hr_zone_reference: "coggan" });
    expect(apiMock.editAthlete.mock.calls[1][1]).not.toHaveProperty("threshold_effective_on");
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lthr", 1, 10);
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lthr", 1, 100);
    wrapper.unmount();
  });

  it("keeps weight history failures out of Power and HR card state", async () => {
    useRoute().query.section = "profile";
    apiMock.thresholdHistory.mockImplementation((_id, metric) =>
      metric === "weight_kg"
        ? Promise.reject(new Error("weight failed"))
        : Promise.resolve({ items: [], total: 0, page: 1, page_size: 10 })
    );
    const wrapper = await mountLoadedView();
    const weightCard = wrapper.getComponent(ProfileWeightCard);
    await vi.waitFor(() => expect(weightCard.props("error")).toBe("weight failed"));
    await flushPromises();

    const powerCard = wrapper.getComponent(ProfilePowerThresholdsCard);
    const hrCard = wrapper.getComponent(ProfileHrThresholdsCard);
    expect(powerCard.props("historyError")).toBeNull();
    expect(powerCard.props("historyLoading")).toBe(false);
    expect(powerCard.props("error")).toBeNull();
    expect(hrCard.props("historyError")).toBeNull();
    expect(hrCard.props("historyLoading")).toBe(false);
    expect(hrCard.props("error")).toBeNull();
    wrapper.unmount();
  });

  it("keeps reference action errors and history state scoped to their own card", async () => {
    useRoute().query.section = "profile";
    apiMock.editAthlete.mockRejectedValueOnce(new Error("power switch failed"));
    const wrapper = await mountLoadedView();
    const powerCard = wrapper.getComponent(ProfilePowerThresholdsCard);
    const hrCard = wrapper.getComponent(ProfileHrThresholdsCard);

    powerCard.vm.$emit("update:powerZoneReference", "lactate");
    await vi.waitFor(() => expect(powerCard.props("error")).toBe("power switch failed"));
    expect(powerCard.props("historyError")).toBeNull();
    expect(hrCard.props("error")).toBeNull();
    expect(hrCard.props("historyError")).toBeNull();
    expect(hrCard.props("historyLoading")).toBe(false);

    apiMock.editAthlete.mockRejectedValueOnce(new Error("hr switch failed"));
    hrCard.vm.$emit("update:hrZoneReference", "coggan");
    await vi.waitFor(() => expect(hrCard.props("error")).toBe("hr switch failed"));
    expect(powerCard.props("error")).toBe("power switch failed");
    expect(powerCard.props("historyError")).toBeNull();
    expect(powerCard.props("historyLoading")).toBe(false);
    expect(hrCard.props("historyError")).toBeNull();
    expect(hrCard.props("historyLoading")).toBe(false);
    wrapper.unmount();
  });

  it("discards an out-of-order successful reference reply", async () => {
    useRoute().query.section = "profile";
    const first = deferred<unknown>();
    const second = deferred<unknown>();
    apiMock.editAthlete
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    const wrapper = await mountLoadedView();
    const card = wrapper.getComponent(ProfilePowerThresholdsCard);

    card.vm.$emit("update:powerZoneReference", "lactate");
    card.vm.$emit("update:powerZoneReference", "ventilatory");
    second.resolve({ ...athleteResponse, power_zone_reference: "ventilatory" });
    await flushPromises();
    expect(card.props("powerZoneReference")).toBe("ventilatory");

    first.resolve({ ...athleteResponse, power_zone_reference: "lactate" });
    await flushPromises();
    expect(card.props("powerZoneReference")).toBe("ventilatory");
    expect(card.props("error")).toBeNull();
    wrapper.unmount();
  });

  it("discards a stale reference error after the latest selection succeeds", async () => {
    useRoute().query.section = "profile";
    const first = deferred<unknown>();
    const second = deferred<unknown>();
    apiMock.editAthlete
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    const wrapper = await mountLoadedView();
    const card = wrapper.getComponent(ProfilePowerThresholdsCard);

    card.vm.$emit("update:powerZoneReference", "lactate");
    card.vm.$emit("update:powerZoneReference", "ventilatory");
    second.resolve({ ...athleteResponse, power_zone_reference: "ventilatory" });
    await flushPromises();
    first.reject(new Error("stale failure"));
    await flushPromises();

    expect(card.props("powerZoneReference")).toBe("ventilatory");
    expect(card.props("error")).toBeNull();
    wrapper.unmount();
  });

  it("saves threshold payloads and refreshes the athlete, effective values, and changed histories", async () => {
    useRoute().query.section = "profile";
    const wrapper = await mountLoadedView();
    const card = wrapper.getComponent(ProfilePowerThresholdsCard);
    const payload = {
      lt1_watts: 200,
      lt1_watts_source: "manual",
      lt2_watts: 280,
      lt2_watts_source: "manual",
      ftp_watts: 280,
      ftp_source: "manual",
      threshold_effective_on: "2026-01-15",
    };
    card.vm.$emit("save", payload);
    await flushPromises();

    expect(apiMock.editAthlete).toHaveBeenCalledWith(athleteId, payload);
    expect(card.props("anchors")).toMatchObject({ lt1: 200, lt2: 280, ftp: 280 });
    expect(apiMock.effectiveThresholds.mock.calls.length).toBeGreaterThanOrEqual(2);
    for (const metric of ["lt1_watts", "lt2_watts", "ftp"] as const) {
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, metric, 1, 10);
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, metric, 1, 100);
    }
    wrapper.unmount();
  });

  it("deletes an event and refreshes its paginated history and chart events", async () => {
    useRoute().query.section = "profile";
    const wrapper = await mountLoadedView();
    const event = historyEvent("lt1_watts", 42);
    wrapper.getComponent(ProfilePowerThresholdsCard).vm.$emit("delete-history", event);
    await nextTick();
    wrapper.getComponent(ConfirmDialog).vm.$emit("confirm");
    await flushPromises();

    expect(apiMock.deleteThresholdEvent).toHaveBeenCalledWith(athleteId, 42);
    expect(apiMock.athlete).toHaveBeenCalledTimes(2);
    expect(apiMock.effectiveThresholds.mock.calls.length).toBeGreaterThanOrEqual(2);
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lt1_watts", 1, 10);
    expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "lt1_watts", 1, 100);
    wrapper.unmount();
  });

  it("labels every threshold metric in the delete confirmation", async () => {
    useRoute().query.section = "profile";
    const wrapper = await mountLoadedView();
    const card = wrapper.getComponent(ProfilePowerThresholdsCard);
    const labels: [ThresholdMetric, string][] = [
      ["ftp", "FTP"],
      ["map", "MAP"],
      ["hr_max", "HRmax"],
      ["weight_kg", "Weight"],
      ["lthr", "LTHR"],
      ["lt1_watts", "LT1"],
      ["lt1_hr", "LT1 HR"],
      ["lt2_watts", "LT2"],
      ["lt2_hr", "LT2 HR"],
      ["vt1_watts", "VT1"],
      ["vt1_hr", "VT1 HR"],
      ["vt2_watts", "VT2"],
      ["vt2_hr", "VT2 HR"],
    ];
    for (const [metric, label] of labels) {
      card.vm.$emit("delete-history", historyEvent(metric));
      await nextTick();
      expect(wrapper.getComponent(ConfirmDialog).props("message")).toContain(label);
    }
    wrapper.unmount();
  });

  it("refetches per-kg performance charts when the unit changes", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await selectDurabilityTab(wrapper);
    await vi.waitFor(() => expect(apiMock.athleteDurability).toHaveBeenCalled());
    await flushPromises();
    apiMock.athletePowerCurve.mockClear();
    apiMock.athleteMap.mockClear();
    apiMock.athleteFtp.mockClear();
    apiMock.athleteDurability.mockClear();

    usePowerUnit().perKg.value = true;

    await vi.waitFor(() => {
      expect(apiMock.athletePowerCurve).toHaveBeenCalled();
      expect(apiMock.athleteDurability).toHaveBeenCalledWith(
        athleteId,
        expect.objectContaining({ perKg: true, workUnit: "kj_per_kg" })
      );
    });
    expect(apiMock.athleteMap).not.toHaveBeenCalled();
    expect(apiMock.athleteFtp).not.toHaveBeenCalled();
    expect(wrapper.getComponent(WorkspaceStatsPane).props("perKg")).toBe(true);
    expect(wrapper.getComponent(WorkspaceStatsPane).props("weightKg")).toBe(72.4);
    expect(apiMock.athletePowerCurve.mock.calls[0][1]).toMatchObject({ perKg: true });
    wrapper.unmount();
  });

  it("refetches watt estimates per kilogram only while Profile is visible", async () => {
    useRoute().query.section = "profile";
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfilePowerThresholdsCard);
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();
    apiMock.athletePowerCurve.mockClear();
    apiMock.athleteMap.mockClear();
    apiMock.athleteFtp.mockClear();
    apiMock.athleteDurability.mockClear();

    usePowerUnit().perKg.value = true;

    await vi.waitFor(() => {
      expect(apiMock.athleteMap).toHaveBeenCalledTimes(2);
      expect(apiMock.athleteFtp).toHaveBeenCalledTimes(2);
    });
    expect(apiMock.athletePowerCurve).not.toHaveBeenCalled();
    expect(apiMock.athleteDurability).not.toHaveBeenCalled();
    expect(apiMock.athleteMap.mock.calls.some((call) => call[1]?.perKg === true)).toBe(true);
    expect(apiMock.athleteFtp.mock.calls.some((call) => call[1]?.perKg === true)).toBe(true);
    expect(apiMock.athleteMap.mock.calls.some((call) => call[1]?.perKg == null)).toBe(true);
    expect(apiMock.athleteFtp.mock.calls.some((call) => call[1]?.perKg == null)).toBe(true);
    wrapper.unmount();
  });

  it("does not fetch performance data in Planning and reloads it on return", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await selectDurabilityTab(wrapper);
    await vi.waitFor(() => expect(apiMock.athleteDurability).toHaveBeenCalled());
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

    useRoute().query.section = "performance";
    await nextTick();
    await vi.waitFor(() => {
      expect(apiMock.athletePowerCurve).toHaveBeenCalled();
      expect(apiMock.athleteDurability).toHaveBeenCalled();
    });
    expect(apiMock.athleteMap).not.toHaveBeenCalled();
    expect(apiMock.athleteFtp).not.toHaveBeenCalled();
    expect(apiMock.athletePowerCurve.mock.calls[0][1]).toMatchObject({ perKg: true });
    wrapper.unmount();
  });

  it("loads Performance on mount and Profile details only on Profile", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe("performance");
    expect(apiMock.athletePowerCurve).toHaveBeenCalled();
    expect(apiMock.athleteHrCurve).toHaveBeenCalled();
    expect(apiMock.recoveryDays).toHaveBeenCalledTimes(1);
    expect(apiMock.thresholdHistory).not.toHaveBeenCalled();
    expect(apiMock.athleteMap).not.toHaveBeenCalled();
    expect(apiMock.athleteFtp).not.toHaveBeenCalled();
    expect(apiMock.athleteHrMax).not.toHaveBeenCalled();
    expect(apiMock.athleteHrDistribution).not.toHaveBeenCalled();
    expect(apiMock.athleteDurability).not.toHaveBeenCalled();

    useRoute().query.section = "profile";
    await nextTick();
    await expandCard(wrapper, ProfilePowerThresholdsCard);
    await vi.waitFor(() => {
      expect(apiMock.athleteMap).toHaveBeenCalled();
      expect(apiMock.athleteFtp).toHaveBeenCalled();
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "map", 1, 10);
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "map", 1, 100);
    });
    expect(apiMock.thresholdHistory).not.toHaveBeenCalledWith(athleteId, "ftp", 1, 10);
    expect(apiMock.athleteDurability).not.toHaveBeenCalled();

    await expandCard(wrapper, ProfileWeightCard);
    await vi.waitFor(() => {
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "weight_kg", 1, 10);
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "weight_kg", 1, 100);
    });

    await expandCard(wrapper, ProfileHrThresholdsCard);
    await vi.waitFor(() => {
      expect(apiMock.athleteHrMax).toHaveBeenCalled();
      expect(apiMock.athleteHrDistribution).toHaveBeenCalled();
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "hr_max", 1, 10);
      expect(apiMock.thresholdHistory).toHaveBeenCalledWith(athleteId, "hr_max", 1, 100);
    });

    useRoute().query.section = "performance";
    await nextTick();
    await selectDurabilityTab(wrapper);
    await vi.waitFor(() => expect(apiMock.athleteDurability).toHaveBeenCalled());
    wrapper.unmount();
  });

  it("ignores stale estimate replies from the previous power unit", async () => {
    useRoute().query.section = "profile";
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfilePowerThresholdsCard);
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();

    const staleMap = deferred<unknown>();
    const currentMap = deferred<unknown>();
    const staleFtp = deferred<unknown>();
    const currentFtp = deferred<unknown>();
    apiMock.athleteMap.mockImplementation((_id, opts) =>
      opts?.perKg ? staleMap.promise : currentMap.promise
    );
    apiMock.athleteFtp.mockImplementation((_id, opts) =>
      opts?.perKg ? staleFtp.promise : currentFtp.promise
    );

    usePowerUnit().perKg.value = true;
    await nextTick();
    usePowerUnit().perKg.value = false;
    await nextTick();

    currentMap.resolve({ map_power: 320, fit_points: [], candidates: [] });
    currentFtp.resolve({ ftp_20min: 250, fit_points: [] });
    await flushPromises();
    staleMap.resolve({ map_power: 999, fit_points: [], candidates: [] });
    staleFtp.resolve({ ftp_20min: 999, fit_points: [] });
    await flushPromises();

    const card = wrapper.getComponent(ProfilePowerThresholdsCard);
    expect(card.props("ftpChartData")!.ftp_20min).toBe(250);
    expect(card.props("mapChartData")!.map_power).toBe(320);
    expect(card.props("ftpData")!.ftp_20min).toBe(250);
    expect(card.props("mapData")!.map_power).toBe(320);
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
    await expandCard(wrapper, ProfilePowerCard);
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

  it("keeps the previous curve while the next window loads and drops a stale reply", async () => {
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
    await expandCard(wrapper, ProfilePowerCard);
    await vi.waitFor(() => expect(apiMock.athletePowerCurve).toHaveBeenCalled());
    await flushPromises();
    const card = wrapper.getComponent(ProfilePowerCard);

    const sixMonths = deferred<unknown>();
    const oneYear = deferred<unknown>();
    apiMock.athletePowerCurve
      .mockImplementationOnce(() => sixMonths.promise)
      .mockImplementationOnce(() => oneYear.promise);

    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);
    await flushPromises();
    expect(card.props("powerCurveLoading")).toBe(false);
    expect(card.props("powerCurveHasChart")).toBe(true);
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(400);
    // While the curve loads, its old count, max work and chip data are not shown.
    expect(card.props("powerCurveRideCounts")).toEqual({});
    expect(card.props("powerCurveMaxWorks")).toEqual({});
    expect(card.props("powerCurveLoadingIds")).toEqual(["pcw-1"]);

    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "1y" }, color: "--data-brand", afterWork: 0 },
    ]);
    await flushPromises();

    sixMonths.resolve({
      points: [{ duration_s: 60, max_power: 111, ride_count: 1 }],
      ride_count: 1,
      max_work: 1500,
      history_max_work: 2300,
    });
    await flushPromises();
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(400);

    oneYear.resolve({
      points: [{ duration_s: 60, max_power: 222, ride_count: 1 }],
      ride_count: 1,
      max_work: 1500,
      history_max_work: 2300,
    });
    await flushPromises();
    expect(card.props("powerCurveChartWindows")[0].points[0].max_power).toBe(222);
    expect(card.props("powerCurveRideCounts")).toEqual({ "pcw-1": 1 });
    expect(card.props("powerCurveMaxWorks")).toEqual({ "pcw-1": 1500 });
    expect(card.props("powerCurveLoadingIds")).toEqual([]);
    wrapper.unmount();
  });

  it("clears a failed power curve and shows the error in the plot", async () => {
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
    await expandCard(wrapper, ProfilePowerCard);
    await vi.waitFor(() => expect(apiMock.athletePowerCurve).toHaveBeenCalled());
    await flushPromises();
    const card = wrapper.getComponent(ProfilePowerCard);

    apiMock.athletePowerCurve.mockRejectedValueOnce(new Error("power curve failed"));
    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);

    await vi.waitFor(() => expect(card.props("powerCurveError")).toBe("power curve failed"));
    expect(card.props("powerCurveHasChart")).toBe(false);
    expect(card.props("powerCurveChartWindows")[0].points).toEqual([]);
    expect(card.props("powerCurveRideCounts")).toEqual({});
    expect(card.props("powerCurveLoadingIds")).toEqual([]);
    wrapper.unmount();
  });

  it("clears only the failed curve and names it when one of several curves fails", async () => {
    apiMock.athletePowerCurve.mockImplementation((_id, opts) =>
      Promise.resolve({
        points: [
          {
            duration_s: 60,
            max_power: opts?.period === "1y" ? 999 : 400,
            ride_count: 1,
          },
        ],
        ride_count: opts?.period === "1y" ? 12 : 4,
        max_work: 1500,
        history_max_work: 2300,
      })
    );
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfilePowerCard);
    await vi.waitFor(() => expect(apiMock.athletePowerCurve).toHaveBeenCalled());
    await flushPromises();
    const card = wrapper.getComponent(ProfilePowerCard);

    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "pcw-2", window: { preset: "6m" }, color: "--data-sky", afterWork: 0 },
    ]);
    await flushPromises();
    expect(card.props("powerCurveChartWindows")).toHaveLength(2);

    apiMock.athletePowerCurve.mockRejectedValueOnce(new Error("power curve failed"));
    card.vm.$emit("update:powerCurveWindows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
      { id: "pcw-2", window: { preset: "1y" }, color: "--data-sky", afterWork: 0 },
    ]);

    const range = timeWindowRangeLabels({ preset: "1y" });
    await vi.waitFor(() =>
      expect(card.props("powerCurveError")).toBe(
        `from ${range.start} to ${range.end}: power curve failed`
      )
    );
    const chartWindows = card.props("powerCurveChartWindows") as { points: unknown[] }[];
    expect(chartWindows[0]!.points).toHaveLength(1);
    expect(chartWindows[1]!.points).toEqual([]);
    expect(card.props("powerCurveRideCounts")).toEqual({ "pcw-1": 4 });
    wrapper.unmount();
  });

  it("clears the fitness chart and shows the error when its refresh fails", async () => {
    apiMock.athletePmc.mockResolvedValue({
      points: [{ day: "2026-03-08", tss: 40, ctl: 50.2, atl: 54.3, tsb: -4.1 }],
      ride_count: 3,
      tau_ctl: 42,
      tau_atl: 7,
    });
    const ExpandableCardStub = defineComponent({
      template: '<div><slot name="actions"/><slot/><slot name="expandableContent"/></div>',
    });
    const PmcChartStub = defineComponent({
      props: { points: { type: Array, default: () => [] } },
      template:
        '<div class="pmc-stub"><slot name="selectors"/><slot v-if="points.length === 0" name="placeholder"/></div>',
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          ExpandableCard: ExpandableCardStub,
          PmcChart: PmcChartStub,
        },
        renderStubDefaultSlot: true,
      },
    });
    await vi.waitFor(() => expect(apiMock.athletePmc).toHaveBeenCalled());
    await flushPromises();
    const chart = wrapper.getComponent(PmcChartStub);
    expect(chart.props("points")).toHaveLength(1);

    apiMock.athletePmc.mockRejectedValueOnce(new Error("pmc failed"));
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await flushPromises();

    expect(apiMock.athletePmc).toHaveBeenLastCalledWith(
      athleteId,
      expect.objectContaining({ period: "6m" })
    );
    expect(wrapper.getComponent(PmcChartStub).props("points")).toEqual([]);
    expect(wrapper.get(".chart-placeholder").text()).toContain("pmc failed");
    expect(wrapper.get(".chart-placeholder").classes()).toContain("error");
    wrapper.unmount();
  });

  it("keeps the sidebar Fitness, Fatigue and Form after a failed Fitness–Fatigue refresh", async () => {
    apiMock.athletePmc.mockResolvedValue({
      points: [{ day: "2026-03-08", tss: 40, ctl: 50.2, atl: 54.3, tsb: -4.1 }],
      ride_count: 3,
      tau_ctl: 42,
      tau_atl: 7,
    });
    const ExpandableCardStub = defineComponent({
      template: '<div><slot name="actions"/><slot/><slot name="expandableContent"/></div>',
    });
    const PmcChartStub = defineComponent({
      props: { points: { type: Array, default: () => [] } },
      template:
        '<div class="pmc-stub"><slot name="selectors"/><slot v-if="points.length === 0" name="placeholder"/></div>',
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          ExpandableCard: ExpandableCardStub,
          PmcChart: PmcChartStub,
        },
        renderStubDefaultSlot: true,
      },
    });
    await vi.waitFor(() => expect(apiMock.athletePmc).toHaveBeenCalled());
    await flushPromises();
    const stats = () => wrapper.getComponent(WorkspaceStatsPane).props();
    expect(stats().ctl).toBe(50.2);
    expect(stats().atl).toBe(54.3);
    expect(stats().tsb).toBe(-4.1);
    expect(stats().pmcDay).toBe("2026-03-08");

    apiMock.athletePmc.mockRejectedValueOnce(new Error("pmc failed"));
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await flushPromises();

    expect(wrapper.getComponent(PmcChartStub).props("points")).toEqual([]);
    expect(wrapper.get(".chart-placeholder").text()).toContain("pmc failed");
    expect(stats().ctl).toBe(50.2);
    expect(stats().atl).toBe(54.3);
    expect(stats().tsb).toBe(-4.1);
    expect(stats().pmcDay).toBe("2026-03-08");
    wrapper.unmount();
  });

  it("does not carry sidebar PMC values to another athlete", async () => {
    const otherId = "13ce7507-448e-5483-8843-7ac4fc555399";
    const brunoPmc = {
      points: [{ day: "2026-03-08", tss: 40, ctl: 50.2, atl: 54.3, tsb: -4.1 }],
      ride_count: 3,
      tau_ctl: 42,
      tau_atl: 7,
    };
    apiMock.athletePmc.mockResolvedValueOnce(brunoPmc);
    const ExpandableCardStub = defineComponent({
      template: '<div><slot name="actions"/><slot/><slot name="expandableContent"/></div>',
    });
    const PmcChartStub = defineComponent({
      props: { points: { type: Array, default: () => [] } },
      template:
        '<div class="pmc-stub"><slot name="selectors"/><slot v-if="points.length === 0" name="placeholder"/></div>',
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          ExpandableCard: ExpandableCardStub,
          PmcChart: PmcChartStub,
        },
        renderStubDefaultSlot: true,
      },
    });
    await vi.waitFor(() => expect(apiMock.athletePmc).toHaveBeenCalled());
    await flushPromises();
    expect(wrapper.getComponent(WorkspaceStatsPane).props("ctl")).toBe(50.2);

    // A refresh for the first athlete is in flight when the athlete changes.
    const pending = deferred<unknown>();
    apiMock.athletePmc.mockImplementationOnce(() => pending.promise);
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await flushPromises();
    expect(apiMock.athletePmc).toHaveBeenCalledTimes(2);

    const chloeAthlete = deferred<unknown>();
    apiMock.athlete.mockImplementationOnce(() => chloeAthlete.promise);
    const switching = wrapper.setProps({ athleteId: otherId });
    await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalledTimes(2));

    // The previous athlete's answer arrives while the next one is loading.
    pending.resolve(brunoPmc);
    await flushPromises();

    apiMock.athletePmc.mockRejectedValueOnce(new Error("pmc failed"));
    chloeAthlete.resolve({
      athlete_id: otherId,
      tp_athlete_id: null,
      polar_user_id: null,
      first_name: "Chloe",
      last_name: "Dubois",
      email: "chloe@example.com",
      workout_count: 0,
      settings: null,
      hr_source: null,
      weight_kg: 60,
      weight_source: "manual",
    });
    await switching;
    await flushPromises();

    const stats = wrapper.getComponent(WorkspaceStatsPane).props();
    expect(stats.ctl).toBeNull();
    expect(stats.atl).toBeNull();
    expect(stats.tsb).toBeNull();
    expect(stats.pmcDay).toBeNull();
    expect(wrapper.get(".chart-placeholder").text()).toBe("pmc failed");
    wrapper.unmount();
  });

  it("clears a failed heart-rate curve and shows the error", async () => {
    apiMock.athleteHrCurve.mockResolvedValue({
      points: [{ duration_s: 60, max_hr: 180, ride_count: 1 }],
      ride_count: 1,
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfileHrCard);
    await vi.waitFor(() => expect(apiMock.athleteHrCurve).toHaveBeenCalled());
    await flushPromises();
    const hrCard = wrapper.getComponent(ProfileHrCard);

    apiMock.athleteHrCurve.mockRejectedValueOnce(new Error("hr curve failed"));
    hrCard.vm.$emit("update:hrCurveWindows", [
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);

    await vi.waitFor(() => expect(hrCard.props("hrCurveError")).toBe("hr curve failed"));
    expect(hrCard.props("hrCurveHasChart")).toBe(false);
    expect(hrCard.props("hrCurveChartWindows")[0].points).toEqual([]);
    wrapper.unmount();
  });

  it("drops a stale heart-rate reply in the success and failure paths", async () => {
    apiMock.athleteHrCurve.mockResolvedValue({
      points: [{ duration_s: 60, max_hr: 180, ride_count: 1 }],
      ride_count: 34,
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfileHrCard);
    await vi.waitFor(() => expect(apiMock.athleteHrCurve).toHaveBeenCalled());
    await flushPromises();
    const hrCard = wrapper.getComponent(ProfileHrCard);

    const sixMonths = deferred<unknown>();
    const oneYear = deferred<unknown>();
    apiMock.athleteHrCurve
      .mockImplementationOnce(() => sixMonths.promise)
      .mockImplementationOnce(() => oneYear.promise);
    hrCard.vm.$emit("update:hrCurveWindows", [
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);
    hrCard.vm.$emit("update:hrCurveWindows", [
      { id: "pcw-1", window: { preset: "1y" }, color: "--data-brand", afterWork: 0 },
    ]);
    await flushPromises();

    oneYear.resolve({
      points: [{ duration_s: 60, max_hr: 181, ride_count: 67 }],
      ride_count: 67,
    });
    await flushPromises();
    sixMonths.resolve({
      points: [{ duration_s: 60, max_hr: 150, ride_count: 34 }],
      ride_count: 34,
    });
    await flushPromises();
    expect(hrCard.props("hrCurveRideCounts")).toEqual({ "pcw-1": 67 });
    const windows = hrCard.props("hrCurveChartWindows") as {
      points: { max_hr: number }[];
    }[];
    expect(windows[0]!.points[0]!.max_hr).toBe(181);

    // A late failure for an older choice must not overwrite the newer curve.
    const staleFailure = deferred<unknown>();
    const latest = deferred<unknown>();
    apiMock.athleteHrCurve
      .mockImplementationOnce(() => staleFailure.promise)
      .mockImplementationOnce(() => latest.promise);
    hrCard.vm.$emit("update:hrCurveWindows", [
      { id: "pcw-1", window: { preset: "6m" }, color: "--data-brand", afterWork: 0 },
    ]);
    hrCard.vm.$emit("update:hrCurveWindows", [
      { id: "pcw-1", window: { preset: "3m" }, color: "--data-brand", afterWork: 0 },
    ]);
    await flushPromises();
    latest.resolve({
      points: [{ duration_s: 60, max_hr: 182, ride_count: 18 }],
      ride_count: 18,
    });
    await flushPromises();
    staleFailure.reject(new Error("stale hr failure"));
    await flushPromises();
    expect(hrCard.props("hrCurveError")).toBeNull();
    expect(hrCard.props("hrCurveRideCounts")).toEqual({ "pcw-1": 18 });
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
    await expandCard(wrapper, ProfilePowerCard);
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
    await selectDurabilityTab(wrapper);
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

  it("clears profile estimate data when switching athletes", async () => {
    const otherId = "other-athlete";
    const nextAthlete = deferred<unknown>();
    const nextMap = deferred<unknown>();
    const nextFtp = deferred<unknown>();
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
    apiMock.athleteMap.mockImplementation((id: string) =>
      id === otherId
        ? nextMap.promise
        : Promise.resolve({ map_power: 320, fit_points: [], candidates: [] })
    );
    apiMock.athleteFtp.mockImplementation((id: string) =>
      id === otherId ? nextFtp.promise : Promise.resolve({ ftp_20min: 250, fit_points: [] })
    );
    useRoute().query.section = "profile";
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await expandCard(wrapper, ProfilePowerThresholdsCard);
    await vi.waitFor(() => expect(apiMock.athleteFtp).toHaveBeenCalled());
    await flushPromises();
    let card = wrapper.getComponent(ProfilePowerThresholdsCard);
    expect(card.props("ftpData")?.ftp_20min).toBe(250);
    expect(card.props("mapData")?.map_power).toBe(320);

    await wrapper.setProps({ athleteId: otherId });
    await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalledWith(otherId));
    await flushPromises();
    expect(wrapper.findComponent(ProfilePowerThresholdsCard).exists()).toBe(false);

    nextAthlete.resolve(athleteDetail(otherId));
    await vi.waitFor(() =>
      expect(wrapper.findComponent(ProfilePowerThresholdsCard).exists()).toBe(true)
    );
    card = wrapper.getComponent(ProfilePowerThresholdsCard);
    expect(card.props("ftpData")).toBeNull();
    expect(card.props("mapData")).toBeNull();

    nextFtp.resolve({ ftp_20min: 230, fit_points: [] });
    nextMap.resolve({ map_power: 300, fit_points: [], candidates: [] });
    await vi.waitFor(() => {
      expect(card.props("ftpData")?.ftp_20min).toBe(230);
      expect(card.props("mapData")?.map_power).toBe(300);
    });
    wrapper.unmount();
  });

  it("loads recovery profile data on mount without expanding the card", async () => {
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.recoveryDays).toHaveBeenCalledTimes(1));
    expect(apiMock.recoveryDays).toHaveBeenCalledWith(
      athleteId,
      expect.any(String),
      expect.any(String)
    );
    wrapper.unmount();
  });

  it("shows A8 to the owner when the workspace has no workouts", async () => {
    currentUser.value = owner;
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: { WorkspaceLayout: WorkspaceLayoutStub, AthleteHomeEmpty: false },
      },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    expect(wrapper.findComponent(AthleteHomeEmpty).exists()).toBe(true);
    expect(wrapper.text()).toContain("No rides yet");
    wrapper.unmount();
  });

  it("hides A8 when the workspace has workouts or when a coach opens it", async () => {
    currentUser.value = owner;
    apiMock.athlete.mockResolvedValue({
      athlete_id: athleteId,
      tp_athlete_id: null,
      polar_user_id: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 3,
      settings: null,
      hr_source: null,
      ftp_watts: null,
      map_watts: null,
      hr_max_bpm: null,
      thresholds_updated_at: null,
      weight_kg: 72.4,
      weight_source: "manual",
    });
    const withWorkouts = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();
    expect(withWorkouts.findComponent(AthleteHomeEmpty).exists()).toBe(false);
    withWorkouts.unmount();

    apiMock.athlete.mockResolvedValue({
      athlete_id: athleteId,
      tp_athlete_id: null,
      polar_user_id: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 0,
      settings: null,
      hr_source: null,
      ftp_watts: null,
      map_watts: null,
      hr_max_bpm: null,
      thresholds_updated_at: null,
      weight_kg: 72.4,
      weight_source: "manual",
    });
    currentUser.value = coachViewer;
    const coachOpened = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();
    expect(coachOpened.findComponent(AthleteHomeEmpty).exists()).toBe(false);
    coachOpened.unmount();
  });

  it("shows A7 and hides A8 while a sync runs", async () => {
    currentUser.value = owner;
    apiMock.syncStatus.mockResolvedValue({
      status: "running",
      message: "Syncing",
      current: 214,
      total: 562,
    });
    apiMock.syncAthleteStream.mockImplementation(
      (_id: string, onEvent: (event: SyncProgressEvent) => void) => {
        onEvent({
          kind: "item",
          message: "One workout",
          integration: "TrainingPeaks",
          current: 214,
          total: 562,
        });
        return new Promise<void>(() => {});
      }
    );
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          AthleteHomeEmpty: false,
          SyncProgressLog: false,
        },
      },
    });
    await vi.waitFor(() =>
      expect(wrapper.findComponent(SyncProgressLog).props("current")).toBe(214)
    );
    await flushPromises();

    const log = wrapper.findComponent(SyncProgressLog);
    expect(log.props("open")).toBe(true);
    expect(log.props("running")).toBe(true);
    expect(log.props("total")).toBe(562);
    expect(wrapper.text()).toContain("214 of 562 workouts. You can leave this page.");
    expect(wrapper.findComponent(AthleteHomeEmpty).exists()).toBe(false);
    wrapper.unmount();
  });

  it("sends Connect rides to the TrainingPeaks connect in settings", async () => {
    currentUser.value = owner;
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: { WorkspaceLayout: WorkspaceLayoutStub, AthleteHomeEmpty: false },
      },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect rides")!
      .trigger("click");
    await flushPromises();

    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe("settings");
    expect(useRoute().query.section).toBe("settings");
    wrapper.unmount();
  });

  it("sends Plan a workout to the planning calendar", async () => {
    currentUser.value = owner;
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: { WorkspaceLayout: WorkspaceLayoutStub, AthleteHomeEmpty: false },
      },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Plan a workout")!
      .trigger("click");
    await flushPromises();

    expect(wrapper.get('[data-testid="active-tab"]').text()).toBe("planning");
    expect(useRoute().query.section).toBe("planning");
    wrapper.unmount();
  });

  it("opens InvitationForm from A8 and shows the created link", async () => {
    currentUser.value = owner;
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          AthleteHomeEmpty: false,
          InvitationForm: false,
          CopyLink: false,
        },
      },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Invite a coach")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.findComponent(InvitationForm).exists()).toBe(true);
    await wrapper.get('input[type="email"]').setValue("coach@example.com");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiMock.createInvitation).toHaveBeenCalledWith({
      kind: "athlete_invites_coach",
      invitee_email: "coach@example.com",
      can_manage_integrations: false,
    });
    expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
    wrapper.unmount();
  });
  it("connects TrainingPeaks from A8 for an athlete with no stored cookie", async () => {
    currentUser.value = owner;
    const baseAthlete = {
      athlete_id: athleteId,
      tp_athlete_id: null,
      tp_connected_by: null,
      polar_user_id: null,
      polar_configured: false,
      polar_connected_at: null,
      polar_last_synced_at: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 0,
      settings: null,
      settings_synced_at: null,
      last_workout_synced_at: null,
      ftp_watts: null,
      map_watts: null,
      ftp_source: null,
      map_source: null,
      hr_max_bpm: null,
      hr_source: null,
      weight_kg: 72.4,
      weight_source: "manual",
      thresholds_updated_at: null,
      can_manage_integrations: true,
      integrations_requested_at: null,
    };
    const connectedAthlete = {
      ...baseAthlete,
      tp_athlete_id: 5151,
      tp_connected_by: { display_name: "Sam Spin", is_caller: true },
    };
    apiMock.athlete.mockReset();
    apiMock.athlete.mockResolvedValueOnce(baseAthlete).mockResolvedValue(connectedAthlete);
    apiMock.getCoachTpCredentials.mockResolvedValue({
      connected: false,
      set_at: null,
      last_used_at: null,
      tp_user_id: null,
      tp_user_email: null,
    });
    apiMock.getCoachTpAthletes.mockResolvedValue([
      {
        tp_athlete_id: 4242,
        first_name: "Pat",
        last_name: "Peak",
        email: "pat@tp.test",
        workspace_id: null,
        coached_by_me: false,
      },
      {
        tp_athlete_id: 5151,
        first_name: "Sam",
        last_name: "Spin",
        email: "sam@tp.test",
        workspace_id: null,
        coached_by_me: false,
      },
    ]);
    apiMock.connectAthleteTrainingPeaks.mockResolvedValue(connectedAthlete);
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: {
          WorkspaceLayout: WorkspaceLayoutStub,
          AthleteHomeEmpty: false,
          AthleteSettings: false,
          ExpandableCard: false,
          WelcomeTpConnectStep: false,
          TpRosterPicker: false,
        },
      },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect rides")!
      .trigger("click");
    await flushPromises();
    expect(wrapper.findComponent(AthleteSettings).exists()).toBe(true);
    expect(wrapper.findComponent(AthleteSettings).props("hasTpCookie")).toBe(false);

    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Connect to TrainingPeaks")!
      .trigger("click");
    await flushPromises();
    expect(apiMock.getCoachTpAthletes).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("Production_tpAuth cookie");
    expect(wrapper.getComponent(AthleteSettings).findAll("h1")).toHaveLength(0);
    expect(wrapper.getComponent(AthleteSettings).get(".welcome-tp-connect-step h2").text()).toBe(
      "Connect TrainingPeaks"
    );

    await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
    await wrapper.get(".cookie-form").trigger("submit");
    await flushPromises();
    expect(apiMock.setCoachTpCredentials).toHaveBeenCalledWith("abcdefghijkl");
    expect(apiMock.getCoachTpAthletes).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain("Pat Peak");
    expect(wrapper.text()).toContain("Sam Spin");

    await wrapper.findAll('input[type="radio"]')[1].setValue(true);
    await wrapper.get(".connect-form").trigger("submit");
    await flushPromises();
    expect(apiMock.connectAthleteTrainingPeaks).toHaveBeenCalledWith(athleteId, 5151);
    await vi.waitFor(() => expect(wrapper.text()).toContain("Connected"));
    expect(wrapper.text()).toContain("Disconnect");
    wrapper.unmount();
  });

  it("does not show the roles card on the athlete profile", async () => {
    currentUser.value = owner;
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub } },
    });
    await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
    await flushPromises();

    expect(wrapper.find("#block-roles").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Save roles");
    wrapper.unmount();
  });

  it("renders the compact mobile stats strip on the Profile tab", async () => {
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
      ftp_watts: 250,
      map_watts: 320,
      hr_max_bpm: null,
      thresholds_updated_at: null,
      weight_kg: 72.4,
      weight_source: "manual",
    });
    apiMock.athletePmc.mockResolvedValue({
      points: [{ day: "2026-03-08", tss: 40, ctl: 50.2, atl: 54.3, tsb: -4.1 }],
      ride_count: 3,
      tau_ctl: 42,
      tau_atl: 7,
    });
    const wrapper = shallowMount(AthleteView, {
      props: { athleteId },
      global: {
        stubs: { WorkspaceLayout: WorkspaceLayoutStub, WorkspaceStatsPane: false },
      },
    });
    await vi.waitFor(() => expect(apiMock.athletePmc).toHaveBeenCalled());
    await flushPromises();

    const strip = wrapper.get('[data-testid="mobile-stats"]');
    const text = strip.text();
    expect(text).toContain("FTP");
    expect(text).toContain("250 W");
    expect(text).toContain("MAP");
    expect(text).toContain("320 W");
    expect(text).toContain("CTL");
    expect(text).toContain("50.2");
    expect(text).toContain("ATL");
    expect(text).toContain("54.3");
    expect(text).toContain("TSB");
    expect(strip.get(".value.negative").text()).toBe("-4.1");
    wrapper.unmount();
  });

  it("loads physiology lazily and reloads when the window changes", async () => {
    const wrapper = await mountLoadedView();
    expect(apiMock.athletePhysiologyModel).not.toHaveBeenCalled();

    useRoute().query.section = "profile";
    await nextTick();
    await flushPromises();
    expect(apiMock.athletePhysiologyModel).toHaveBeenCalledTimes(1);
    expect(apiMock.listLabTests).toHaveBeenCalledTimes(1);

    wrapper.getComponent(PhysiologyCapacityCard).vm.$emit("update:window", { preset: "6m" });
    await flushPromises();
    expect(apiMock.athletePhysiologyModel).toHaveBeenCalledTimes(2);
    expect(apiMock.athletePhysiologyModel).toHaveBeenLastCalledWith(
      athleteId,
      expect.objectContaining({ period: "6m", excludeOutliers: true })
    );
    wrapper.unmount();
  });

  it("discards stale physiology responses", async () => {
    const first = deferred<ReturnType<typeof makePhysiologyFixture>>();
    const second = deferred<ReturnType<typeof makePhysiologyFixture>>();
    apiMock.athletePhysiologyModel.mockReset();
    apiMock.athletePhysiologyModel
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    const wrapper = await mountLoadedView();

    useRoute().query.section = "profile";
    await nextTick();
    await vi.waitFor(() => expect(apiMock.athletePhysiologyModel).toHaveBeenCalledTimes(1));
    wrapper.getComponent(PhysiologyCapacityCard).vm.$emit("update:window", { preset: "6m" });
    await vi.waitFor(() => expect(apiMock.athletePhysiologyModel).toHaveBeenCalledTimes(2));

    const newer = makePhysiologyFixture(2);
    const older = makePhysiologyFixture(1);
    second.resolve(newer);
    await flushPromises();
    first.resolve(older);
    await flushPromises();
    expect(wrapper.getComponent(PhysiologyCapacityCard).props("model")?.profile).toMatchObject({
      calibration_level: 2,
      calibration_label: "Threshold-anchored",
    });
    wrapper.unmount();
  });

  it("refreshes physiology after threshold and lab mutations", async () => {
    const wrapper = await mountLoadedView();
    useRoute().query.section = "profile";
    await nextTick();
    await flushPromises();
    await vi.waitFor(() => expect(apiMock.athletePhysiologyModel).toHaveBeenCalled());
    apiMock.athletePhysiologyModel.mockClear();
    apiMock.listLabTests.mockClear();

    wrapper.getComponent(ProfilePowerThresholdsCard).vm.$emit("save", { ftp_watts: 301 });
    await flushPromises();
    expect(apiMock.editAthlete).toHaveBeenCalledWith(athleteId, { ftp_watts: 301 });
    expect(apiMock.athletePhysiologyModel).toHaveBeenCalled();

    const card = wrapper.getComponent(PhysiologyCapacityCard);
    const payload: LabTestCreatePayload = {
      tested_on: "2026-01-01",
      test_type: "cpet",
      stages: [
        { power_watts: 100, vo2_ml_min: 1500 },
        { power_watts: 200, vo2_ml_min: 2500 },
      ],
      vo2_max_ml_min: 4000,
    };
    card.vm.$emit("create-lab-test", payload);
    await flushPromises();
    expect(apiMock.createLabTest).toHaveBeenCalledWith(athleteId, payload);
    expect(apiMock.listLabTests).toHaveBeenCalled();

    card.vm.$emit("delete-lab-test", labTestFixtures[0]);
    await nextTick();
    const dialogs = wrapper.findAllComponents(ConfirmDialog);
    dialogs[dialogs.length - 1].vm.$emit("confirm");
    await flushPromises();
    expect(apiMock.deleteLabTest).toHaveBeenCalledWith(athleteId, 1);
    wrapper.unmount();
  });

  it("routes physiology apply errors and busy state only to the physiology card", async () => {
    const wrapper = await mountLoadedView();
    useRoute().query.section = "profile";
    await nextTick();
    await flushPromises();
    const pending = deferred<Record<string, unknown>>();
    apiMock.editAthlete.mockReturnValueOnce(pending.promise);
    const card = wrapper.getComponent(PhysiologyCapacityCard);

    card.vm.$emit("apply-thresholds", { ftp_watts: 301 });
    await nextTick();
    expect(card.props("applyingThresholds")).toBe(true);
    pending.reject(new Error("Physiology PATCH failed"));
    await flushPromises();

    expect(card.props("applyingThresholds")).toBe(false);
    expect(card.props("actionError")).toBe("Physiology PATCH failed");
    expect(wrapper.getComponent(ProfilePowerThresholdsCard).props("error")).toBeNull();
    wrapper.unmount();
  });

  describe("AthleteView coaching screens", () => {
    const linkedCoach = {
      coach_user_id: "coach-1",
      name: "Anna Costa",
      email: "anna@example.com",
      accepted_at: "2026-03-12T10:00:00Z",
      can_manage_integrations: false,
      integrations_requested_at: null,
      is_tp_connector: false,
    };

    const coachingRequest = {
      id: "request-1",
      kind: "coach_invites_athlete" as const,
      inviter_name: "Anna Costa",
      inviter_email: "anna@example.com",
      athlete_display: null,
      is_claim: false,
      expires_at: "2099-01-01T00:00:00Z",
      can_manage_integrations: false,
    };

    const owner: UserSummary = {
      id: "owner-1",
      email: "pat@example.com",
      first_name: "Pat",
      last_name: "Peak",
      email_verified: true,
      is_coach: false,
      is_athlete: true,
      owned_athlete_id: athleteId,
      coach_athlete_ids: [],
    };

    const coachViewer: UserSummary = {
      id: "coach-1",
      email: "anna@example.com",
      first_name: "Anna",
      last_name: "Costa",
      email_verified: true,
      is_coach: true,
      is_athlete: false,
      owned_athlete_id: null,
      coach_athlete_ids: [athleteId],
    };

    function mountSettings() {
      useRoute().query = { section: "settings" };
      return shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            teleport: false,
            WorkspaceLayout: WorkspaceLayoutStub,
            CoachesCard: false,
            ExpandableCard: false,
            ConfirmDialog: false,
            InvitationForm: false,
            CopyLink: false,
            ToggleField: false,
            AthleteSettings: true,
          },
        },
      });
    }

    function mountHome() {
      return shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            AthleteRequests: false,
            AthleteHomeEmpty: false,
            ToggleField: false,
          },
        },
      });
    }

    it("invites a coach from the Coaches card with the toggle off by default", async () => {
      currentUser.value = owner;
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Invite a coach")!
        .trigger("click");
      await flushPromises();
      expect(wrapper.findComponent(InvitationForm).exists()).toBe(true);
      const checkbox = wrapper.get('.invite-panel input[type="checkbox"]');
      expect((checkbox.element as HTMLInputElement).checked).toBe(false);
      await wrapper.get('.invite-panel input[type="email"]').setValue("ben@example.com");
      await wrapper.get(".invite-panel form").trigger("submit");
      await flushPromises();

      expect(apiMock.createInvitation).toHaveBeenCalledWith({
        kind: "athlete_invites_coach",
        invitee_email: "ben@example.com",
        can_manage_integrations: false,
      });
      expect(wrapper.text()).toContain(`${window.location.origin}/invite/abc123`);
      expect(apiMock.listInvitations).toHaveBeenCalledTimes(2);
      wrapper.unmount();
    });

    it("handles a pending coach invitation with a new link and cancel", async () => {
      currentUser.value = owner;
      const expiresAt = new Date(Date.now() + 6 * 86_400_000 - 60_000).toISOString();
      apiMock.listInvitations.mockResolvedValue([
        {
          id: "invite-1",
          kind: "athlete_invites_coach",
          athlete_id: athleteId,
          invitee_email: "ben@example.com",
          expires_at: expiresAt,
          accepted_at: null,
          declined_at: null,
          can_manage_integrations: false,
        },
      ]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listInvitations).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("ben@example.com");
      expect(wrapper.text()).toContain("Invited, expires in 6 days");

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "New link")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.replaceInvitationLink).toHaveBeenCalledWith("invite-1");
      expect(wrapper.text()).toContain(`${window.location.origin}/invite/newtoken`);

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Cancel")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.deleteInvitation).toHaveBeenCalledWith("invite-1");
      expect(wrapper.text()).not.toContain("ben@example.com");
      wrapper.unmount();
    });

    it("removes a declined sent invitation with its Remove action", async () => {
      currentUser.value = owner;
      apiMock.listInvitations.mockResolvedValue([
        {
          id: "invite-2",
          kind: "athlete_invites_coach",
          athlete_id: athleteId,
          invitee_email: "tom@example.com",
          expires_at: "2099-01-01T00:00:00Z",
          accepted_at: null,
          declined_at: "2026-03-01T10:00:00Z",
          can_manage_integrations: false,
        },
      ]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listInvitations).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("tom@example.com");
      expect(wrapper.text()).toContain("Declined");
      expect(wrapper.findAll("button").some((b) => b.text() === "New link")).toBe(false);
      expect(wrapper.findAll("button").some((b) => b.text() === "Cancel")).toBe(false);
      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Remove")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.deleteInvitation).toHaveBeenCalledWith("invite-2");
      expect(wrapper.text()).not.toContain("tom@example.com");
      wrapper.unmount();
    });

    it("keeps New link and Cancel on an expired sent invitation", async () => {
      currentUser.value = owner;
      apiMock.listInvitations.mockResolvedValue([
        {
          id: "invite-expired",
          kind: "athlete_invites_coach",
          athlete_id: athleteId,
          invitee_email: "old@example.com",
          expires_at: "2000-01-01T00:00:00Z",
          accepted_at: null,
          declined_at: null,
          can_manage_integrations: false,
        },
      ]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listInvitations).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("Invited, expired");
      expect(wrapper.findAll("button").some((b) => b.text() === "New link")).toBe(true);
      expect(wrapper.findAll("button").some((b) => b.text() === "Cancel")).toBe(true);
      wrapper.unmount();
    });

    it("sends one request and disables New link and Cancel while they run", async () => {
      currentUser.value = owner;
      apiMock.listInvitations.mockResolvedValue([
        {
          id: "invite-1",
          kind: "athlete_invites_coach",
          athlete_id: athleteId,
          invitee_email: "ben@example.com",
          expires_at: "2099-01-01T00:00:00Z",
          accepted_at: null,
          declined_at: null,
          can_manage_integrations: false,
        },
      ]);
      const linkRequest = deferred<{
        invitation_id: string;
        accept_url: string;
        raw_token: string;
        expires_at: string;
      }>();
      apiMock.replaceInvitationLink.mockReturnValue(linkRequest.promise);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listInvitations).toHaveBeenCalled());
      await flushPromises();

      const newLink = () => wrapper.findAll("button").find((b) => b.text() === "New link")!;
      await newLink().trigger("click");
      await nextTick();
      expect(newLink().attributes("disabled")).toBeDefined();
      await newLink().trigger("click");
      expect(apiMock.replaceInvitationLink).toHaveBeenCalledTimes(1);

      linkRequest.resolve({
        invitation_id: "invite-1",
        accept_url: "/invite/newtoken",
        raw_token: "newtoken",
        expires_at: "2099-01-01T00:00:00Z",
      });
      await flushPromises();

      const deleteRequest = deferred<void>();
      apiMock.deleteInvitation.mockReturnValue(deleteRequest.promise);
      const cancel = () => wrapper.findAll("button").find((b) => b.text() === "Cancel")!;
      await cancel().trigger("click");
      await nextTick();
      expect(cancel().attributes("disabled")).toBeDefined();
      await cancel().trigger("click");
      expect(apiMock.deleteInvitation).toHaveBeenCalledTimes(1);

      deleteRequest.resolve();
      await flushPromises();
      expect(wrapper.text()).not.toContain("ben@example.com");
      wrapper.unmount();
    });

    it("reverts the permission switch when the update fails", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([{ ...linkedCoach }]);
      apiMock.setCoachIntegrationPermission.mockRejectedValue(
        new Error("Could not update the integration permission")
      );
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      const checkbox = () => wrapper.get(".coach-permission input[type='checkbox']");
      expect((checkbox().element as HTMLInputElement).checked).toBe(false);
      await checkbox().setValue(true);
      await flushPromises();

      expect(wrapper.text()).toContain("Could not update the integration permission");
      expect((checkbox().element as HTMLInputElement).checked).toBe(false);
      wrapper.unmount();
    });

    it("switches the integration permission on and off and renders the result", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([{ ...linkedCoach }]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      const checkbox = () => wrapper.get(".coach-permission input[type='checkbox']");
      expect((checkbox().element as HTMLInputElement).checked).toBe(false);

      await checkbox().setValue(true);
      await flushPromises();
      expect(apiMock.setCoachIntegrationPermission).toHaveBeenCalledWith(
        athleteId,
        "coach-1",
        true
      );
      expect((checkbox().element as HTMLInputElement).checked).toBe(true);

      await checkbox().setValue(false);
      await flushPromises();
      expect(apiMock.setCoachIntegrationPermission).toHaveBeenLastCalledWith(
        athleteId,
        "coach-1",
        false
      );
      expect((checkbox().element as HTMLInputElement).checked).toBe(false);
      wrapper.unmount();
    });

    it("removes a coach after confirmation and omits the TrainingPeaks warning for a non-connector", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([{ ...linkedCoach, is_tp_connector: false }]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Remove")!
        .trigger("click");
      await flushPromises();
      expect(document.body.textContent).toContain("Remove Anna Costa as your coach?");
      expect(document.body.textContent).toContain(
        "Anna Costa loses access now. Your rides and plans stay."
      );
      expect(document.body.textContent).not.toContain("TrainingPeaks syncs through");

      const confirm = Array.from(document.body.querySelectorAll("button")).find(
        (b) => b.textContent?.trim() === "Remove Anna Costa"
      );
      await new DOMWrapper(confirm!).trigger("click");
      await flushPromises();
      expect(apiMock.removeCoach).toHaveBeenCalledWith(athleteId, "coach-1");
      expect(wrapper.text()).not.toContain("Anna Costa");
      wrapper.unmount();
    });

    it("warns that TrainingPeaks sync stops when removing the connector", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([{ ...linkedCoach, is_tp_connector: true }]);
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Remove")!
        .trigger("click");
      await flushPromises();
      expect(document.body.textContent).toContain(
        "TrainingPeaks syncs through Anna Costa's account and will stop until you connect your own."
      );

      const keep = Array.from(document.body.querySelectorAll("button")).find(
        (b) => b.textContent?.trim() === "Keep Anna Costa"
      );
      await new DOMWrapper(keep!).trigger("click");
      await flushPromises();
      expect(apiMock.removeCoach).not.toHaveBeenCalled();
      wrapper.unmount();
    });

    it("shows the server message when removing a coach returns 409", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([{ ...linkedCoach }]);
      apiMock.removeCoach.mockRejectedValue(
        new Error("The athlete must claim this workspace before its last coach can leave")
      );
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Remove")!
        .trigger("click");
      await flushPromises();
      const confirm = Array.from(document.body.querySelectorAll("button")).find(
        (b) => b.textContent?.trim() === "Remove Anna Costa"
      );
      await new DOMWrapper(confirm!).trigger("click");
      await flushPromises();

      expect(wrapper.text()).toContain(
        "The athlete must claim this workspace before its last coach can leave"
      );
      wrapper.unmount();
    });

    it("hides claim invitations from the home request list", async () => {
      currentUser.value = owner;
      apiMock.listReceivedInvitations.mockResolvedValue([
        {
          ...coachingRequest,
          id: "claim-1",
          is_claim: true,
          athlete_display: null,
        },
      ]);
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.listReceivedInvitations).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).not.toContain("wants to coach you");
      wrapper.unmount();
    });

    it("accepts a coaching request with the integration toggle on", async () => {
      currentUser.value = owner;
      apiMock.listReceivedInvitations.mockResolvedValue([coachingRequest]);
      apiMock.listCoaches.mockResolvedValueOnce([]).mockResolvedValue([{ ...linkedCoach }]);
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.listReceivedInvitations).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("Anna Costa wants to coach you");
      expect(wrapper.text()).toContain("anna@example.com");
      await wrapper.get(".athlete-requests input[type='checkbox']").setValue(true);
      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Accept Anna Costa")!
        .trigger("click");
      await flushPromises();

      expect(apiMock.acceptInvitationById).toHaveBeenCalledWith("request-1", true);
      expect(apiMock.listCoaches).toHaveBeenCalledTimes(2);
      expect(wrapper.text()).not.toContain("wants to coach you");
      wrapper.unmount();
    });

    it("declines a coaching request and removes it from the home", async () => {
      currentUser.value = owner;
      apiMock.listReceivedInvitations.mockResolvedValue([coachingRequest]);
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.listReceivedInvitations).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Decline")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.declineInvitationById).toHaveBeenCalledWith("request-1");
      expect(apiMock.listCoaches).toHaveBeenCalledTimes(2);
      expect(wrapper.text()).not.toContain("wants to coach you");
      wrapper.unmount();
    });

    it("allows an integration permission request", async () => {
      currentUser.value = owner;
      const requesting = {
        ...linkedCoach,
        integrations_requested_at: "2026-03-20T10:00:00Z",
      };
      apiMock.listCoaches.mockResolvedValue([requesting]);
      apiMock.setCoachIntegrationPermission.mockResolvedValue({
        ...requesting,
        can_manage_integrations: true,
        integrations_requested_at: null,
      });
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("Anna Costa wants to manage your integrations");
      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Allow")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.setCoachIntegrationPermission).toHaveBeenCalledWith(
        athleteId,
        "coach-1",
        true
      );
      expect(wrapper.text()).not.toContain("wants to manage your integrations");
      wrapper.unmount();
    });

    it("clears an integration permission request with Not now", async () => {
      currentUser.value = owner;
      apiMock.listCoaches.mockResolvedValue([
        { ...linkedCoach, integrations_requested_at: "2026-03-20T10:00:00Z" },
      ]);
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.listCoaches).toHaveBeenCalled());
      await flushPromises();

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Not now")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.clearIntegrationRequest).toHaveBeenCalledWith(athleteId, "coach-1");
      expect(wrapper.text()).not.toContain("wants to manage your integrations");
      wrapper.unmount();
    });

    it("hides the Coaches card when a coach opens the athlete's settings", async () => {
      currentUser.value = coachViewer;
      const wrapper = mountSettings();
      await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.find("#block-coaches").exists()).toBe(false);
      expect(wrapper.text()).not.toContain("Invite a coach");
      expect(wrapper.text()).not.toContain("Pending invitations");
      expect(apiMock.listCoaches).not.toHaveBeenCalled();
      expect(apiMock.listInvitations).not.toHaveBeenCalled();
      wrapper.unmount();
    });

    it("shows no requests on a workspace a coach opens", async () => {
      currentUser.value = coachViewer;
      apiMock.listReceivedInvitations.mockResolvedValue([coachingRequest]);
      apiMock.listCoaches.mockResolvedValue([
        { ...linkedCoach, integrations_requested_at: "2026-03-20T10:00:00Z" },
      ]);
      const wrapper = mountHome();
      await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.findComponent(AthleteRequests).exists()).toBe(false);
      expect(wrapper.text()).not.toContain("wants to coach you");
      expect(wrapper.text()).not.toContain("wants to manage your integrations");
      expect(apiMock.listReceivedInvitations).not.toHaveBeenCalled();
      expect(apiMock.listCoaches).not.toHaveBeenCalled();
      wrapper.unmount();
    });
  });

  describe("AthleteView integration permission and reconnect", () => {
    const baseAthlete = {
      athlete_id: athleteId,
      tp_athlete_id: 4242,
      tp_connected_by: null,
      polar_user_id: null,
      polar_configured: false,
      polar_connected_at: null,
      polar_last_synced_at: null,
      first_name: "Pat",
      last_name: "Peak",
      email: "pat@example.com",
      workout_count: 2,
      settings: null,
      settings_synced_at: null,
      last_workout_synced_at: null,
      ftp_watts: null,
      map_watts: null,
      ftp_source: null,
      map_source: null,
      hr_max_bpm: null,
      hr_source: null,
      weight_kg: 72.4,
      weight_source: "manual",
      thresholds_updated_at: null,
      can_manage_integrations: true,
      integrations_requested_at: null,
    };

    function mountSettingsView() {
      useRoute().query = { section: "settings" };
      return shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            AthleteSettings: false,
            ExpandableCard: false,
            CoachesCard: true,
          },
        },
      });
    }

    it("shows View only and hides Sync for a coach without permission, then shows Asked today", async () => {
      currentUser.value = coachViewer;
      const notConnected = {
        ...baseAthlete,
        tp_athlete_id: null,
        polar_configured: true,
        can_manage_integrations: false,
      };
      apiMock.athlete.mockResolvedValue(notConnected);
      const now = new Date().toISOString();
      apiMock.requestIntegrationAccess.mockResolvedValue({
        ...notConnected,
        integrations_requested_at: now,
      });
      const wrapper = mountSettingsView();
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("View only");
      expect(wrapper.find('[data-testid="sync-action"]').text()).not.toContain("Sync all");
      expect(wrapper.text()).not.toContain("Connect to TrainingPeaks");
      expect(wrapper.text()).not.toContain("Disconnect");

      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Ask for permission")!
        .trigger("click");
      await flushPromises();
      expect(apiMock.requestIntegrationAccess).toHaveBeenCalledWith(athleteId);
      await vi.waitFor(() => expect(wrapper.text()).toContain("Asked today"));
      expect(
        wrapper
          .findAll("button")
          .find((b) => b.text() === "Asked today")!
          .attributes("disabled")
      ).toBeDefined();
      wrapper.unmount();
    });

    it("keeps the sync and connect actions for a coach with permission", async () => {
      currentUser.value = coachViewer;
      apiMock.athlete.mockResolvedValue({ ...baseAthlete, can_manage_integrations: true });
      const wrapper = mountSettingsView();
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.find('[data-testid="sync-action"]').text()).toContain("Sync all integrations");
      expect(wrapper.text()).toContain("Sync activities");
      expect(wrapper.text()).toContain("Disconnect");
      expect(wrapper.text()).not.toContain("View only");
      wrapper.unmount();
    });

    it("shows E1 with Reconnect to the connector and opens the cookie step", async () => {
      currentUser.value = owner;
      apiMock.athlete.mockResolvedValue({
        ...baseAthlete,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true, needs_reconnect: true },
      });
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            AthleteSettings: false,
            ExpandableCard: false,
            TpReconnectCard: false,
            WelcomeTpConnectStep: false,
          },
        },
      });
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("TrainingPeaks needs a new cookie");
      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Reconnect")!
        .trigger("click");
      await flushPromises();
      expect(wrapper.findComponent(AthleteSettings).props("reconnectRequest")).toBe(1);
      expect(wrapper.text()).toContain("Production_tpAuth cookie");
      wrapper.unmount();
    });

    it("names the connector for a non-connector viewer without Reconnect", async () => {
      currentUser.value = coachViewer;
      apiMock.athlete.mockResolvedValue({
        ...baseAthlete,
        can_manage_integrations: true,
        tp_connected_by: { display_name: "Anna Costa", is_caller: false, needs_reconnect: true },
      });
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            ExpandableCard: false,
            TpReconnectCard: false,
          },
        },
      });
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("Anna Costa must reconnect TrainingPeaks");
      expect(wrapper.findAll("button").some((b) => b.text() === "Reconnect")).toBe(false);
      wrapper.unmount();
    });

    it("shows a skipped TrainingPeaks sync message from the SSE stream", async () => {
      currentUser.value = owner;
      apiMock.athlete.mockResolvedValue({ ...baseAthlete, tp_athlete_id: 4242 });
      apiMock.syncAthleteStream.mockImplementation(
        (_id: string, onEvent: (event: SyncProgressEvent) => void) => {
          onEvent({
            kind: "item",
            message: "Sam Coach must reconnect TrainingPeaks to sync.",
            integration: "TrainingPeaks",
            trainingpeaks_error: "Sam Coach must reconnect TrainingPeaks to sync.",
          } as SyncProgressEvent);
          onEvent({ kind: "done", message: "Done.", integration: "Polar" });
          return Promise.resolve();
        }
      );
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub, AthleteSettings: true } },
      });
      await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
      await flushPromises();

      await wrapper.get('[data-testid="sync-action"]').trigger("click");
      await flushPromises();
      await vi.waitFor(() =>
        expect(wrapper.text()).toContain("Sam Coach must reconnect TrainingPeaks to sync.")
      );
      wrapper.unmount();
    });

    it("hides Connect and Polar Connect for a view-only coach of a not-connected workspace", async () => {
      currentUser.value = coachViewer;
      apiMock.athlete.mockResolvedValue({
        ...baseAthlete,
        tp_athlete_id: null,
        polar_configured: true,
        polar_user_id: null,
        can_manage_integrations: false,
      });
      const wrapper = mountSettingsView();
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("View only");
      expect(wrapper.text()).not.toContain("Connect to TrainingPeaks");
      expect(wrapper.text()).not.toContain("Connect Polar");
      expect(wrapper.text()).not.toContain("Link this workspace to a TrainingPeaks athlete");
      wrapper.unmount();
    });

    it("clears E1 after saving a Reconnect cookie", async () => {
      currentUser.value = owner;
      apiMock.athlete.mockReset();
      const rejected = {
        ...baseAthlete,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true, needs_reconnect: true },
      };
      const cleared = {
        ...baseAthlete,
        tp_connected_by: { display_name: "Pat Peak", is_caller: true, needs_reconnect: false },
      };
      apiMock.athlete.mockResolvedValueOnce(rejected).mockResolvedValue(cleared);
      apiMock.getCoachTpCredentials.mockResolvedValue({
        connected: true,
        set_at: null,
        last_used_at: null,
        tp_user_id: null,
        tp_user_email: null,
        needs_reconnect: true,
      });
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            AthleteSettings: false,
            ExpandableCard: false,
            TpReconnectCard: false,
            WelcomeTpConnectStep: false,
          },
        },
      });
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();

      expect(wrapper.text()).toContain("TrainingPeaks needs a new cookie");
      await wrapper
        .findAll("button")
        .find((b) => b.text() === "Reconnect")!
        .trigger("click");
      await flushPromises();
      await wrapper.get('input[type="text"]').setValue("abcdefghijkl");
      await wrapper.get(".cookie-form").trigger("submit");
      await flushPromises();
      expect(apiMock.setCoachTpCredentials).toHaveBeenCalledWith("abcdefghijkl");
      await vi.waitFor(() =>
        expect(wrapper.text()).not.toContain("TrainingPeaks needs a new cookie")
      );
      wrapper.unmount();
    });

    it("reloads the detail and shows E1 right after a failed sync", async () => {
      currentUser.value = owner;
      const initial = {
        ...baseAthlete,
        tp_athlete_id: 4242,
        tp_connected_by: {
          display_name: "Pat Peak",
          is_caller: true,
          needs_reconnect: false,
        },
      };
      const rejected = {
        ...initial,
        tp_connected_by: {
          display_name: "Pat Peak",
          is_caller: true,
          needs_reconnect: true,
        },
      };
      apiMock.athlete.mockReset();
      apiMock.athlete.mockResolvedValueOnce(initial).mockResolvedValue(rejected);
      apiMock.syncAthleteStream.mockImplementation(
        (_id: string, onEvent: (e: SyncProgressEvent) => void) => {
          onEvent({ kind: "error", message: "Cookie rejected. Paste a fresh cookie." });
          return Promise.resolve();
        }
      );
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: {
          stubs: {
            WorkspaceLayout: WorkspaceLayoutStub,
            ExpandableCard: false,
            TpReconnectCard: false,
            AthleteSettings: true,
          },
        },
      });
      await vi.waitFor(() => expect(apiMock.athlete).toHaveBeenCalled());
      await flushPromises();
      expect(wrapper.text()).not.toContain("TrainingPeaks needs a new cookie");

      await wrapper.get('[data-testid="sync-action"]').trigger("click");
      await vi.waitFor(() => expect(wrapper.text()).toContain("TrainingPeaks needs a new cookie"));
      expect(apiMock.athlete).toHaveBeenCalledTimes(2);
      wrapper.unmount();
    });

    it("clears a skipped TrainingPeaks sync notice after a later success", async () => {
      currentUser.value = owner;
      apiMock.athlete.mockResolvedValue({ ...baseAthlete, tp_athlete_id: 4242 });
      apiMock.syncAthleteStream
        .mockImplementationOnce((_id: string, onEvent: (e: SyncProgressEvent) => void) => {
          onEvent({
            kind: "item",
            message: "Sam must reconnect TrainingPeaks.",
            trainingpeaks_error: "Sam must reconnect TrainingPeaks.",
          } as SyncProgressEvent);
          onEvent({ kind: "done", message: "Done.", integration: "Polar" });
          return Promise.resolve();
        })
        .mockImplementationOnce((_id: string, onEvent: (e: SyncProgressEvent) => void) => {
          onEvent({ kind: "done", message: "Done.", integration: "TrainingPeaks" });
          return Promise.resolve();
        });
      const wrapper = shallowMount(AthleteView, {
        props: { athleteId },
        global: { stubs: { WorkspaceLayout: WorkspaceLayoutStub, AthleteSettings: true } },
      });
      await vi.waitFor(() => expect(apiMock.syncStatus).toHaveBeenCalled());
      await flushPromises();
      await wrapper.get('[data-testid="sync-action"]').trigger("click");
      await vi.waitFor(() => expect(wrapper.text()).toContain("Sam must reconnect TrainingPeaks."));
      await wrapper.get('[data-testid="sync-action"]').trigger("click");
      await vi.waitFor(() =>
        expect(wrapper.text()).not.toContain("Sam must reconnect TrainingPeaks.")
      );
      wrapper.unmount();
    });
  });
});
