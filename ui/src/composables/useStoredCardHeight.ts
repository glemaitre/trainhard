// Per-card plot height, remembered across reloads.
//
// `null` means "never resized": the card leaves its content on the responsive
// default rather than pinning it to a pixel value.

import { ref, watch, type Ref } from "vue";

export const MIN_CARD_HEIGHT = 240;
export const MAX_CARD_HEIGHT = 900;

const STORAGE_PREFIX = "trainhard-card-height:";

export function clampCardHeight(px: number): number {
  return Math.round(Math.min(MAX_CARD_HEIGHT, Math.max(MIN_CARD_HEIGHT, px)));
}

function read(key: string): number | null {
  try {
    const raw = localStorage.getItem(STORAGE_PREFIX + key);
    if (raw === null) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? clampCardHeight(parsed) : null;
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

export function useStoredCardHeight(key: Ref<string | undefined>) {
  const height = ref<number | null>(key.value ? read(key.value) : null);

  watch(key, (next) => {
    height.value = next ? read(next) : null;
  });

  function setHeight(px: number) {
    height.value = clampCardHeight(px);
    if (key.value) write(key.value, height.value);
  }

  function reset() {
    height.value = null;
    if (key.value) write(key.value, null);
  }

  return { height, setHeight, reset };
}
