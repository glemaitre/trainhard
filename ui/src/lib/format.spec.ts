import { describe, expect, it } from "vitest";
import {
  fmtActivityWhen,
  fmtDecimal,
  fmtDuration,
  fmtKm,
  fmtMeters,
  fmtWatts,
  sportIcon,
} from "./format";

describe("fmtDuration", () => {
  it("returns an em dash for missing values", () => {
    expect(fmtDuration(null)).toBe("—");
    expect(fmtDuration(undefined)).toBe("—");
  });

  it("formats minutes and hours", () => {
    expect(fmtDuration(90 / 3600)).toBe("1:30");
    expect(fmtDuration(1.5)).toBe("1h30");
  });
});

describe("fmtDecimal", () => {
  it("keeps integers whole and does not drop fractional digits", () => {
    expect(fmtDecimal(null)).toBe("—");
    expect(fmtDecimal(3)).toBe("3");
    expect(fmtDecimal(1.7)).toBe("1.7");
    expect(fmtDecimal(13.2)).toBe("13.2");
    expect(fmtDecimal(-2.45)).toBe("-2.45");
  });
});

describe("fmtKm / fmtWatts / fmtMeters", () => {
  it("formats metric units", () => {
    expect(fmtKm(12500)).toBe("12.5 km");
    expect(fmtWatts(251.4)).toBe("251 W");
    expect(fmtMeters(300.4)).toBe("300 m");
    expect(fmtMeters(null)).toBe("—");
  });
});

describe("fmtActivityWhen", () => {
  it("includes the local start time when one is recorded", () => {
    const label = fmtActivityWhen("2026-08-19T05:26:00", "2026-08-19");
    expect(label).toContain("2026");
    expect(label).toContain("5:26");
  });

  it("falls back to the day alone, and to nothing without a day", () => {
    const label = fmtActivityWhen(null, "2026-08-19");
    expect(label).toContain("2026");
    expect(label).not.toContain(":");
    expect(fmtActivityWhen(null, null)).toBe("");
  });
});

describe("sportIcon", () => {
  it("maps known sports and falls back", () => {
    expect(sportIcon("Bike")).toContain("bicycle");
    expect(sportIcon("Unknown")).toBe("fa-solid fa-circle-dot");
  });
});
