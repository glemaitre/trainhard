import { computed, onMounted, ref, toValue, watch, type MaybeRefOrGetter } from "vue";
import { api, type Track, type TrackPoint } from "./api";
import { nearestPointByT, prepareTrackSeries } from "./track";

/**
 * Load + manage the per-record track for a workout, including the brush range
 * and a chart-hover→GPS-cursor mapping. Returned refs are reactive so the
 * caller can use them directly in templates.
 */
export function useTrack(workoutId: MaybeRefOrGetter<number | null | undefined>) {
  const track = ref<Track | null>(null);
  const loading = ref(true);
  const error = ref<string | null>(null);
  const range = ref<{ start: number; end: number } | null>(null);
  const hoverT = ref<number | null>(null);
  let loadToken = 0;

  async function load() {
    const id = toValue(workoutId);
    const token = ++loadToken;
    range.value = null;
    hoverT.value = null;
    track.value = null;
    if (id == null || id <= 0) {
      loading.value = false;
      error.value = null;
      return;
    }
    loading.value = true;
    error.value = null;
    try {
      const next = await api.track(id);
      if (token !== loadToken) return;
      track.value = next;
    } catch (e) {
      if (token !== loadToken) return;
      error.value = (e as Error).message;
    } finally {
      if (token === loadToken) loading.value = false;
    }
  }

  onMounted(load);
  watch(() => toValue(workoutId), load);

  const totalDuration = computed(() => {
    const points = track.value?.points ?? [];
    for (let i = points.length - 1; i >= 0; i--) {
      const t = points[i].t;
      if (t != null) return t;
    }
    return 0;
  });

  const filteredPoints = computed<TrackPoint[]>(() => {
    if (!track.value) return [];
    if (!range.value) return track.value.points;
    const { start, end } = range.value;
    return track.value.points.filter((p) => p.t != null && p.t >= start && p.t <= end);
  });

  const xs = computed(() => filteredPoints.value.map((p) => p.t ?? 0));

  const hoverPoint = computed<TrackPoint | null>(() => {
    if (!track.value || hoverT.value == null) return null;
    return nearestPointByT(track.value.points, hoverT.value);
  });

  const series = computed(() => prepareTrackSeries(track.value?.points ?? []));

  return {
    track,
    loading,
    error,
    range,
    hoverT,
    totalDuration,
    filteredPoints,
    xs,
    hoverPoint,
    series,
  };
}
