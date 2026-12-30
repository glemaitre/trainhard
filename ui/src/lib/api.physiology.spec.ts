import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchAuthed } from "./auth";
import { api, type LabTestCreatePayload } from "./api";

vi.mock("./auth", () => ({ fetchAuthed: vi.fn() }));

const fetchMock = vi.mocked(fetchAuthed);

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: () => Promise.resolve(body),
  } as Response;
}

describe("physiology API wrappers", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockResolvedValue(jsonResponse({}));
  });

  it("lists, creates, and deletes lab tests with JSON payloads", async () => {
    const payload: LabTestCreatePayload = {
      tested_on: "2026-01-01",
      test_type: "lactate_step",
      stages: [{ power_watts: 100, lactate_mmol_l: 1.2, duration_s: 180 }],
      sprint_delta_lactate_mmol_l: 5.5,
    };
    await api.listLabTests("athlete-1");
    await api.createLabTest("athlete-1", payload);
    await api.deleteLabTest("athlete-1", 7);

    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/athletes/athlete-1/lab-tests");
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/athletes/athlete-1/lab-tests");
    expect(fetchMock.mock.calls[1]?.[1]).toMatchObject({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    expect(fetchMock.mock.calls[2]?.[0]).toBe("/api/athletes/athlete-1/lab-tests/7");
    expect(fetchMock.mock.calls[2]?.[1]).toMatchObject({ method: "DELETE" });
  });

  it("builds physiology-model window and outlier query parameters", async () => {
    await api.athletePhysiologyModel("athlete-1", {
      start: "2026-01-01",
      end: "2026-02-01",
      period: "6m",
      excludeOutliers: false,
    });
    const path = fetchMock.mock.calls[0]?.[0] as string;
    expect(path).toContain("/api/athletes/athlete-1/physiology-model?");
    expect(path).toContain("start=2026-01-01");
    expect(path).toContain("end=2026-02-01");
    expect(path).toContain("period=6m");
    expect(path).toContain("exclude_outliers=false");
  });

  it("uses default and custom W-prime point limits", async () => {
    await api.workoutWPrimeBalance(42);
    await api.workoutWPrimeBalance(42, 50);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/workouts/42/w-prime-balance?max_points=500");
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/workouts/42/w-prime-balance?max_points=50");
  });
});
