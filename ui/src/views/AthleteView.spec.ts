import { flushPromises, shallowMount } from "@vue/test-utils";
import { defineComponent } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AthleteView from "./AthleteView.vue";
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
vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {}, hash: "" }),
  useRouter: () => ({ replace: vi.fn() }),
}));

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

describe("AthleteView sync streaming", () => {
  beforeEach(() => {
    vi.clearAllMocks();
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
});
