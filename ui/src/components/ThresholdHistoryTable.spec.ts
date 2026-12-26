import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { ThresholdEvent } from "../lib/api";
import ThresholdHistoryTable from "./ThresholdHistoryTable.vue";

const events: ThresholdEvent[] = [
  {
    id: 2,
    athlete_id: "a1",
    metric: "map",
    value: 400,
    source: "estimate",
    effective_on: "2026-08-01",
    created_at: "2026-08-02T10:00:00Z",
    updated_at: "2026-08-02T10:00:00Z",
  },
  {
    id: 1,
    athlete_id: "a1",
    metric: "ftp",
    value: 310,
    source: "ftp_20min",
    effective_on: "2026-08-01",
    created_at: "2026-08-02T10:00:00Z",
    updated_at: "2026-08-02T10:00:00Z",
  },
];

describe("ThresholdHistoryTable", () => {
  it("renders entries and emits pagination", async () => {
    const wrapper = mount(ThresholdHistoryTable, {
      props: {
        items: events,
        total: 12,
        page: 1,
        pageSize: 10,
        loading: false,
        error: null,
        deletingId: null,
      },
    });

    expect(wrapper.text()).toContain("400 W");
    expect(wrapper.text()).toContain("310 W");
    expect(wrapper.text()).toContain("1–2 of 12 entries");
    await wrapper.get('button[aria-label="Next history page"]').trigger("click");
    expect(wrapper.emitted("page")?.[0]).toEqual([2]);
  });

  it("labels weight entries in kilograms", () => {
    const wrapper = mount(ThresholdHistoryTable, {
      props: {
        items: [{ ...events[0], metric: "weight_kg", value: 72.4 }],
        total: 1,
        page: 1,
        pageSize: 10,
        loading: false,
        error: null,
        deletingId: null,
      },
    });

    expect(wrapper.text()).toContain("72.4 kg");
    expect(wrapper.find('button[aria-label^="Delete Weight entry"]').exists()).toBe(true);
  });

  it("formats FTP and MAP history with the current weight", () => {
    const wrapper = mount(ThresholdHistoryTable, {
      props: {
        items: events,
        total: 2,
        page: 1,
        pageSize: 10,
        loading: false,
        error: null,
        deletingId: null,
        perKg: true,
        weightKg: 50,
      },
    });

    expect(wrapper.text()).toContain("8.00 W/kg");
    expect(wrapper.text()).toContain("6.20 W/kg");
  });

  it("emits the selected entry for deletion", async () => {
    const wrapper = mount(ThresholdHistoryTable, {
      props: {
        items: events,
        total: 2,
        page: 1,
        pageSize: 10,
        loading: false,
        error: null,
        deletingId: null,
      },
    });

    await wrapper.get('button[aria-label^="Delete MAP entry"]').trigger("click");
    expect(wrapper.emitted("delete")?.[0]).toEqual([events[0]]);
  });
});
