import { mount } from "@vue/test-utils";
import { Line } from "vue-chartjs";
import { describe, expect, it, vi } from "vitest";
import type { ThresholdEvent, ThresholdHistoryPage } from "../lib/api";
import ProfileWeightCard from "./ProfileWeightCard.vue";
import TimeWindowSelect from "./TimeWindowSelect.vue";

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

const events: ThresholdEvent[] = [
  {
    id: 1,
    athlete_id: "a1",
    metric: "weight_kg",
    value: 73.1,
    source: "manual",
    effective_on: "2026-01-15",
    created_at: "2026-01-15T10:00:00Z",
    updated_at: "2026-01-15T10:00:00Z",
  },
  {
    id: 2,
    athlete_id: "a1",
    metric: "weight_kg",
    value: 72.4,
    source: "manual",
    effective_on: "2026-06-15",
    created_at: "2026-06-15T10:00:00Z",
    updated_at: "2026-06-15T10:00:00Z",
  },
];

const history: ThresholdHistoryPage = {
  items: [...events].reverse(),
  total: events.length,
  page: 1,
  page_size: 10,
};

function mountCard(overrides: Partial<InstanceType<typeof ProfileWeightCard>["$props"]> = {}) {
  return mount(ProfileWeightCard, {
    props: {
      storedWeight: 72.4,
      window: { preset: "custom", start: "2026-01-01", end: "2026-12-31" },
      events,
      history,
      ...overrides,
    },
  });
}

describe("ProfileWeightCard", () => {
  it("shows the current weight and filters the step chart to the time of interest", async () => {
    const wrapper = mountCard();

    expect(wrapper.get(".pill").text()).toBe("Weight 72.4 kg");
    const chart = wrapper.getComponent(Line);
    expect(chart.props("data").datasets[0].data).toHaveLength(2);
    expect(chart.props("data").datasets[0].stepped).toBe("after");

    await wrapper.setProps({
      window: { preset: "custom", start: "2026-06-01", end: "2026-06-30" },
    });
    expect(wrapper.getComponent(Line).props("data").datasets[0].data).toEqual([
      { x: Date.parse("2026-06-15T00:00:00Z"), y: 72.4 },
    ]);
  });

  it("emits save and delete events from the details", async () => {
    const wrapper = mountCard();
    await wrapper.get(".more").trigger("click");

    await wrapper.get('[aria-label="Weight (kg)"]').setValue("71.8");
    await wrapper.get('[aria-label="Weight effective date"]').setValue("2026-07-01");
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        weight_kg: 71.8,
        weight_source: "manual",
        threshold_effective_on: "2026-07-01",
      },
    ]);

    await wrapper.get('button[aria-label^="Delete Weight entry"]').trigger("click");
    expect(wrapper.emitted("delete-history")?.[0]).toEqual([events[1]]);
  });

  it("rounds weight to one decimal on save", async () => {
    const wrapper = mountCard();
    await wrapper.get(".more").trigger("click");

    await wrapper.get('[aria-label="Weight (kg)"]').setValue("72.4701");
    await wrapper.get(".save").trigger("click");

    expect(wrapper.emitted("save")?.[0]?.[0]).toMatchObject({ weight_kg: 72.5 });
  });

  it("emits time-window changes and warns when weight is not set", async () => {
    const wrapper = mountCard({
      storedWeight: null,
      events: [],
      history: { ...history, items: [], total: 0 },
    });

    expect(wrapper.get(".pill").text()).toBe("Weight not set");
    expect(wrapper.get(".pill .warn").attributes("title")).toContain("Weight is not set");

    await wrapper.get('[aria-label="Time of interest"]').trigger("click");
    wrapper.getComponent(TimeWindowSelect).vm.$emit("update:modelValue", { preset: "6m" });
    await wrapper.vm.$nextTick();
    expect(wrapper.emitted("update:window")?.[0]).toEqual([{ preset: "6m" }]);
  });
});
