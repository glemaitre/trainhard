import { describe, expect, it } from "vitest";
import { fmtDuration, fmtKm, fmtWatts, sportIcon } from "./format";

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

describe("fmtKm / fmtWatts", () => {
  it("formats metric units", () => {
    expect(fmtKm(12500)).toBe("12.5 km");
    expect(fmtWatts(251.4)).toBe("251 W");
  });
});

describe("sportIcon", () => {
  it("maps known sports and falls back", () => {
    expect(sportIcon("Bike")).toContain("bicycle");
    expect(sportIcon("Unknown")).toBe("fa-solid fa-circle-dot");
  });
});
