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
