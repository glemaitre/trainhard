import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type MatchAmbiguity, type SyncProgressEvent } from "../lib/api";
import { useSyncStream } from "./useSyncStream";

vi.mock("../lib/api", () => ({
  api: {
    syncAthleteStream: vi.fn(),
    syncStatus: vi.fn(),
  },
}));

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe("useSyncStream", () => {
  beforeEach(() => {
    vi.mocked(api.syncAthleteStream).mockReset();
    vi.mocked(api.syncStatus).mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("starts a stream, applies progress and refreshes on completion", async () => {
    vi.useFakeTimers();
    const ambiguities = [{ workout_id: 1 }] as unknown as MatchAmbiguity[];
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, onEvent) => {
      onEvent({ kind: "start", message: "Syncing" });
      onEvent({
        kind: "listed",
        message: "Found workouts",
        integrations: ["Polar"],
        current: 1,
        total: 3,
      });
      onEvent({ kind: "done", message: "Done", ambiguities });
      return Promise.resolve();
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const onAmbiguities = vi.fn();
    const sync = useSyncStream({ athleteId: () => "a1", refresh, onAmbiguities });

    await sync.start();

    expect(api.syncAthleteStream).toHaveBeenCalledWith("a1", expect.any(Function));
    expect(sync.logIntegration.value).toBe("Polar");
    expect(sync.logCurrent.value).toBe(1);
    expect(sync.logTotal.value).toBe(3);
    expect(sync.logOpen.value).toBe(true);
    expect(sync.syncing.value).toBe(false);
    expect(sync.logRunning.value).toBe(false);
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(onAmbiguities).toHaveBeenCalledWith(ambiguities);

    await vi.advanceTimersByTimeAsync(2500);
    expect(sync.logOpen.value).toBe(false);
  });

  it("sets the error state and closes the log when the stream reports an error", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, onEvent) => {
      onEvent({ kind: "error", message: "quota exceeded" });
      return Promise.resolve();
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    await sync.start();

    expect(sync.error.value).toBe("quota exceeded");
    expect(sync.logOpen.value).toBe(false);
    expect(sync.syncing.value).toBe(false);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("reports a lost stream when the done event never arrives", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, onEvent) => {
      onEvent({ kind: "start", message: "Syncing" });
      return Promise.resolve();
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    await sync.start();

    expect(sync.error.value).toBe("Lost the sync progress; reload to see its status.");
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("starts a stream when restore finds a running sync", async () => {
    vi.mocked(api.syncStatus).mockResolvedValue({ status: "running", message: "Running" });
    vi.mocked(api.syncAthleteStream).mockImplementation(
      (_id: string, onEvent: (event: SyncProgressEvent) => void) => {
        onEvent({ kind: "done", message: "Done" });
        return Promise.resolve();
      }
    );
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    await sync.restore();
    await flushPromises();

    expect(sync.checked.value).toBe(true);
    expect(api.syncAthleteStream).toHaveBeenCalledTimes(1);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("ignores a sync status reply that arrives after stop", async () => {
    const status = deferred<Awaited<ReturnType<typeof api.syncStatus>>>();
    vi.mocked(api.syncStatus).mockImplementation(() => status.promise);
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    const run = sync.restore();
    sync.stop();
    status.resolve({ status: "running", message: "Running" });
    await run;
    await flushPromises();

    expect(sync.checked.value).toBe(false);
    expect(api.syncAthleteStream).not.toHaveBeenCalled();
    expect(sync.error.value).toBeNull();
    expect(refresh).not.toHaveBeenCalled();
  });

  it("ignores a stale sync status error after stop", async () => {
    const status = deferred<Awaited<ReturnType<typeof api.syncStatus>>>();
    vi.mocked(api.syncStatus).mockImplementation(() => status.promise);
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    const run = sync.restore();
    sync.stop();
    status.resolve({ status: "error", message: "stale failure" });
    await run;

    expect(sync.error.value).toBeNull();
    expect(sync.checked.value).toBe(false);
  });

  it("clears error and notice on stop", async () => {
    vi.mocked(api.syncStatus).mockResolvedValue({ status: "error", message: "boom" });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });
    await sync.restore();
    expect(sync.error.value).toBe("boom");
    sync.stop();
    expect(sync.error.value).toBeNull();
    expect(sync.notice.value).toBeNull();
  });

  it("ignores late events and skips refresh after stop", async () => {
    const stream = deferred<void>();
    let emit: (event: SyncProgressEvent) => void = () => {};
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, onEvent) => {
      emit = onEvent;
      return stream.promise;
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const sync = useSyncStream({ athleteId: () => "a1", refresh });

    const run = sync.start();
    expect(sync.syncing.value).toBe(true);
    sync.stop();
    emit({ kind: "done", message: "Done" });
    emit({ kind: "item", message: "Late", current: 5, total: 10 });
    stream.resolve();
    await run;

    expect(sync.syncing.value).toBe(false);
    expect(sync.logOpen.value).toBe(false);
    expect(sync.logCurrent.value).toBe(0);
    expect(refresh).not.toHaveBeenCalled();
  });
});
