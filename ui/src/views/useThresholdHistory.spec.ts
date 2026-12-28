import { flushPromises } from "@vue/test-utils";
import { ref } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, type ThresholdHistoryPage } from "../lib/api";
import { useThresholdHistory } from "./useThresholdHistory";

vi.mock("../lib/api", () => ({
  api: { thresholdHistory: vi.fn() },
}));

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function page(number: number): ThresholdHistoryPage {
  return {
    items: [
      {
        id: number,
        athlete_id: "a1",
        metric: "ftp",
        value: 250,
        effective_on: "2026-01-01",
        source: "manual",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ],
    total: 20,
    page: number,
    page_size: 10,
  };
}

describe("useThresholdHistory", () => {
  beforeEach(() => {
    vi.mocked(api.thresholdHistory).mockReset();
  });

  it("loads pages and tracks pagination state", async () => {
    vi.mocked(api.thresholdHistory).mockResolvedValue(page(2));
    const history = useThresholdHistory(() => "a1", "ftp");

    await history.load(2);

    expect(api.thresholdHistory).toHaveBeenCalledWith("a1", "ftp", 2, 10);
    expect(history.page.page).toBe(2);
    expect(history.page.total).toBe(20);
    expect(history.loading).toBe(false);
  });

  it("drops stale responses after reset and athlete switch", async () => {
    const athleteId = ref("a1");
    const stale = deferred<ThresholdHistoryPage>();
    const fresh = deferred<ThresholdHistoryPage>();
    vi.mocked(api.thresholdHistory)
      .mockImplementationOnce(() => stale.promise)
      .mockImplementationOnce(() => fresh.promise);
    const history = useThresholdHistory(() => athleteId.value, "ftp");

    const oldLoad = history.load(1);
    expect(history.loading).toBe(true);
    history.reset();
    athleteId.value = "a2";
    const newLoad = history.load(1);

    fresh.resolve(page(1));
    await newLoad;
    stale.resolve({ ...page(1), total: 999 });
    await oldLoad;
    await flushPromises();

    expect(api.thresholdHistory).toHaveBeenLastCalledWith("a2", "ftp", 1, 10);
    expect(history.page.total).toBe(20);
    expect(history.loading).toBe(false);
  });

  it("sets and clears the error state", async () => {
    vi.mocked(api.thresholdHistory)
      .mockRejectedValueOnce(new Error("history failed"))
      .mockResolvedValueOnce(page(1));
    const history = useThresholdHistory(() => "a1", "map");

    await history.load(1);
    expect(history.error).toBe("history failed");
    expect(history.loading).toBe(false);

    await history.load(1);
    expect(history.error).toBeNull();
    expect(history.page.page).toBe(1);
  });
});
