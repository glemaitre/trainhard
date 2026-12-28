import type { TrackPoint } from "./api";

/**
 * Return the index of the point whose `t` is closest to `target`.
 * Assumes points are sorted in non-decreasing order of `t`.
 * Skips points with `t == null` by treating them as the previous valid t.
 */
export function nearestPointIndexByT(points: TrackPoint[], target: number): number {
  if (points.length === 0) return -1;
  let lo = 0;
  let hi = points.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    const tMid = points[mid].t ?? Number.NEGATIVE_INFINITY;
    if (tMid < target) lo = mid + 1;
    else hi = mid;
  }
  // lo is the first index with t >= target; compare to lo-1 for true nearest
  if (lo > 0) {
    const prev = points[lo - 1].t ?? Number.NEGATIVE_INFINITY;
    const cur = points[lo].t ?? Number.POSITIVE_INFINITY;
    if (Math.abs(prev - target) < Math.abs(cur - target)) return lo - 1;
  }
  return lo;
}

export function nearestPointByT(points: TrackPoint[], target: number): TrackPoint | null {
  const idx = nearestPointIndexByT(points, target);
  return idx < 0 ? null : points[idx];
}

/** Replace nulls with the last known value; samples before the first known are 0. */
export function forwardFill(values: (number | null)[]): number[] {
  let last = 0;
  let seen = false;
  return values.map((value) => {
    if (value == null) return seen ? last : 0;
    last = value;
    seen = true;
    return value;
  });
}

/** Aligned columns for every plot that consumes a ride track. */
export type TrackSeries = {
  times: number[];
  /** Forward-filled metres, aligned with `times`. */
  distances: number[];
  /** Raw distance samples; nulls stay null so plots can detect GPS. */
  distanceSamples: (number | null)[];
  hasDistance: boolean;
  power: (number | null)[];
  hr: (number | null)[];
  cadence: (number | null)[];
  alt: (number | null)[];
};

const EMPTY_SERIES: TrackSeries = {
  times: [],
  distances: [],
  distanceSamples: [],
  hasDistance: false,
  power: [],
  hr: [],
  cadence: [],
  alt: [],
};

/** Walk `TrackPoint[]` once so charts share columns instead of remapping. */
export function prepareTrackSeries(points: TrackPoint[]): TrackSeries {
  const n = points.length;
  if (n === 0) return EMPTY_SERIES;
  const times = new Array<number>(n);
  const distanceSamples = new Array<number | null>(n);
  const power = new Array<number | null>(n);
  const hr = new Array<number | null>(n);
  const cadence = new Array<number | null>(n);
  const alt = new Array<number | null>(n);
  let hasDistance = false;
  for (let i = 0; i < n; i++) {
    const point = points[i];
    times[i] = point.t ?? 0;
    distanceSamples[i] = point.d;
    if (point.d != null) hasDistance = true;
    power[i] = point.power;
    hr[i] = point.hr;
    cadence[i] = point.cadence;
    alt[i] = point.alt;
  }
  return {
    times,
    distances: forwardFill(distanceSamples),
    distanceSamples,
    hasDistance,
    power,
    hr,
    cadence,
    alt,
  };
}

/**
 * Linear interpolation of `ys` at `x`. `xs` is non-decreasing (time or
 * cumulative distance). Stationary pairs use the earlier sample.
 */
export function interpolateAt(xs: number[], ys: number[], x: number): number | null {
  if (!xs.length) return null;
  if (x <= xs[0]) return ys[0] ?? null;
  const last = xs.length - 1;
  if (x >= xs[last]) return ys[last] ?? null;
  let lo = 0;
  let hi = last;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] < x) lo = mid + 1;
    else hi = mid;
  }
  const right = lo;
  const left = right - 1;
  const span = xs[right] - xs[left];
  if (span === 0) return ys[left];
  return ys[left] + ((ys[right] - ys[left]) * (x - xs[left])) / span;
}

/** Trailing rolling mean over `windowS` seconds, aligned with `xs`.
 * Null and non-finite samples stay null; other dropouts inside the window are skipped. */
export function rollingMean(
  xs: number[],
  ys: (number | null)[],
  windowS: number
): (number | null)[] {
  return ys.map((current, i) => {
    if (current == null || !Number.isFinite(current)) return null;
    if (windowS <= 1) return current;
    let sum = 0;
    let count = 0;
    for (let j = i; j >= 0 && xs[j] > xs[i] - windowS + 1e-6; j--) {
      const value = ys[j];
      if (value == null || !Number.isFinite(value)) continue;
      sum += value;
      count += 1;
    }
    return count > 0 ? sum / count : null;
  });
}

export function hasDistanceSamples(points: TrackPoint[]): boolean {
  return points.some((point) => point.d != null);
}

export function distanceAtTime(points: TrackPoint[], t: number): number | null {
  if (!points.length) return null;
  const series = prepareTrackSeries(points);
  return interpolateAt(series.times, series.distances, t);
}

export function timeAtDistance(points: TrackPoint[], d: number): number | null {
  if (!points.length) return null;
  const series = prepareTrackSeries(points);
  return interpolateAt(series.distances, series.times, d);
}
