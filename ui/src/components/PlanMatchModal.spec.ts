import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import PlanMatchModal from "./PlanMatchModal.vue";
import type { MatchAmbiguity } from "../lib/api";

const ambiguities: MatchAmbiguity[] = [
  {
    day: "2026-08-01",
    plans: [
      { id: 1, title: "Plan A", tss: 80 },
      { id: 2, title: "Plan B", tss: 40 },
    ],
    workouts: [{ id: 9000001, title: "Easy spin", tss: 45 }],
  },
];

describe("PlanMatchModal", () => {
  it("lists candidates and posts the chosen pair", async () => {
    const linkPlan = vi.fn().mockResolvedValue(undefined);
    const wrapper = mount(PlanMatchModal, {
      props: { ambiguities, linkPlan },
    });
    const chips = wrapper.findAll(".chip");
    await chips[0].trigger("click");
    await chips[2].trigger("click");
    await wrapper.get(".primary").trigger("click");
    await flushPromises();
    expect(linkPlan).toHaveBeenCalledWith(1, 9000001);
  });
});
