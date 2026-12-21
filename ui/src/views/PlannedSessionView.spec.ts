import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  api: { athlete: vi.fn() },
}));

import { useBreadcrumb, clearCrumb } from "../composables/useBreadcrumb";
import { api } from "../lib/api";
import PlannedSessionView from "./PlannedSessionView.vue";

const detailStub = {
  name: "PlannedSessionDetail",
  emits: ["loaded"],
  template: '<div class="detail-stub" />',
};

function factory() {
  return mount(PlannedSessionView, {
    props: { athleteId: "a1", plannedId: "9" },
    global: { stubs: { PlannedSessionDetail: detailStub } },
  });
}

beforeEach(() => {
  vi.mocked(api.athlete).mockResolvedValue({
    athlete_id: "a1",
    first_name: "Jane",
    last_name: "Doe",
  } as never);
});

afterEach(() => {
  clearCrumb();
  vi.clearAllMocks();
});

describe("PlannedSessionView", () => {
  it("puts the athlete and the session name in the breadcrumb", async () => {
    const { crumb } = useBreadcrumb();
    const wrapper = factory();
    await flushPromises();

    wrapper.findComponent(detailStub).vm.$emit("loaded", { snapshot_name: "MAP repeats" });
    await flushPromises();

    expect(crumb.value?.athlete).toMatchObject({
      athleteId: "a1",
      label: "Jane Doe",
      to: "/athletes/a1?section=planning#forecasting",
    });
    expect(crumb.value?.current).toBe("MAP repeats");

    wrapper.unmount();
    expect(crumb.value).toBeNull();
  });
});
