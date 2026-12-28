import { computed, ref, type Ref } from "vue";
import {
  afterWorkToLevel,
  clampAfterWorkToMax,
  effortQueryParams,
  type EffortQueryParams,
} from "../lib/effort";
import {
  defaultPowerCurveWindows,
  windowIdentity,
  type PowerCurveWindow,
} from "../lib/powerCurveWindows";
import { timeWindowParams, timeWindowRangeLabels } from "../lib/timeWindow";

export type CurveQuery = ReturnType<typeof timeWindowParams> & {
  perKg?: boolean;
} & EffortQueryParams;

export type CurveSeries<T> = PowerCurveWindow & {
  data: T | null;
  loading: boolean;
  error: string | null;
};

export interface CurveSeriesOptions<T> {
  sourceId: () => string | null | undefined;
  fetchCurve: (sourceId: string, params: CurveQuery) => Promise<T>;
  initial?: () => PowerCurveWindow[];
  effort?: boolean;
  includePerKg?: "always" | "whenTrue";
  perKg?: () => boolean;
  weightKg?: () => number | null | undefined;
  maxWork?: (data: T) => number | null | undefined;
  labelEachError?: (series: CurveSeries<T>[]) => boolean;
}

export function useCurveSeries<T>(options: CurveSeriesOptions<T>) {
  const initial = options.initial ?? defaultPowerCurveWindows;
  const empty = (item: PowerCurveWindow): CurveSeries<T> => ({
    ...item,
    data: null,
    loading: false,
    error: null,
  });

  const series = ref(initial().map(empty)) as Ref<CurveSeries<T>[]>;
  const requestIds = new Map<string, number>();
  let epoch = 0;

  function buildParams(item: CurveSeries<T>, perKg: boolean): CurveQuery {
    const base = timeWindowParams(item.window);
    if (!options.effort) return base;
    const weightKg = options.weightKg?.();
    const level = afterWorkToLevel(item.afterWork, perKg, weightKg);
    return {
      ...base,
      ...(options.includePerKg === "always" ? { perKg } : perKg ? { perKg: true } : {}),
      ...effortQueryParams(level, perKg),
    };
  }

  function currentSeries(
    id: string,
    identity: string,
    perKg: boolean,
    sourceId: string
  ): { index: number; item: CurveSeries<T> } | null {
    if (options.sourceId() !== sourceId) return null;
    const index = series.value.findIndex((item) => item.id === id);
    if (index < 0) return null;
    const item = series.value[index]!;
    if (windowIdentity(item.window, item.afterWork) !== identity) return null;
    if ((options.perKg?.() ?? false) !== perKg) return null;
    return { index, item };
  }

  async function loadSeries(id: string) {
    const sourceId = options.sourceId();
    if (!sourceId) return;
    const index = series.value.findIndex((item) => item.id === id);
    if (index < 0) return;
    const item = series.value[index]!;
    const identity = windowIdentity(item.window, item.afterWork);
    const perKg = options.perKg?.() ?? false;
    const weightKg = options.weightKg?.();
    const params = buildParams(item, perKg);
    const token = epoch;
    const requestId = (requestIds.get(id) ?? 0) + 1;
    requestIds.set(id, requestId);
    if (item.window.preset === "custom" && params.start == null) {
      series.value[index] = { ...item, loading: false, error: null };
      return;
    }
    series.value[index] = { ...item, loading: true, error: null };
    try {
      const data = await options.fetchCurve(sourceId, params);
      if (token !== epoch || requestIds.get(id) !== requestId) return;
      const current = currentSeries(id, identity, perKg, sourceId);
      if (!current) return;
      if (options.effort && options.maxWork) {
        const clamped = clampAfterWorkToMax(
          current.item.afterWork,
          options.maxWork(data),
          perKg,
          weightKg
        );
        if (clamped != null) {
          series.value[current.index] = { ...current.item, afterWork: clamped };
          void loadSeries(id);
          return;
        }
      }
      series.value[current.index] = {
        ...current.item,
        data,
        loading: false,
        error: null,
      };
    } catch (e) {
      if (token !== epoch || requestIds.get(id) !== requestId) return;
      const current = currentSeries(id, identity, perKg, sourceId);
      if (!current) return;
      series.value[current.index] = {
        ...current.item,
        data: null,
        loading: false,
        error: (e as Error).message,
      };
    }
  }

  async function loadAll() {
    await Promise.all(series.value.map((item) => loadSeries(item.id)));
  }

  function applyWindows(next: PowerCurveWindow[]) {
    const previous = new Map(series.value.map((item) => [item.id, item]));
    series.value = next.map((item) => {
      const prev = previous.get(item.id);
      const same =
        prev != null &&
        windowIdentity(prev.window, prev.afterWork) === windowIdentity(item.window, item.afterWork);
      return {
        ...item,
        // Keep the previous curve on screen until the new one arrives.
        data: prev?.data ?? null,
        loading: same ? prev!.loading : false,
        error: same ? prev!.error : null,
      };
    });
    for (const item of next) {
      const prev = previous.get(item.id);
      if (
        !prev ||
        windowIdentity(prev.window, prev.afterWork) !== windowIdentity(item.window, item.afterWork)
      ) {
        void loadSeries(item.id);
      }
    }
  }

  const windows = computed<PowerCurveWindow[]>({
    get: () =>
      series.value.map(({ id, window, color, afterWork }) => ({ id, window, color, afterWork })),
    set: applyWindows,
  });

  const loadingIds = computed(() =>
    series.value.filter((item) => item.loading).map((item) => item.id)
  );

  const error = computed(() => {
    const failed = series.value.filter((item) => item.error != null);
    if (failed.length === 0) return null;
    if (!(options.labelEachError?.(series.value) ?? false)) return failed[0]!.error;
    return failed
      .map((item) => {
        const { start, end } = timeWindowRangeLabels(item.window);
        return `from ${start} to ${end}: ${item.error}`;
      })
      .join(" · ");
  });

  function clear() {
    epoch += 1;
    series.value = series.value.map((item) => ({
      ...item,
      data: null,
      loading: false,
      error: null,
    }));
  }

  function reset() {
    epoch += 1;
    series.value = initial().map(empty);
  }

  return { series, windows, loadingIds, error, loadSeries, loadAll, clear, reset };
}
