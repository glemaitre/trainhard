import { mount } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, type Athlete, type SyncProgressEvent } from "../lib/api";
import { useRosterSync } from "./useRosterSync";

vi.mock("../lib/api", () => ({ api: { syncAthleteStream: vi.fn() } }));

function deferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function athlete(id: string, canSync = true): Athlete {
  return {
    athlete_id: id,
    tp_athlete_id: null,
    first_name: id,
    last_name: null,
    email: null,
    workout_count: 0,
    has_owner: true,
    can_sync: canSync,
  };
}

describe("useRosterSync", () => {
  beforeEach(() => {
    vi.mocked(api.syncAthleteStream).mockReset();
  });

  it("bounds concurrency, isolates failures, and reports progress", async () => {
    const streams: Array<{
      id: string;
      emit: (event: SyncProgressEvent) => void;
      pending: ReturnType<typeof deferred<void>>;
    }> = [];
    vi.mocked(api.syncAthleteStream).mockImplementation((id, emit) => {
      const pending = deferred<void>();
      streams.push({ id, emit, pending });
      return pending.promise;
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const roster = useRosterSync(refresh);
    const run = roster.syncAll([
      athlete("a"),
      athlete("b"),
      athlete("c"),
      athlete("d"),
      athlete("e"),
      athlete("skip", false),
    ]);

    await vi.waitFor(() => expect(streams).toHaveLength(3));
    expect(roster.running.value).toBe(true);
    expect(roster.statuses.value).toMatchObject({
      a: "syncing",
      b: "syncing",
      c: "syncing",
      d: "idle",
      e: "idle",
      skip: "skipped",
    });

    streams[0]!.emit({ kind: "done", message: "Done" });
    streams[0]!.pending.resolve();
    await vi.waitFor(() => expect(streams).toHaveLength(4));
    expect(streams[3]!.id).toBe("d");

    streams[1]!.pending.reject(new Error("Failed rider"));
    await vi.waitFor(() => expect(streams).toHaveLength(5));
    expect(streams[4]!.id).toBe("e");
    for (const index of [2, 3, 4]) {
      streams[index]!.emit({ kind: "done", message: "Done" });
      streams[index]!.pending.resolve();
    }
    await run;

    expect(roster.running.value).toBe(false);
    expect(roster.synced.value).toBe(4);
    expect(roster.failed.value).toBe(1);
    expect(roster.skipped.value).toBe(1);
    expect(roster.finished.value).toBe(5);
    expect(roster.progress.value).toBe(100);
    expect(roster.statuses.value.b).toBe("error");
    expect(roster.errors.value.b).toBe("Failed rider");
    expect(roster.statuses.value.e).toBe("done");
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("syncs one athlete through the same stream and refreshes on completion", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, emit) => {
      emit({ kind: "done", message: "Done" });
      return Promise.resolve();
    });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const roster = useRosterSync(refresh);
    roster.statuses.value = { stale: "done" };
    roster.errors.value = { stale: "Old error" };

    await roster.syncAthlete(athlete("one"));

    expect(api.syncAthleteStream).toHaveBeenCalledWith(
      "one",
      expect.any(Function),
      expect.any(AbortSignal)
    );
    expect(roster.statuses.value).toEqual({ one: "done" });
    expect(roster.errors.value).toEqual({});
    expect(roster.synced.value).toBe(1);
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("marks a stream without a done event as failed", async () => {
    vi.mocked(api.syncAthleteStream).mockResolvedValue(undefined);
    const roster = useRosterSync(vi.fn());

    await roster.syncAthlete(athlete("one"));

    expect(roster.statuses.value.one).toBe("error");
    expect(roster.errors.value.one).toBe("Sync stream ended without a done event.");
    expect(roster.failed.value).toBe(1);
  });

  it("surfaces SSE error messages", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, emit) => {
      emit({ kind: "error", message: "Reconnect TrainingPeaks" });
      return Promise.resolve();
    });
    const roster = useRosterSync(vi.fn());

    await roster.syncAthlete(athlete("one"));

    expect(roster.errors.value.one).toBe("Reconnect TrainingPeaks");
  });

  it("keeps running locked until the refresh completes", async () => {
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, emit) => {
      emit({ kind: "done", message: "Done" });
      return Promise.resolve();
    });
    const refreshResult = deferred<void>();
    const refresh = vi.fn(() => refreshResult.promise);
    const roster = useRosterSync(refresh);

    const run = roster.syncAll([athlete("one")]);
    await vi.waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    expect(roster.running.value).toBe(true);
    refreshResult.resolve();
    await run;
    expect(roster.running.value).toBe(false);
  });

  it("aborts active streams and skips refresh when unmounted", async () => {
    let signal: AbortSignal | undefined;
    vi.mocked(api.syncAthleteStream).mockImplementation((_id, _emit, abortSignal) => {
      signal = abortSignal;
      return new Promise<void>((_resolve, reject) => {
        abortSignal?.addEventListener("abort", () =>
          reject(new DOMException("Aborted", "AbortError"))
        );
      });
    });
    const refresh = vi.fn();
    let roster!: ReturnType<typeof useRosterSync>;
    const wrapper = mount(
      defineComponent({
        setup() {
          roster = useRosterSync(refresh);
          return () => h("div");
        },
      })
    );
    const run = roster.syncAll([athlete("one")]);
    await vi.waitFor(() => expect(signal).toBeDefined());

    wrapper.unmount();
    await run;

    expect(signal?.aborted).toBe(true);
    expect(roster.running.value).toBe(false);
    expect(refresh).not.toHaveBeenCalled();
  });
});
