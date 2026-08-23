/** Standard MMP durations, matching the ride power-curve set at a coarser grain. */
export const MEAN_MAX_DURATIONS_S = [
  1, 5, 10, 20, 30, 60, 120, 180, 300, 600, 1200, 1800, 3600,
] as const;

export interface MeanMaxPoint {
  duration_s: number;
  max_value: number;
}

/**
 * Mean-maximal curve of irregular (t, value) samples. Values are interpolated
 * onto a 1 Hz grid, then the best rolling mean is taken at each duration.
 */
export function meanMaxCurve(
  samples: { t: number; v: number }[],
  durations: readonly number[] = MEAN_MAX_DURATIONS_S
): MeanMaxPoint[] {
  const series = resample1Hz(samples);
  if (series.length === 0) return [];
  const prefix = new Float64Array(series.length + 1);
  for (let i = 0; i < series.length; i++) prefix[i + 1] = prefix[i] + series[i];
  const out: MeanMaxPoint[] = [];
  for (const duration of durations) {
    if (duration > series.length) break;
    let best = Number.NEGATIVE_INFINITY;
    for (let start = 0; start + duration <= series.length; start++) {
      const mean = (prefix[start + duration] - prefix[start]) / duration;
      if (mean > best) best = mean;
    }
    if (Number.isFinite(best)) out.push({ duration_s: duration, max_value: best });
  }
  return out;
}

function resample1Hz(samples: { t: number; v: number }[]): number[] {
  const clean = samples
    .filter((s) => Number.isFinite(s.t) && Number.isFinite(s.v))
    .sort((a, b) => a.t - b.t);
  if (clean.length === 0) return [];
  const t0 = Math.round(clean[0].t);
  const t1 = Math.round(clean[clean.length - 1].t);
  const n = t1 - t0 + 1;
  if (n <= 0 || n > 100_000) return clean.map((s) => s.v);
  const series = new Array<number>(n);
  let k = 0;
  for (let i = 0; i < n; i++) {
    const t = t0 + i;
    while (k < clean.length - 1 && clean[k + 1].t < t) k += 1;
    const a = clean[k];
    const b = clean[Math.min(k + 1, clean.length - 1)];
    if (a.t === b.t) {
      series[i] = a.v;
    } else {
      const w = (t - a.t) / (b.t - a.t);
      series[i] = a.v + (b.v - a.v) * Math.min(1, Math.max(0, w));
    }
  }
  return series;
}
