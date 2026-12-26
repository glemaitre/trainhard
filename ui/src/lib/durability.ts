// Pure presentation helpers for the durability view: percentages, method
// values, chart series, and the effort-level colour ramp.

import type { DurabilityLevel, FtpMethod } from "./api";
import { effortChip } from "./effort";
import type { ThemeToken } from "./theme";
import { MAP_FROM_FTP_RATIO } from "./zones";

export const DURABILITY_DURATIONS = [
  { durationS: 60, label: "1 min" },
  { durationS: 300, label: "5 min" },
  { durationS: 1200, label: "20 min" },
  { durationS: 3600, label: "1 h" },
] as const;

export const FTP_METHOD_LABELS: Record<FtpMethod, string> = {
  ftp_20min: "20-min × 0.95",
  ftp_60min: "60-min direct",
  ftp_cp2: "CP (2-param)",
  ftp_cp3: "CP (3-param Morton)",
};

export const FTP_METHODS: FtpMethod[] = ["ftp_20min", "ftp_60min", "ftp_cp2", "ftp_cp3"];

export type DurabilityMapMethod = "estimate" | "ftp";

export const DURABILITY_MAP_METHOD_LABELS: Record<DurabilityMapMethod, string> = {
  estimate: "Pinot & Grappe",
  ftp: `FTP / ${MAP_FROM_FTP_RATIO}`,
};

export type DurabilityMethodId = FtpMethod | "map";

export interface DurabilityMethodSeries {
  id: DurabilityMethodId;
  label: string;
  colorToken: ThemeToken;
}

export const DURABILITY_METHOD_SERIES: DurabilityMethodSeries[] = [
  { id: "ftp_20min", label: FTP_METHOD_LABELS.ftp_20min, colorToken: "--data-sky" },
  { id: "ftp_60min", label: FTP_METHOD_LABELS.ftp_60min, colorToken: "--data-purple" },
  { id: "ftp_cp2", label: FTP_METHOD_LABELS.ftp_cp2, colorToken: "--data-violet" },
  { id: "ftp_cp3", label: FTP_METHOD_LABELS.ftp_cp3, colorToken: "--data-slate-dark" },
  { id: "map", label: "MAP (Pinot & Grappe)", colorToken: "--data-endurance" },
];

export const DURABILITY_METHOD_IDS: DurabilityMethodId[] = DURABILITY_METHOD_SERIES.map(
  (item) => item.id
);

export const DURABILITY_DECLINE_PCT = 90;

export function durabilityLevelLabel(level: number, perKg: boolean): string {
  return level <= 0 ? "Fresh" : effortChip(level, perKg);
}

export function durationMaxPower(level: DurabilityLevel, durationS: number): number | null {
  return level.points.find((point) => point.duration_s === durationS)?.max_power ?? null;
}

export function percentOfFresh(fresh: number | null, value: number | null): number | null {
  if (fresh == null || value == null || fresh <= 0) return null;
  return (value / fresh) * 100;
}

export function formatPercent(value: number | null): string {
  return value == null ? "—" : `${Math.round(value)}%`;
}

export function isBelowFreshThreshold(value: number | null): boolean {
  return value != null && value < DURABILITY_DECLINE_PCT;
}

export function durabilityMethodValue(
  level: DurabilityLevel,
  method: DurabilityMethodId
): number | null {
  if (method === "map") return level.map?.map_power ?? null;
  return level.ftp[method] ?? null;
}

export function durabilityMapValue(
  level: DurabilityLevel,
  method: DurabilityMapMethod,
  ftpMethod: FtpMethod
): number | null {
  if (method === "estimate") return level.map?.map_power ?? null;
  const ftp = level.ftp[ftpMethod] ?? null;
  return ftp == null ? null : ftp / MAP_FROM_FTP_RATIO;
}

/** Line points, stopping at the first level where the method has no value. */
export function durabilityMethodPoints(
  levels: DurabilityLevel[],
  method: DurabilityMethodId
): { x: number; y: number }[] {
  const points: { x: number; y: number }[] = [];
  for (const level of levels) {
    const value = durabilityMethodValue(level, method);
    if (value == null) break;
    points.push({ x: level.after, y: value });
  }
  return points;
}

interface Rgb {
  r: number;
  g: number;
  b: number;
}

function parseColor(value: string): Rgb | null {
  const text = value.trim();
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(text);
  if (hex) {
    const digits = hex[1]!;
    const full =
      digits.length === 3
        ? digits
            .split("")
            .map((d) => `${d}${d}`)
            .join("")
        : digits;
    return {
      r: parseInt(full.slice(0, 2), 16),
      g: parseInt(full.slice(2, 4), 16),
      b: parseInt(full.slice(4, 6), 16),
    };
  }
  const rgb = /^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/i.exec(text);
  if (rgb) return { r: Number(rgb[1]), g: Number(rgb[2]), b: Number(rgb[3]) };
  return null;
}

function toHex({ r, g, b }: Rgb): string {
  const channel = (value: number) => value.toString(16).padStart(2, "0");
  return `#${channel(r)}${channel(g)}${channel(b)}`;
}

/** Interpolate a list of theme colors from `from` to `to`, inclusive. */
export function rampColors(from: string, to: string, count: number): string[] {
  if (count <= 0) return [];
  const start = parseColor(from);
  const end = parseColor(to);
  if (!start || !end) {
    const fallback = from || to || "transparent";
    return Array.from({ length: count }, () => fallback);
  }
  if (count === 1) return [toHex(start)];
  return Array.from({ length: count }, (_, index) => {
    const t = index / (count - 1);
    return toHex({
      r: Math.round(start.r + (end.r - start.r) * t),
      g: Math.round(start.g + (end.g - start.g) * t),
      b: Math.round(start.b + (end.b - start.b) * t),
    });
  });
}
