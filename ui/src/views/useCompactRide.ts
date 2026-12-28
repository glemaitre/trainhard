import { ref, watch } from "vue";
import type { MetricSpec } from "../lib/metrics";

export type RideView = "cards" | "compact";
export type CompactCurveKey = MetricSpec["key"];

export const COMPACT_RIDE_STORAGE_KEY = "trainhard-compact-ride";

const CURVE_KEYS: CompactCurveKey[] = ["alt", "power", "hr", "cadence"];

type StoredCompactRide = {
  view: RideView;
  hiddenCurves: CompactCurveKey[];
  overviewOpen: boolean;
  curvesOpen: boolean;
};

function readStored(): StoredCompactRide {
  const fallback: StoredCompactRide = {
    view: "cards",
    hiddenCurves: [],
    overviewOpen: false,
    curvesOpen: false,
  };
  try {
    const raw = localStorage.getItem(COMPACT_RIDE_STORAGE_KEY);
    if (!raw) return fallback;
    const value = JSON.parse(raw) as Record<string, unknown>;
    if (!value || typeof value !== "object" || Array.isArray(value)) return fallback;
    return {
      view: value.view === "compact" || value.view === "cards" ? value.view : "cards",
      hiddenCurves: Array.isArray(value.hiddenCurves)
        ? [
            ...new Set(
              value.hiddenCurves.filter((key): key is CompactCurveKey =>
                CURVE_KEYS.includes(key as CompactCurveKey)
              )
            ),
          ]
        : [],
      overviewOpen: value.overviewOpen === true,
      curvesOpen: value.curvesOpen === true,
    };
  } catch {
    return fallback;
  }
}

export function useCompactRide() {
  const stored = readStored();
  const view = ref<RideView>(stored.view);
  const hiddenCurves = ref<CompactCurveKey[]>(stored.hiddenCurves);
  const overviewOpen = ref(stored.overviewOpen);
  const curvesOpen = ref(stored.curvesOpen);

  watch(
    [view, hiddenCurves, overviewOpen, curvesOpen],
    () => {
      try {
        localStorage.setItem(
          COMPACT_RIDE_STORAGE_KEY,
          JSON.stringify({
            view: view.value,
            hiddenCurves: hiddenCurves.value,
            overviewOpen: overviewOpen.value,
            curvesOpen: curvesOpen.value,
          })
        );
      } catch {
        /* storage may be disabled */
      }
    },
    { deep: true, flush: "sync" }
  );

  return { view, hiddenCurves, overviewOpen, curvesOpen };
}
