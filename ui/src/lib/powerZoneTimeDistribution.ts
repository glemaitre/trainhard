import type { TrackPoint, ZoneRow } from "./api";
import { hasPositiveWeight, scalePower } from "./format";
import { sortedZoneRows } from "./zones";

/** Matches zone boundaries in MetricDistribution.vue */
function upperInclusive(z: ZoneRow, index: number, sorted: ZoneRow[]): number {
  if (z.maximum > 0) return z.maximum;
  if (index === sorted.length - 1) return Number.POSITIVE_INFINITY;
  return sorted[index + 1].minimum;
}

function fmtEdge(x: number, digits = 0): string {
  return digits > 0 ? x.toFixed(digits) : String(Math.round(x));
}

/** Same assignment rules as zone histogram in MetricDistribution (per-sample). */
function assignSample(
  v: number,
  sorted: ZoneRow[]
): { kind: "below" } | { kind: "above" } | { kind: "zone"; index: number } {
  const n = sorted.length;
  if (n === 0) return { kind: "below" };
  if (v < sorted[0].minimum) return { kind: "below" };
  const lastZ = sorted[n - 1];
  if (lastZ.maximum > 0 && v > lastZ.maximum) return { kind: "above" };

  for (let i = 0; i < n; i++) {
    const z = sorted[i];
    const ub = upperInclusive(z, i, sorted);
    if (v >= z.minimum && v <= ub) {
      return { kind: "zone", index: i };
    }
  }

  let best = 0;
  let bestD = Number.POSITIVE_INFINITY;
  for (let i = 0; i < n; i++) {
    const z = sorted[i];
    const ub = upperInclusive(z, i, sorted);
    const lo = z.minimum;
    const hi = Number.isFinite(ub) ? ub : lo + 1;
    const mid = (lo + hi) / 2;
    const d = Math.abs(v - mid);
    if (d < bestD) {
      bestD = d;
      best = i;
    }
  }
  return { kind: "zone", index: best };
}

/** Row used by both Power and Heart-Rate zone distributions. */
export interface PowerZoneTimeRow {
  /** Stable key for Vue */
  rowKey: string;
  /** "Z1", "Z2", … or "Below", "Above" */
  zoneShortLabel: string;
  name: string;
  rangeLabel: string;
  seconds: number;
  proportion: number;
}
/** Alias for use in HR-specific code. Same shape. */
export type ZoneTimeRow = PowerZoneTimeRow;

/**
 * Sums duration between consecutive track samples by zone at the segment
 * start, using `accessor` to read the metric value and `unitLabel` (e.g.
 * ` W` or ` bpm`) for the range strings.
 *
 * Skips segments with invalid metric or non-positive dt (mirrors the
 * "finite samples" rule used by the in-chart histogram).
 */
function computeZoneTimes(
  points: TrackPoint[],
  zoneRows: ZoneRow[],
  accessor: (p: TrackPoint) => number | null | undefined,
  unitLabel: string,
  perKg = false,
  weightKg: number | null = null,
  digits = 0
): { rows: ZoneTimeRow[]; totalSeconds: number } {
  const sorted = sortedZoneRows(zoneRows);
  const n = sorted.length;
  if (n === 0) {
    return { rows: [], totalSeconds: 0 };
  }

  const u = unitLabel;
  const edge = (value: number) => fmtEdge(scalePower(value, perKg, weightKg), digits);
  const secByBucket = new Map<string, number>();
  const zoneIndexKey = (i: number) => `z:${i}`;

  let totalSeconds = 0;

  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i];
    const p1 = points[i + 1];
    if (p0.t == null || p1.t == null) continue;
    const dt = p1.t - p0.t;
    if (!Number.isFinite(dt) || dt <= 0) continue;
    const v = accessor(p0);
    if (v == null || !Number.isFinite(v)) continue;

    const a = assignSample(v as number, sorted);
    let key: string;
    if (a.kind === "below") key = "below";
    else if (a.kind === "above") key = "above";
    else key = zoneIndexKey(a.index);

    secByBucket.set(key, (secByBucket.get(key) ?? 0) + dt);
    totalSeconds += dt;
  }

  const rows: ZoneTimeRow[] = [];
  const pushRow = (r: Omit<ZoneTimeRow, "proportion">) => {
    rows.push({
      ...r,
      proportion: totalSeconds > 0 ? r.seconds / totalSeconds : 0,
    });
  };

  const belowS = secByBucket.get("below") ?? 0;
  if (belowS > 0) {
    pushRow({
      rowKey: "below",
      zoneShortLabel: "Below",
      name: "—",
      rangeLabel: `Below ${edge(sorted[0].minimum)}${u}`,
      seconds: belowS,
    });
  }

  for (let i = 0; i < n; i++) {
    const z = sorted[i];
    const sec = secByBucket.get(zoneIndexKey(i)) ?? 0;
    const ub = upperInclusive(z, i, sorted);
    const lo = edge(z.minimum);
    const hi = Number.isFinite(ub) ? edge(ub) : "∞";
    const rangeLabel = `${lo}–${hi}${u}`;
    const name = z.label?.trim() || "—";
    pushRow({
      rowKey: z.key ?? `z${i}`,
      zoneShortLabel: z.key ?? `Z${i + 1}`,
      name,
      rangeLabel,
      seconds: sec,
    });
  }

  const aboveS = secByBucket.get("above") ?? 0;
  if (aboveS > 0) {
    const lm = sorted[n - 1].maximum;
    pushRow({
      rowKey: "above",
      zoneShortLabel: "Above",
      name: "—",
      rangeLabel: `Above ${edge(lm)}${u}`,
      seconds: aboveS,
    });
  }

  return { rows, totalSeconds };
}

/** Per-zone time in seconds + share, for power. */
export function computePowerZoneTimes(
  points: TrackPoint[],
  zoneRows: ZoneRow[],
  perKg = false,
  weightKg: number | null = null
) {
  const scaled = perKg && hasPositiveWeight(weightKg);
  return computeZoneTimes(
    points,
    zoneRows,
    (p) => p.power,
    scaled ? " W/kg" : " W",
    perKg,
    weightKg,
    scaled ? 2 : 0
  );
}

/** Per-zone time in seconds + share, for heart rate. */
export function computeHrZoneTimes(points: TrackPoint[], zoneRows: ZoneRow[]) {
  return computeZoneTimes(points, zoneRows, (p) => p.hr, " bpm");
}
