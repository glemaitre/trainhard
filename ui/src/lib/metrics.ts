import type { TrackPoint } from "./api";
import type { ThemeToken } from "./theme";

export interface MetricSpec {
  key: "alt" | "power" | "hr" | "cadence";
  label: string;
  unit: string;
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
    colorToken: "--data-brand",
    fillToken: "--data-brand-fill-soft",
    strongFillToken: "--data-brand-fill-strong",
    accessor: (p) => p.power,
  },
  {
    key: "hr",
    label: "Heart rate",
    unit: "bpm",
    colorToken: "--data-negative",
    fillToken: "--data-negative-fill-soft",
    strongFillToken: "--data-negative-fill-strong",
    accessor: (p) => p.hr,
  },
  {
    key: "cadence",
    label: "Cadence",
    unit: "rpm",
    colorToken: "--data-violet",
    fillToken: "--data-violet-fill-soft",
    strongFillToken: "--data-violet-fill-strong",
    accessor: (p) => p.cadence,
  },
  {
    key: "alt",
    label: "Elevation",
    unit: "m",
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
