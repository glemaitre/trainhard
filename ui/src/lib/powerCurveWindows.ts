// Configuration for overlaying several MMP curves on the Profile power chart.

import { addDaysIso, TIME_WINDOW_ROLLING_PRESETS, todayIso, type TimeWindow } from "./timeWindow";
import type { ThemeToken } from "./theme";

export const MAX_POWER_CURVE_WINDOWS = 6;

export const POWER_CURVE_WINDOW_COLORS = [
  "--data-brand",
  "--data-sky",
  "--data-purple",
  "--data-violet",
  "--data-negative",
  "--data-slate-dark",
] as const;

export interface PowerCurveWindow {
  id: string;
  window: TimeWindow;
  color: ThemeToken;
  /** Effort level stored as canonical kJ (level × weight in W/kg mode). */
  afterWork: number;
}

export function windowIdentity(window: TimeWindow, afterWork = 0): string {
  const base =
    window.preset !== "custom" ? window.preset : `custom:${window.start ?? ""}:${window.end ?? ""}`;
  return afterWork > 0 ? `${base}@${afterWork}` : base;
}

export function cssVar(token: ThemeToken): string {
  return `var(${token})`;
}

function windowKey(item: Pick<PowerCurveWindow, "window" | "afterWork">): string {
  return windowIdentity(item.window, item.afterWork);
}

function nextId(existing: PowerCurveWindow[]): string {
  const used = new Set(existing.map((item) => item.id));
  let n = existing.length + 1;
  while (used.has(`pcw-${n}`)) n += 1;
  return `pcw-${n}`;
}

function nextColor(
  existing: PowerCurveWindow[],
  reservedColors: readonly ThemeToken[]
): ThemeToken {
  const used = new Set([...existing.map((item) => item.color), ...reservedColors]);
  return (
    POWER_CURVE_WINDOW_COLORS.find((token) => !used.has(token)) ?? POWER_CURVE_WINDOW_COLORS[0]
  );
}

function nextCustomWindow(existing: PowerCurveWindow[]): TimeWindow {
  const used = new Set(existing.map((item) => windowKey(item)));
  let end = todayIso();
  for (let i = 0; i < 12; i += 1) {
    const start = addDaysIso(end, -90);
    const candidate: TimeWindow = { preset: "custom", start, end };
    if (!used.has(windowIdentity(candidate, 0))) return candidate;
    end = addDaysIso(start, -1);
  }
  return { preset: "custom" };
}

export function nextPowerCurveWindow(existing: PowerCurveWindow[]): TimeWindow | null {
  if (existing.length >= MAX_POWER_CURVE_WINDOWS) return null;
  const used = new Set(existing.map((item) => windowKey(item)));
  for (const preset of TIME_WINDOW_ROLLING_PRESETS) {
    if (!used.has(preset)) return { preset };
  }
  const custom = nextCustomWindow(existing);
  if (existing.some((item) => windowKey(item) === windowIdentity(custom, 0))) return null;
  return custom;
}

export function addPowerCurveWindow(
  existing: PowerCurveWindow[],
  reservedColors: readonly ThemeToken[] = []
): PowerCurveWindow[] | null {
  const window = nextPowerCurveWindow(existing);
  if (window === null) return null;
  if (existing.some((item) => windowKey(item) === windowIdentity(window, 0))) return null;
  return [
    ...existing,
    { id: nextId(existing), window, color: nextColor(existing, reservedColors), afterWork: 0 },
  ];
}

export function defaultPowerCurveWindows(): PowerCurveWindow[] {
  return [
    { id: "pcw-1", window: { preset: "3m" }, color: POWER_CURVE_WINDOW_COLORS[0], afterWork: 0 },
  ];
}
