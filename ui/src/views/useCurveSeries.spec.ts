import { flushPromises } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { PowerCurveWindow } from "../lib/powerCurveWindows";
import { useCurveSeries, type CurveSeriesOptions } from "./useCurveSeries";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

const threeMonths: PowerCurveWindow = {
  id: "pcw-1",
  window: { preset: "3m" },
  color: "--data-brand",
  afterWork: 0,
};
const sixMonths: PowerCurveWindow = {
  id: "pcw-2",
  window: { preset: "6m" },
  color: "--data-sky",
  afterWork: 0,
};

function setup<T>(
  fetchCurve: CurveSeriesOptions<T>["fetchCurve"],
  extra: Partial<CurveSeriesOptions<T>> = {}
) {
  return useCurveSeries<T>({
    sourceId: () => "athlete-1",
    fetchCurve,
    ...extra,
  });
}

describe("useCurveSeries", () => {
  it("only fetches changed or new windows and keeps unchanged data", async () => {
    const fetchCurve = vi.fn().mockResolvedValue({ points: [1] });
    const curves = setup(fetchCurve);
    await curves.loadAll();
    expect(fetchCurve).toHaveBeenCalledTimes(1);

    fetchCurve.mockClear();
    curves.windows.value = [threeMonths, sixMonths];
    await flushPromises();

    expect(curves.series.value[0]!.data).toEqual({ points: [1] });
    expect(fetchCurve).toHaveBeenCalledTimes(1);
    expect(fetchCurve.mock.calls[0]![1]).toMatchObject({ period: "6m" });
  });

  it("keeps the previous curve while loading and drops stale replies", async () => {
    const first = deferred<{ points: number[] }>();
    const second = deferred<{ points: number[] }>();
    const fetchCurve = vi
      .fn()
      .mockResolvedValueOnce({ points: [1] })
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    const curves = setup(fetchCurve);
    await curves.loadAll();
    fetchCurve.mockClear();

    curves.windows.value = [{ ...threeMonths, window: { preset: "6m" } }];
    await flushPromises();
    expect(curves.series.value[0]!.loading).toBe(true);
    expect(curves.series.value[0]!.data).toEqual({ points: [1] });
    expect(curves.loadingIds.value).toEqual(["pcw-1"]);

    curves.windows.value = [{ ...threeMonths, window: { preset: "1y" } }];
    await flushPromises();

    second.resolve({ points: [222] });
    await flushPromises();
    first.resolve({ points: [111] });
    await flushPromises();

    expect(curves.series.value[0]!.data).toEqual({ points: [222] });
    expect(curves.series.value[0]!.loading).toBe(false);
  });

  it("surfaces errors and names each failed curve when requested", async () => {
    const fetchCurve = vi.fn().mockRejectedValueOnce(new Error("curve failed"));
    const curves = setup(fetchCurve, { labelEachError: () => true });
    await curves.loadAll();

    expect(curves.series.value[0]!.error).toBe("curve failed");
    expect(curves.error.value).toContain("curve failed");
    expect(curves.loadingIds.value).toEqual([]);
  });

  it("clamps effort to the curve max work when effort support is enabled", async () => {
    const fetchCurve = vi
      .fn()
      .mockResolvedValueOnce({ max_work: 1000 })
      .mockResolvedValueOnce({ max_work: 1000 });
    const curves = setup(fetchCurve, {
      effort: true,
      includePerKg: "always",
      perKg: () => false,
      weightKg: () => 70,
      maxWork: (data) => (data as { max_work: number }).max_work,
      initial: () => [{ ...threeMonths, afterWork: 1500 }],
    });
    await curves.loadAll();
    await flushPromises();

    expect(fetchCurve).toHaveBeenCalledTimes(2);
    expect(fetchCurve.mock.calls[0]![1]).toMatchObject({ period: "3m", afterKj: 1500 });
    expect(fetchCurve.mock.calls[1]![1]).toMatchObject({ period: "3m", afterKj: 1000 });
    expect(curves.series.value[0]!.afterWork).toBe(1000);
  });

  it("drops an older reply when two loads for the same series overlap", async () => {
    const first = deferred<{ points: number[] }>();
    const second = deferred<{ points: number[] }>();
    const fetchCurve = vi
      .fn()
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    const curves = setup(fetchCurve);

    const older = curves.loadSeries("pcw-1");
    const newer = curves.loadSeries("pcw-1");
    second.resolve({ points: [2] });
    await newer;
    first.resolve({ points: [1] });
    await older;
    await flushPromises();

    expect(curves.series.value[0]!.data).toEqual({ points: [2] });
    expect(curves.series.value[0]!.loading).toBe(false);
  });

  it("resets to fresh default windows and invalidates in-flight requests", async () => {
    const pending = deferred<{ points: number[] }>();
    const fetchCurve = vi
      .fn()
      .mockResolvedValueOnce({ points: [1] })
      .mockImplementationOnce(() => pending.promise);
    const curves = setup(fetchCurve);
    await curves.loadAll();
    curves.windows.value = [sixMonths];
    await flushPromises();

    curves.reset();
    pending.resolve({ points: [2] });
    await flushPromises();

    expect(curves.series.value).toHaveLength(1);
    expect(curves.series.value[0]!.id).toBe("pcw-1");
    expect(curves.series.value[0]!.data).toBeNull();
    expect(curves.series.value[0]!.loading).toBe(false);
  });
});
