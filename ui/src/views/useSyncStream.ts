import { getCurrentInstance, onBeforeUnmount, ref } from "vue";
import { api, type MatchAmbiguity, type SyncProgressEvent } from "../lib/api";

const CLOSE_DELAY_MS = 2500;

export interface SyncStreamOptions {
  athleteId: () => string;
  refresh: () => Promise<void> | void;
  onAmbiguities?: (ambiguities: MatchAmbiguity[]) => void;
}

export function useSyncStream(options: SyncStreamOptions) {
  const syncing = ref(false);
  const checked = ref(false);
  const error = ref<string | null>(null);
  const notice = ref<string | null>(null);
  const logOpen = ref(false);
  const logRunning = ref(false);
  const logIntegration = ref("TrainingPeaks");
  const logCurrent = ref(0);
  const logTotal = ref(0);
  let closeTimer: ReturnType<typeof setTimeout> | null = null;
  let streamToken = 0;

  function clearCloseTimer() {
    if (closeTimer == null) return;
    clearTimeout(closeTimer);
    closeTimer = null;
  }

  function applyProgress(event: SyncProgressEvent) {
    if (event.trainingpeaks_error) notice.value = event.trainingpeaks_error;
    if (event.integrations?.length) {
      logIntegration.value = event.integrations[0]!;
    } else if (event.integration) {
      logIntegration.value = event.integration;
    }
    if (event.kind === "listed" || event.kind === "item") {
      if (event.current != null) logCurrent.value = event.current;
      if (event.total != null) logTotal.value = event.total;
    }
    if (event.kind === "done" && event.ambiguities?.length) {
      options.onAmbiguities?.(event.ambiguities);
    }
  }

  async function start() {
    clearCloseTimer();
    const token = ++streamToken;
    checked.value = true;
    syncing.value = true;
    error.value = null;
    logOpen.value = true;
    logRunning.value = true;
    logCurrent.value = 0;
    logTotal.value = 0;
    let sawDone = false;
    let sawTpError = false;
    try {
      try {
        await api.syncAthleteStream(options.athleteId(), (event) => {
          if (token !== streamToken) return;
          applyProgress(event);
          if (event.trainingpeaks_error) sawTpError = true;
          if (event.kind === "done") sawDone = true;
          if (event.kind === "error") error.value = event.message;
        });
      } catch (e) {
        if (token !== streamToken) return;
        error.value = (e as Error).message;
      }
      if (token !== streamToken) return;
      if (!sawDone && !error.value) {
        error.value = "Lost the sync progress; reload to see its status.";
      } else if (!error.value && !sawTpError) {
        notice.value = null;
      }
      await options.refresh();
      if (token !== streamToken) return;
      if (error.value) return;
      closeTimer = setTimeout(() => {
        logOpen.value = false;
        closeTimer = null;
      }, CLOSE_DELAY_MS);
    } finally {
      if (token === streamToken) {
        logRunning.value = false;
        syncing.value = false;
        // The failure is spelled out on the bar button; a frozen bar adds nothing.
        if (error.value) logOpen.value = false;
      }
    }
  }

  async function restore() {
    checked.value = false;
    const token = ++streamToken;
    try {
      const status = await api.syncStatus(options.athleteId());
      if (token !== streamToken) return;
      if (status.status === "running") {
        checked.value = true;
        void start();
      } else {
        if (status.status === "interrupted" || status.status === "error") {
          error.value = status.message;
        }
        checked.value = true;
      }
    } catch {
      // The workspace still loads when no sync status is available.
    } finally {
      if (token === streamToken) checked.value = true;
    }
  }

  function stop() {
    streamToken += 1;
    clearCloseTimer();
    syncing.value = false;
    logRunning.value = false;
    logOpen.value = false;
    error.value = null;
    notice.value = null;
  }

  if (getCurrentInstance()) onBeforeUnmount(stop);

  return {
    syncing,
    checked,
    error,
    notice,
    logOpen,
    logRunning,
    logIntegration,
    logCurrent,
    logTotal,
    start,
    restore,
    stop,
  };
}
