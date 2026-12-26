// Effort levels for after-work power curves: levels, snapping, and labels.

import { hasPositiveWeight } from "./format";

export const EFFORT_STEP_KJ = 500;
export const EFFORT_STEP_KJ_PER_KG = 5;

export const MAX_EFFORT_LABELS = 5;

export interface EffortQueryParams {
  afterKj?: number;
  afterKjPerKg?: number;
}

export function effortStep(perKg: boolean): number {
  return perKg ? EFFORT_STEP_KJ_PER_KG : EFFORT_STEP_KJ;
}

/** Discrete levels from 0 to the largest level not above `maxWork`. */
export function effortLevels(maxWork: number | null | undefined, perKg: boolean): number[] {
  const step = effortStep(perKg);
  const top = Math.max(0, Math.floor((maxWork ?? 0) / step));
  return Array.from({ length: top + 1 }, (_, index) => index * step);
}

/** Snap a level to the nearest step of the unit, never below zero. */
export function snapEffortLevel(level: number, perKg: boolean): number {
  const step = effortStep(perKg);
  return Math.max(0, Math.round(level / step) * step);
}

export function levelToAfterWork(
  level: number,
  perKg: boolean,
  weightKg: number | null | undefined
): number {
  if (!perKg) return level;
  return hasPositiveWeight(weightKg) ? level * weightKg : level;
}

export function afterWorkToLevel(
  afterWork: number,
  perKg: boolean,
  weightKg: number | null | undefined
): number {
  if (!perKg) return snapEffortLevel(afterWork, false);
  if (!hasPositiveWeight(weightKg)) return 0;
  return snapEffortLevel(afterWork / weightKg, true);
}

/** Snap a canonical kJ afterWork value to the nearest level of the given unit. */
export function snapAfterWork(
  afterWork: number,
  perKg: boolean,
  weightKg: number | null | undefined
): number {
  return levelToAfterWork(afterWorkToLevel(afterWork, perKg, weightKg), perKg, weightKg);
}

/** Snap an afterWork value down to a reachable level when it exceeds maxWork. */
export function clampAfterWorkToMax(
  afterWork: number,
  maxWork: number | null | undefined,
  perKg: boolean,
  weightKg: number | null | undefined
): number | null {
  if (maxWork == null) return null;
  const level = afterWorkToLevel(afterWork, perKg, weightKg);
  const maxLevel = Math.floor(maxWork / effortStep(perKg)) * effortStep(perKg);
  if (level <= maxLevel) return null;
  return levelToAfterWork(Math.max(0, maxLevel), perKg, weightKg);
}

export function formatEffortNumber(level: number): string {
  return level.toLocaleString("en-US", { maximumFractionDigits: 1 });
}

export function formatEffortLevel(level: number, perKg: boolean): string {
  const value = formatEffortNumber(level);
  return perKg ? `${value} kJ/kg` : `${value} kJ`;
}

export function formatWork(value: number | null | undefined, perKg: boolean): string {
  return value == null ? "—" : formatEffortLevel(value, perKg);
}

export function effortCaption(level: number, perKg: boolean): string {
  return level <= 0 ? "Fresh" : formatEffortLevel(level, perKg);
}

export function effortChip(level: number, perKg: boolean): string {
  return `≥${formatEffortLevel(level, perKg)}`;
}

export function effortValueText(level: number, perKg: boolean): string {
  if (level <= 0) return "Fresh";
  return `≥${formatEffortLevel(level, perKg)} before the effort`;
}

/** Request parameters carrying the effort level in the selected work unit. */
export function effortQueryParams(level: number, perKg: boolean): EffortQueryParams {
  if (perKg) return { afterKjPerKg: level };
  return level > 0 ? { afterKj: level } : {};
}

/**
 * Label indices that stay readable: always first, last and selected, plus
 * evenly spaced interior levels up to `maxLabels`.
 */
// shortcut: fixed 5-label cap, not width-based; revisit if the dropdown width changes.
export function thinEffortLabelIndices(
  count: number,
  selectedIndex: number,
  maxLabels = MAX_EFFORT_LABELS
): Set<number> {
  if (count <= 0) return new Set();
  if (count <= maxLabels) return new Set(Array.from({ length: count }, (_, i) => i));
  const selected = Math.min(Math.max(selectedIndex, 0), count - 1);
  const indices = new Set([0, count - 1, selected]);
  const slots = Math.max(0, maxLabels - indices.size);
  for (let i = 1; i <= slots; i += 1) {
    indices.add(Math.round((i * (count - 1)) / (slots + 1)));
  }
  return indices;
}
