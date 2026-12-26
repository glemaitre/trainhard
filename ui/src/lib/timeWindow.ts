// The window a chart is plotted over: a rolling preset, or an explicit date range.

export type TimeWindowPreset = "1m" | "3m" | "6m" | "1y" | "custom";

export interface TimeWindow {
  preset: TimeWindowPreset;
  /** ISO `YYYY-MM-DD`, only meaningful when `preset` is "custom". */
  start?: string;
  end?: string;
}

export const TIME_WINDOW_PRESET_LABELS: Record<TimeWindowPreset, string> = {
  "1m": "Last month",
  "3m": "Last 3 months",
  "6m": "Last 6 months",
  "1y": "Last 12 months",
  custom: "Custom range",
};

export const TIME_WINDOW_PRESETS: TimeWindowPreset[] = ["1m", "3m", "6m", "1y", "custom"];

/** Presets offered as menu rows; a custom window is set through its date fields. */
export const TIME_WINDOW_ROLLING_PRESETS: Exclude<TimeWindowPreset, "custom">[] = [
  "1m",
  "3m",
  "6m",
  "1y",
];

/** A month is Polar's 28-day recovery baseline rather than a calendar month. */
const PRESET_DAYS: Record<Exclude<TimeWindowPreset, "custom">, number> = {
  "1m": 28,
  "3m": 90,
  "6m": 180,
  "1y": 365,
};

/** Parse `YYYY-MM-DD` as a local date, so labels don't shift a day across timezones. */
function parseIso(iso: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return null;
  const [, y, m, d] = match;
  return new Date(Number(y), Number(m) - 1, Number(d));
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

export function toIsoDate(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function todayIso(): string {
  return toIsoDate(new Date());
}

export function addDaysIso(iso: string, days: number): string {
  const date = parseIso(iso);
  if (!date) return iso;
  date.setDate(date.getDate() + days);
  return toIsoDate(date);
}

export function formatIsoDay(iso: string): string {
  const date = parseIso(iso);
  if (!date) return iso;
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

/** True for a complete `YYYY-MM-DD` day with a plausible year. */
export function isIsoDay(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  // A half-typed year such as `0202` has the right shape but is not a date.
  if (year < 1900 || year > 2200) return false;
  const date = new Date(year, month - 1, day);
  return date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day;
}

export function isCompleteRange(window: TimeWindow): boolean {
  return (
    window.preset === "custom" &&
    window.start != null &&
    window.end != null &&
    isIsoDay(window.start) &&
    isIsoDay(window.end) &&
    window.start <= window.end
  );
}

/** Inclusive start/end matching the analytics `period` shortcuts. */
export function timeWindowBounds(window: TimeWindow): { start: string; end: string } {
  if (window.preset === "custom" && isCompleteRange(window)) {
    return { start: window.start!, end: window.end! };
  }
  const end = todayIso();
  const days = PRESET_DAYS[window.preset === "custom" ? "3m" : window.preset];
  return { start: addDaysIso(end, -days), end };
}

export function timeWindowLabel(window: TimeWindow): string {
  if (window.preset !== "custom") return TIME_WINDOW_PRESET_LABELS[window.preset];
  if (!isCompleteRange(window)) return TIME_WINDOW_PRESET_LABELS.custom;
  return `${formatIsoDay(window.start!)} – ${formatIsoDay(window.end!)}`;
}

/** Phrase used in chart titles, e.g. "from May 24, 2026 to Aug 22, 2026". */
export function timeWindowFromTo(window: TimeWindow): string {
  const { start, end } = timeWindowRangeLabels(window);
  return `from ${start} to ${end}`;
}

/** Both bounds formatted for display, for titles that style the dates on their own. */
export function timeWindowRangeLabels(window: TimeWindow): { start: string; end: string } {
  const { start, end } = timeWindowBounds(window);
  return { start: formatIsoDay(start), end: formatIsoDay(end) };
}

/** Days a rolling preset spans, for windows anchored on a day other than today. */
export function timeWindowPresetDays(preset: Exclude<TimeWindowPreset, "custom">): number {
  return PRESET_DAYS[preset];
}

/** Query params for the analytics endpoints, which take either `period` or `start`/`end`. */
export function timeWindowParams(window: TimeWindow): {
  period?: "3m" | "6m" | "1y";
  start?: string;
  end?: string;
} {
  // The endpoints only shorten 3m, 6m and 1y, so a month travels as bounds.
  if (window.preset === "1m") return timeWindowBounds(window);
  if (window.preset !== "custom") return { period: window.preset };
  if (!isCompleteRange(window)) return {};
  return { start: window.start, end: window.end };
}
