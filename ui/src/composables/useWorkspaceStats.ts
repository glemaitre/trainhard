import { ref, watch } from "vue";

const STORAGE_KEY = "trainhard-workspace-stats-open";

function readStoredStatsOpen(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    /* storage may be disabled */
    return false;
  }
}

const statsOpen = ref(readStoredStatsOpen());

watch(
  statsOpen,
  (value) => {
    try {
      localStorage.setItem(STORAGE_KEY, String(value));
    } catch {
      /* ignore */
    }
  },
  { flush: "sync" }
);

export function useWorkspaceStats() {
  return { statsOpen };
}
