import { nextTick } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  localStorage.clear();
  vi.resetModules();
});

describe("usePowerUnit", () => {
  it("shares the setting and persists it across reloads", async () => {
    const firstModule = await import("./usePowerUnit");
    const first = firstModule.usePowerUnit();
    const second = firstModule.usePowerUnit();

    expect(first.perKg.value).toBe(false);
    first.perKg.value = true;
    await nextTick();

    expect(second.perKg.value).toBe(true);
    expect(localStorage.getItem("trainhard-power-unit")).toBe("W/kg");

    vi.resetModules();
    const reloaded = await import("./usePowerUnit");
    expect(reloaded.usePowerUnit().perKg.value).toBe(true);
  });

  it("stores W when per-kg is switched off", async () => {
    localStorage.setItem("trainhard-power-unit", "W/kg");
    const { usePowerUnit } = await import("./usePowerUnit");
    const { perKg } = usePowerUnit();

    perKg.value = false;
    await nextTick();

    expect(localStorage.getItem("trainhard-power-unit")).toBe("W");
  });
});
