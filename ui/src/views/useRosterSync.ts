import { computed, getCurrentInstance, onBeforeUnmount, ref } from "vue";
import { api, type Athlete } from "../lib/api";

export type RosterSyncStatus = "idle" | "syncing" | "done" | "error" | "skipped";

const CONCURRENCY = 3;

export function useRosterSync(refresh: () => Promise<void> | void) {
  const statuses = ref<Record<string, RosterSyncStatus>>({});
  const errors = ref<Record<string, string>>({});
  const running = ref(false);
  const bannerVisible = ref(false);
  const total = ref(0);
  const synced = ref(0);
  const failed = ref(0);
  const skipped = ref(0);
  const finished = computed(() => synced.value + failed.value);
  const progress = computed(() =>
    total.value === 0 ? 0 : Math.round((finished.value / total.value) * 100)
  );
  const controllers = new Set<AbortController>();
  let generation = 0;

  async function stream(athlete: Athlete, token: number) {
    const controller = new AbortController();
    controllers.add(controller);
    statuses.value = { ...statuses.value, [athlete.athlete_id]: "syncing" };
    let sawDone = false;
    let sawError = false;
    let errorMessage = "";
    try {
      await api.syncAthleteStream(
        athlete.athlete_id,
        (event) => {
          if (token !== generation) return;
          if (event.kind === "done") sawDone = true;
          if (event.kind === "error") {
            sawError = true;
            errorMessage = event.message;
          }
        },
        controller.signal
      );
    } catch (e) {
      if (token === generation && !controller.signal.aborted) {
        sawError = true;
        errorMessage = (e as Error).message;
      }
    } finally {
      controllers.delete(controller);
    }
    if (token !== generation) return;
    const done = sawDone && !sawError;
    statuses.value = { ...statuses.value, [athlete.athlete_id]: done ? "done" : "error" };
    if (done) {
      synced.value += 1;
      const nextErrors = { ...errors.value };
      delete nextErrors[athlete.athlete_id];
      errors.value = nextErrors;
    } else {
      failed.value += 1;
      errors.value = {
        ...errors.value,
        [athlete.athlete_id]: errorMessage || "Sync stream ended without a done event.",
      };
    }
  }

  async function run(athletes: Athlete[], targets: Athlete[], markSkipped: boolean) {
    if (running.value || targets.length === 0) return;
    const token = ++generation;
    total.value = targets.length;
    synced.value = 0;
    failed.value = 0;
    skipped.value = markSkipped ? athletes.length - targets.length : 0;
    errors.value = {};
    statuses.value = markSkipped
      ? Object.fromEntries(
          athletes.map((athlete) => [
            athlete.athlete_id,
            athlete.can_sync === true ? "idle" : "skipped",
          ])
        )
      : { [targets[0].athlete_id]: "idle" };
    running.value = true;
    bannerVisible.value = true;
    let cursor = 0;

    async function worker() {
      while (token === generation) {
        const index = cursor;
        cursor += 1;
        if (index >= targets.length) return;
        await stream(targets[index], token);
      }
    }

    await Promise.all(
      Array.from({ length: Math.min(CONCURRENCY, targets.length) }, () => worker())
    );
    if (token !== generation) return;
    try {
      await refresh();
    } finally {
      if (token === generation) running.value = false;
    }
  }

  async function syncAll(athletes: Athlete[]) {
    await run(
      athletes,
      athletes.filter((athlete) => athlete.can_sync === true),
      true
    );
  }

  async function syncAthlete(athlete: Athlete) {
    if (athlete.can_sync !== true) return;
    await run([athlete], [athlete], false);
  }

  function dismiss() {
    if (running.value) return;
    bannerVisible.value = false;
    statuses.value = {};
    errors.value = {};
  }

  function stop() {
    generation += 1;
    running.value = false;
    for (const controller of controllers) controller.abort();
    controllers.clear();
  }

  if (getCurrentInstance()) onBeforeUnmount(stop);

  return {
    statuses,
    errors,
    running,
    bannerVisible,
    total,
    synced,
    failed,
    skipped,
    finished,
    progress,
    syncAll,
    syncAthlete,
    dismiss,
    stop,
  };
}
