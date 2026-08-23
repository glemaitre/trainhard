// Per-plot height, remembered across reloads.
//
// `null` means "never resized": the plot stays on its responsive default
// rather than pinning to a pixel value.

import { ref, watch, type Ref } from "vue";

export const MIN_PLOT_HEIGHT = 240;
export const MAX_PLOT_HEIGHT = 900;

const STORAGE_PREFIX = "trainhard-plot-height:";

export function clampPlotHeight(px: number): number {
  return Math.round(Math.min(MAX_PLOT_HEIGHT, Math.max(MIN_PLOT_HEIGHT, px)));
}

function read(key: string): number | null {
  try {
    const raw = localStorage.getItem(STORAGE_PREFIX + key);
    if (raw === null) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? clampPlotHeight(parsed) : null;
  } catch {
    /* storage may be disabled */
    return null;
  }
}

function write(key: string, height: number | null) {
  try {
    if (height === null) localStorage.removeItem(STORAGE_PREFIX + key);
    else localStorage.setItem(STORAGE_PREFIX + key, String(height));
  } catch {
    /* ignore */
  }
}

export function useStoredPlotHeight(key: Ref<string | undefined>) {
  const height = ref<number | null>(key.value ? read(key.value) : null);

  watch(key, (next) => {
    height.value = next ? read(next) : null;
  });

  function setHeight(px: number) {
    height.value = clampPlotHeight(px);
    if (key.value) write(key.value, height.value);
  }

  function reset() {
    height.value = null;
    if (key.value) write(key.value, null);
  }

  return { height, setHeight, reset };
}
