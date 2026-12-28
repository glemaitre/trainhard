import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { COMPACT_RIDE_STORAGE_KEY, useCompactRide } from "./useCompactRide";

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("useCompactRide", () => {
  it("defaults to Cards and persists only view, hidden curves, and See more state", () => {
    const first = useCompactRide();
    expect(first.view.value).toBe("cards");
    expect(first.hiddenCurves.value).toEqual([]);
    expect(first.overviewOpen.value).toBe(false);
    expect(first.curvesOpen.value).toBe(false);

    first.view.value = "compact";
    first.hiddenCurves.value = ["power", "hr"];
    first.overviewOpen.value = true;
    first.curvesOpen.value = true;

    expect(JSON.parse(localStorage.getItem(COMPACT_RIDE_STORAGE_KEY)!)).toEqual({
      view: "compact",
      hiddenCurves: ["power", "hr"],
      overviewOpen: true,
      curvesOpen: true,
    });
    const restored = useCompactRide();
    expect(restored.view.value).toBe("compact");
    expect(restored.hiddenCurves.value).toEqual(["power", "hr"]);
    expect(restored.overviewOpen.value).toBe(true);
    expect(restored.curvesOpen.value).toBe(true);
  });

  it("falls back safely for invalid JSON and invalid stored values", () => {
    localStorage.setItem(COMPACT_RIDE_STORAGE_KEY, "not json");
    expect(useCompactRide().view.value).toBe("cards");

    localStorage.setItem(
      COMPACT_RIDE_STORAGE_KEY,
      JSON.stringify({
        view: "invalid",
        hiddenCurves: ["power", "invalid", "power", 4],
        overviewOpen: "yes",
        curvesOpen: true,
      })
    );
    const state = useCompactRide();
    expect(state.view.value).toBe("cards");
    expect(state.hiddenCurves.value).toEqual(["power"]);
    expect(state.overviewOpen.value).toBe(false);
    expect(state.curvesOpen.value).toBe(true);
  });

  it("keeps working when localStorage is unavailable", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("disabled");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("disabled");
    });

    const state = useCompactRide();
    expect(state.view.value).toBe("cards");
    expect(() => {
      state.view.value = "compact";
      state.hiddenCurves.value = ["alt"];
      state.overviewOpen.value = true;
      state.curvesOpen.value = true;
    }).not.toThrow();
  });
});
