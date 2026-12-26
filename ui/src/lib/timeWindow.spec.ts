import { describe, expect, it } from "vitest";
import {
  addDaysIso,
  timeWindowBounds,
  timeWindowFromTo,
  timeWindowLabel,
  timeWindowParams,
} from "./timeWindow";

describe("timeWindowParams", () => {
  it("sends a period for presets", () => {
    expect(timeWindowParams({ preset: "6m" })).toEqual({ period: "6m" });
  });

  it("sends bounds for a month, which the endpoints have no shortcut for", () => {
    const params = timeWindowParams({ preset: "1m" });

    expect(params.period).toBeUndefined();
    expect(params).toEqual(timeWindowBounds({ preset: "1m" }));
    expect(addDaysIso(params.start!, 28)).toBe(params.end);
  });

  it("sends explicit bounds for a complete custom range", () => {
    expect(timeWindowParams({ preset: "custom", start: "2026-01-01", end: "2026-03-31" })).toEqual({
      start: "2026-01-01",
      end: "2026-03-31",
    });
  });

  it("sends nothing while a custom range is incomplete", () => {
    expect(timeWindowParams({ preset: "custom", start: "2026-01-01" })).toEqual({});
    expect(timeWindowParams({ preset: "custom", start: "2026-04-01", end: "2026-03-31" })).toEqual(
      {}
    );
  });

  it("ignores a half-typed year such as 0202", () => {
    expect(timeWindowParams({ preset: "custom", start: "0202-01-01", end: "2026-03-31" })).toEqual(
      {}
    );
  });
});

describe("timeWindowLabel", () => {
  it("names presets", () => {
    expect(timeWindowLabel({ preset: "1y" })).toBe("Last 12 months");
    expect(timeWindowLabel({ preset: "1m" })).toBe("Last month");
  });

  it("falls back to the preset name until the range is complete", () => {
    expect(timeWindowLabel({ preset: "custom" })).toBe("Custom range");
  });

  it("spells out a complete range", () => {
    const label = timeWindowLabel({ preset: "custom", start: "2026-01-01", end: "2026-03-31" });
    expect(label).toContain("2026");
    expect(label).toContain("–");
  });
});

describe("timeWindowFromTo", () => {
  it("names a custom range as from–to", () => {
    expect(timeWindowFromTo({ preset: "custom", start: "2026-01-01", end: "2026-03-31" })).toMatch(
      /^from .+ to .+$/
    );
  });

  it("resolves a rolling preset to calendar bounds", () => {
    expect(timeWindowFromTo({ preset: "3m" })).toMatch(/^from .+ to .+$/);
  });
});
