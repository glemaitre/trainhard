import type { TrackPoint } from "./api";
import type { ThemeToken } from "./theme";

export interface MetricSpec {
  key: "alt" | "power" | "hr" | "cadence";
  label: string;
  unit: string;
  icon: string;
  colorToken: ThemeToken;
  fillToken: ThemeToken;
  strongFillToken: ThemeToken;
  accessor: (p: TrackPoint) => number | null;
}

export const METRIC_SPECS: MetricSpec[] = [
  {
    key: "power",
    label: "Power",
    unit: "W",
    icon: "fa-solid fa-bolt",
    colorToken: "--data-brand",
    fillToken: "--data-brand-fill-soft",
    strongFillToken: "--data-brand-fill-strong",
    accessor: (p) => p.power,
  },
  {
    key: "hr",
    label: "Heart rate",
    unit: "bpm",
    icon: "fa-solid fa-heart-pulse",
    colorToken: "--data-negative",
    fillToken: "--data-negative-fill-soft",
    strongFillToken: "--data-negative-fill-strong",
    accessor: (p) => p.hr,
  },
  {
    key: "cadence",
    label: "Cadence",
    unit: "rpm",
    icon: "fa-solid fa-gauge-high",
    colorToken: "--data-violet",
    fillToken: "--data-violet-fill-soft",
    strongFillToken: "--data-violet-fill-strong",
    accessor: (p) => p.cadence,
  },
  {
    key: "alt",
    label: "Elevation",
    unit: "m",
    icon: "fa-solid fa-mountain",
    colorToken: "--data-slate",
    fillToken: "--data-slate-fill-soft",
    strongFillToken: "--data-slate-fill-strong",
    accessor: (p) => p.alt,
  },
];

export function fmtChartTime(secs: number | string): string {
  const s = Number(secs);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}`;
  return `${m}m`;
}

/** Compact km labels for a distance x-axis (metres in, km out). */
export function fmtChartDistance(metres: number | string): string {
  const m = Number(metres);
  if (!Number.isFinite(m)) return "—";
  const km = m / 1000;
  if (Math.abs(km) >= 10) return `${km.toFixed(0)} km`;
  return `${km.toFixed(1)} km`;
}
