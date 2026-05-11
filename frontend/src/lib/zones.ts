import type { ZoneGroup, ZoneRow } from './api'

/** Pick the default group (`workoutTypeId` 0) or the first entry — mirrors TrainingPeaks UI. */
export function defaultGroup(
  groups: ZoneGroup[] | null | undefined,
): ZoneGroup | null {
  if (!groups || groups.length === 0) return null
  const def = groups.find((g) => (g.workoutTypeId ?? 0) === 0)
  return def ?? groups[0]
}

export function sortedZoneRows(
  zones: ZoneRow[] | null | undefined,
): ZoneRow[] {
  if (!zones?.length) return []
  return [...zones].sort((a, b) => a.minimum - b.minimum)
}
