import { describe, expect, it } from "vitest";
import {
  addPowerCurveWindow,
  defaultPowerCurveWindows,
  MAX_POWER_CURVE_WINDOWS,
  nextPowerCurveWindow,
  windowIdentity,
} from "./powerCurveWindows";

describe("powerCurveWindows", () => {
  it("adds unused rolling presets first", () => {
    const first = defaultPowerCurveWindows();
    expect(nextPowerCurveWindow(first)).toEqual({ preset: "1m" });
    const second = addPowerCurveWindow(first);
    expect(second).not.toBeNull();
    expect(nextPowerCurveWindow(second!)).toEqual({ preset: "6m" });
  });

  it("refuses a seventh window", () => {
    let windows = defaultPowerCurveWindows();
    for (let i = 0; i < MAX_POWER_CURVE_WINDOWS - 1; i += 1) {
      windows = addPowerCurveWindow(windows) ?? windows;
    }
    expect(windows).toHaveLength(MAX_POWER_CURVE_WINDOWS);
    expect(addPowerCurveWindow(windows)).toBeNull();
  });

  it("keys custom ranges by their bounds", () => {
    expect(windowIdentity({ preset: "custom", start: "2026-01-01", end: "2026-03-31" })).toBe(
      "custom:2026-01-01:2026-03-31"
    );
    expect(windowIdentity({ preset: "3m" })).toBe("3m");
  });
});
