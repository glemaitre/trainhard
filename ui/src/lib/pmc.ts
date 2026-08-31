import type { PmcPoint } from "./api";
import { todayIso } from "./timeWindow";

/** Latest point at or before today, so a forecast tail never shows as current. */
export function currentPmcPoint(points: PmcPoint[] | undefined): PmcPoint | null {
  if (!points?.length) return null;
  const today = todayIso();
  for (let i = points.length - 1; i >= 0; i--) {
    if (points[i].day <= today) return points[i];
  }
  return null;
}
