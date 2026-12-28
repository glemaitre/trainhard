import { nextTick } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  localStorage.clear();
  vi.resetModules();
});

describe("useWorkspaceStats", () => {
  it("opens by default, shares the disclosure state, and persists it across reloads", async () => {
    const firstModule = await import("./useWorkspaceStats");
    const first = firstModule.useWorkspaceStats();
    const second = firstModule.useWorkspaceStats();

    expect(first.statsOpen.value).toBe(true);
    first.statsOpen.value = false;
    await nextTick();

    expect(second.statsOpen.value).toBe(false);
    expect(localStorage.getItem("trainhard-workspace-stats-open")).toBe("false");

    vi.resetModules();
    const reloaded = await import("./useWorkspaceStats");
    expect(reloaded.useWorkspaceStats().statsOpen.value).toBe(false);
  });

  it("stores the collapsed state", async () => {
    localStorage.setItem("trainhard-workspace-stats-open", "true");
    const { useWorkspaceStats } = await import("./useWorkspaceStats");
    const { statsOpen } = useWorkspaceStats();

    expect(statsOpen.value).toBe(true);
    statsOpen.value = false;
    await nextTick();

    expect(localStorage.getItem("trainhard-workspace-stats-open")).toBe("false");
  });
});
