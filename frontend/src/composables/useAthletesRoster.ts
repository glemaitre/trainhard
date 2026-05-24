import { ref } from 'vue'
import type { Athlete } from '../lib/api'

/** Shared roster cache for AthletesMenu and future consumers. */
export const athletesRosterCache = ref<Athlete[] | null>(null)

export function clearAthletesRosterCache(): void {
  athletesRosterCache.value = null
}
