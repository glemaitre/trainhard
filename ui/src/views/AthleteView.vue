<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api,
  type AthleteDetail,
  type AthleteEditPayload,
  type AthleteFtp,
  type AthleteHrMax,
  type AthleteMap,
  type AthletePmc,
  type AthletePowerCurve,
} from '../lib/api'
import WorkspaceLayout, {
  type WorkspaceNavItem,
} from '../components/WorkspaceLayout.vue'
import AthleteProfile from '../components/AthleteProfile.vue'
import AthleteSettings from '../components/AthleteSettings.vue'
import RolesCard from '../components/RolesCard.vue'
import SentInvitationsCard from '../components/SentInvitationsCard.vue'
import CalendarPanel from '../components/CalendarPanel.vue'
import TrainingSummaryChart from '../components/TrainingSummaryChart.vue'
import PmcChart from '../components/PmcChart.vue'
import PowerCurveCompare from '../components/PowerCurveCompare.vue'
import MapChart from '../components/MapChart.vue'
import FtpChart from '../components/FtpChart.vue'
import ZonesTable from '../components/ZonesTable.vue'
import HrZonesTable from '../components/HrZonesTable.vue'
import PlanningCalendar from '../components/PlanningCalendar.vue'
import PlanningSummary from '../components/PlanningSummary.vue'
import PlanningForecasting from '../components/PlanningForecasting.vue'
import { defaultGroup } from '../lib/zones'
import {
  clearCrumb,
  setCrumb,
  workspaceCrumbSelects,
} from '../composables/useBreadcrumb'
import { getViewMode, resolveViewMode, currentUser, viewMode, patchRoles } from '../lib/auth'

// Coefficient used to derive MAP from FTP when the user wants the Grappe
// column anchored on FTP. The 0.79 ratio matches Grappe's reference value
// for FTP ≈ 79% of MAP.
const MAP_FROM_FTP_RATIO = 0.79

const props = defineProps<{ athleteId: string }>()

const route = useRoute()
const router = useRouter()

const athlete = ref<AthleteDetail | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const activeSection = ref<string>('profile')
const activeBlock = ref<string | null>(null)
const workspace = ref<InstanceType<typeof WorkspaceLayout> | null>(null)

const TOP_SECTIONS = new Set([
  'profile',
  'training',
  'performance',
  'planning',
  'settings',
])
const LEGACY_SUBITEM_TO_SECTION: Record<string, string> = {
  overview: 'profile',
  summary: 'training',
  calendar: 'training',
  manager: 'performance',
  'power-curve': 'performance',
  hr: 'performance',
  map: 'performance',
  ftp: 'performance',
  'planning-summary': 'planning',
  'planning-calendar': 'planning',
  'planning-forecast': 'planning',
}
const LEGACY_BLOCK_KEYS: Record<string, string> = {
  overview: 'performance-settings',
  summary: 'weekly-training-summary',
}

function sectionFromRoute(): string {
  const s = String(route.query.section ?? '')
  if (TOP_SECTIONS.has(s)) return s
  return LEGACY_SUBITEM_TO_SECTION[s] ?? 'profile'
}

function blockFromRoute(): string | null {
  const hash = route.hash.replace(/^#/, '')
  if (hash) return LEGACY_BLOCK_KEYS[hash] ?? hash
  const s = String(route.query.section ?? '')
  if (!TOP_SECTIONS.has(s) && LEGACY_SUBITEM_TO_SECTION[s]) {
    return LEGACY_BLOCK_KEYS[s] ?? s
  }
  return null
}

function syncRouteState(scrollToBlock = false) {
  activeSection.value = sectionFromRoute()
  activeBlock.value = blockFromRoute()
  if (scrollToBlock && activeBlock.value) {
    nextTick(() => {
      workspace.value?.scrollElement
        ?.querySelector<HTMLElement>(`#block-${activeBlock.value}`)
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
  }
}

// --- Manager: Performance Manager Chart (loaded on first click) ---
const pmcData = ref<AthletePmc | null>(null)
const pmcLoading = ref(false)
const pmcError = ref<string | null>(null)
type PmcPeriod = '3m' | '6m' | '1y' | 'all'
const pmcPeriod = ref<PmcPeriod>('3m')

async function loadPmc() {
  if (!athlete.value) return
  pmcLoading.value = true
  pmcError.value = null
  try {
    pmcData.value = await api.athletePmc(athlete.value.athlete_id, {
      period: pmcPeriod.value,
    })
  } catch (e) {
    pmcError.value = (e as Error).message
  } finally {
    pmcLoading.value = false
  }
}

watch(pmcPeriod, () => {
  if (activeSection.value === 'performance') loadPmc()
})

// --- Power curve (loaded on first click) ---
// '3m' | '6m' | 'ytd' | a year encoded as its 4-digit string ('2025', '2024'…).
const pcPeriod = ref<string>('3m')
const pcData = ref<AthletePowerCurve | null>(null)
const pcLoading = ref(false)
const pcError = ref<string | null>(null)
const activityYears = ref<number[] | null>(null)

const currentYear = new Date().getFullYear()

// Years that aren't the current year — current year is already covered by 'ytd'.
const historicalYears = computed(() =>
  (activityYears.value ?? []).filter((y) => y !== currentYear),
)

function todayIso(): string {
  return new Date().toISOString().slice(0, 10)
}

async function loadActivityYears() {
  if (!athlete.value || activityYears.value !== null) return
  try {
    activityYears.value = await api.athleteActivityYears(athlete.value.athlete_id)
  } catch {
    activityYears.value = []
  }
}

// pcPeriod -> { period | start, end } shared by power-curve and MAP loaders.
// Specific years are encoded as their 4-digit string ('2025', '2024', …).
function pcOptsFromPeriod(): Parameters<typeof api.athletePowerCurve>[1] {
  const opts: Parameters<typeof api.athletePowerCurve>[1] = {}
  const p = pcPeriod.value
  if (p === '3m' || p === '6m') {
    opts.period = p
  } else if (p === 'ytd') {
    opts.start = `${currentYear}-01-01`
    opts.end = todayIso()
  } else {
    opts.start = `${p}-01-01`
    opts.end = `${p}-12-31`
  }
  return opts
}

async function loadPowerCurve() {
  if (!athlete.value) return
  pcLoading.value = true
  pcError.value = null
  try {
    pcData.value = await api.athletePowerCurve(
      athlete.value.athlete_id,
      pcOptsFromPeriod(),
    )
  } catch (e) {
    pcError.value = (e as Error).message
  } finally {
    pcLoading.value = false
  }
}

// --- MAP (Pinot & Grappe) ---
const mapData = ref<AthleteMap | null>(null)
const mapLoading = ref(false)
const mapError = ref<string | null>(null)

async function loadMap() {
  if (!athlete.value) return
  mapLoading.value = true
  mapError.value = null
  try {
    mapData.value = await api.athleteMap(
      athlete.value.athlete_id,
      pcOptsFromPeriod(),
    )
  } catch (e) {
    mapError.value = (e as Error).message
  } finally {
    mapLoading.value = false
  }
}

// --- FTP (4 methods) ---
const ftpData = ref<AthleteFtp | null>(null)
const ftpLoading = ref(false)
const ftpError = ref<string | null>(null)

async function loadFtp() {
  if (!athlete.value) return
  ftpLoading.value = true
  ftpError.value = null
  try {
    ftpData.value = await api.athleteFtp(
      athlete.value.athlete_id,
      pcOptsFromPeriod(),
    )
  } catch (e) {
    ftpError.value = (e as Error).message
  } finally {
    ftpLoading.value = false
  }
}

// All three Power-curve subviews share the same pcPeriod selector. On
// change, refresh them in parallel.
watch(pcPeriod, () => {
  if (activeSection.value !== 'performance') return
  loadPowerCurve()
  loadMap()
  loadFtp()
})

// --- Zones method picker ---
// Which value anchors each zones column. 'manual' lets the user type a value
// directly; 'tp' pulls from the TrainingPeaks-synced settings; on the MAP
// side, 'ftp' derives MAP from the currently-active FTP / 0.79.
type FtpMethod = 'ftp_20min' | 'ftp_60min' | 'ftp_cp2' | 'ftp_cp3'
type FtpSource = FtpMethod | 'manual' | 'tp'
type MapSource = 'estimate' | 'manual' | 'ftp'
const FTP_METHOD_LABELS: Record<FtpMethod, string> = {
  ftp_20min: '20-min × 0.95',
  ftp_60min: '60-min direct',
  ftp_cp2: 'CP (2-param)',
  ftp_cp3: 'CP (3-param Morton)',
}
const zonesFtpSource = ref<FtpSource | null>(null)
const zonesMapSource = ref<MapSource>('estimate')
const zonesFtpManual = ref<number | null>(null)
const zonesMapManual = ref<number | null>(null)

// Values read from the athlete's TrainingPeaks-synced settings, if any.
const tpFtp = computed<number | null>(() => {
  const group = defaultGroup(athlete.value?.settings?.powerZones)
  const t = group?.threshold
  return typeof t === 'number' && t > 0 ? t : null
})
const tpHrMax = computed<number | null>(() => {
  const group = defaultGroup(athlete.value?.settings?.heartRateZones)
  const m = group?.maximumHeartRate
  return typeof m === 'number' && m > 0 ? m : null
})

const availableFtpMethods = computed<FtpMethod[]>(() => {
  const d = ftpData.value
  if (!d) return []
  const all: FtpMethod[] = ['ftp_20min', 'ftp_60min', 'ftp_cp2', 'ftp_cp3']
  return all.filter((m) => d[m] != null)
})

// Pick a sensible default FTP source when ftpData first arrives or the
// previously-selected method disappears (e.g. user narrows the period and
// 60-min effort vanishes). Leaves 'manual' and 'tp' alone — those are
// explicit user choices.
watch(availableFtpMethods, (methods) => {
  if (zonesFtpSource.value === 'manual' || zonesFtpSource.value === 'tp') return
  if (methods.length === 0) {
    zonesFtpSource.value = null
  } else if (
    zonesFtpSource.value === null ||
    !methods.includes(zonesFtpSource.value as FtpMethod)
  ) {
    zonesFtpSource.value = methods[0]
  }
})

// Seed the manual input with whatever FTP was just shown so the user starts
// from a sensible value rather than a blank field.
watch(zonesFtpSource, (source, prevSource) => {
  if (source !== 'manual' || zonesFtpManual.value !== null) return
  const d = ftpData.value
  if (prevSource === 'tp' && tpFtp.value != null) {
    zonesFtpManual.value = Math.round(tpFtp.value)
    return
  }
  if (
    d &&
    prevSource &&
    prevSource !== 'manual' &&
    prevSource !== 'tp' &&
    d[prevSource as FtpMethod] != null
  ) {
    zonesFtpManual.value = Math.round(d[prevSource as FtpMethod] as number)
  }
})
watch(zonesMapSource, (source) => {
  if (source !== 'manual' || zonesMapManual.value !== null) return
  // Seed from whatever the table was showing — the estimate, the TP value,
  // or the FTP-derived value, in that order.
  const seed =
    mapData.value?.map_power ??
    (tpFtp.value != null ? tpFtp.value / MAP_FROM_FTP_RATIO : null)
  if (seed != null) zonesMapManual.value = Math.round(seed)
})

const zonesFtpValue = computed<number | null>(() => {
  const source = zonesFtpSource.value
  if (source === null) return null
  if (source === 'manual') {
    return zonesFtpManual.value && zonesFtpManual.value > 0
      ? zonesFtpManual.value
      : null
  }
  if (source === 'tp') return tpFtp.value
  return ftpData.value?.[source] ?? null
})

const zonesMapValue = computed<number | null>(() => {
  const source = zonesMapSource.value
  if (source === 'manual') {
    return zonesMapManual.value && zonesMapManual.value > 0
      ? zonesMapManual.value
      : null
  }
  if (source === 'ftp') {
    return zonesFtpValue.value != null
      ? zonesFtpValue.value / MAP_FROM_FTP_RATIO
      : null
  }
  return mapData.value?.map_power ?? null
})

// --- Heart rate ---
const hrData = ref<AthleteHrMax | null>(null)
const hrLoading = ref(false)
const hrError = ref<string | null>(null)
type HrSource = '3m' | '6m' | '1y' | 'manual' | 'tp'
const HR_SOURCE_LABELS: Record<Exclude<HrSource, 'manual' | 'tp'>, string> = {
  '3m': 'Last 3 months',
  '6m': 'Last 6 months',
  '1y': 'Last 12 months',
}
const hrSource = ref<HrSource>('3m')
const hrManual = ref<number | null>(null)

async function loadHrMax() {
  if (!athlete.value) return
  hrLoading.value = true
  hrError.value = null
  try {
    hrData.value = await api.athleteHrMax(athlete.value.athlete_id)
  } catch (e) {
    hrError.value = (e as Error).message
  } finally {
    hrLoading.value = false
  }
}

// Pre-fill the manual HR input from whatever was visible when the user
// switches to "manual" — saves them typing.
watch(hrSource, (source, prev) => {
  if (source !== 'manual' || hrManual.value !== null) return
  if (prev === 'tp' && tpHrMax.value != null) {
    hrManual.value = Math.round(tpHrMax.value)
    return
  }
  if (prev && prev !== 'manual' && prev !== 'tp' && hrData.value) {
    const v = hrData.value.periods[prev].hr_max
    if (v != null) hrManual.value = Math.round(v)
  }
})

const hrMaxValue = computed<number | null>(() => {
  const s = hrSource.value
  if (s === 'manual') {
    return hrManual.value && hrManual.value > 0 ? hrManual.value : null
  }
  if (s === 'tp') return tpHrMax.value
  return hrData.value?.periods[s].hr_max ?? null
})

function athleteDisplayName(): string {
  const a = athlete.value
  if (!a) return 'Athlete'
  const parts = [a.first_name, a.last_name].filter(Boolean)
  if (parts.length) return parts.join(' ')
  return a.email ?? 'Athlete'
}

function updateCrumb() {
  if (!athlete.value) {
    clearCrumb()
    return
  }
  const mode = currentUser.value ? resolveViewMode(currentUser.value) : getViewMode()
  if (mode === 'athlete') {
    clearCrumb()
    return
  }
  setCrumb({
    athlete: {
      athleteId: props.athleteId,
      label: athleteDisplayName(),
      to: `/athletes/${props.athleteId}`,
    },
    ...workspaceCrumbSelects(
      workspaceItems.value,
      activeSection.value,
      activeBlock.value,
      onSelect,
    ),
  })
}

async function load() {
  loading.value = true
  error.value = null
  athlete.value = null
  syncRouteState()
  try {
    athlete.value = await api.athlete(props.athleteId)
    if (isOwnProfile.value) await loadInvites()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
    syncRouteState(true)
    updateCrumb()
    await nextTick()
    refreshScrollspy()
  }
}

const isOwnProfile = computed(
  () => currentUser.value?.owned_athlete_id === props.athleteId,
)

const invites = ref<
  Array<{
    id: string
    kind: string
    athlete_id: string
    invitee_email: string | null
    expires_at: string
    accepted_at: string | null
  }>
>([])
const invitesLoading = ref(false)
const invitesError = ref<string | null>(null)

async function loadInvites() {
  invitesLoading.value = true
  invitesError.value = null
  try {
    invites.value = await api.listInvitations()
  } catch (e) {
    invitesError.value = (e as Error).message
  } finally {
    invitesLoading.value = false
  }
}

async function editAthlete(body: AthleteEditPayload) {
  await api.editAthlete(props.athleteId, body)
}
async function syncActivitiesFn() {
  await api.syncAthlete(props.athleteId)
}

const syncing = ref(false)
const syncError = ref<string | null>(null)

const syncAction = computed(() => {
  if (athlete.value?.tp_athlete_id == null) return undefined
  if (syncing.value) {
    return {
      icon: 'fa-solid fa-rotate fa-spin',
      label: 'Syncing activities…',
      disabled: true,
    }
  }
  if (syncError.value) {
    return {
      icon: 'fa-solid fa-triangle-exclamation',
      label: `Sync failed: ${syncError.value}`,
    }
  }
  return { icon: 'fa-solid fa-rotate', label: 'Sync activities' }
})

async function syncActivities() {
  syncing.value = true
  syncError.value = null
  try {
    await syncActivitiesFn()
    await load()
  } catch (e) {
    syncError.value = (e as Error).message
  } finally {
    syncing.value = false
  }
}
async function saveRoles(body: { is_coach: boolean; is_athlete: boolean }) {
  await patchRoles(body)
}

function loadWorkouts(start?: string, end?: string) {
  return api.workouts(props.athleteId, start, end)
}
function loadPmcRange(start: string, end: string) {
  return api.athletePmc(props.athleteId, { start, end })
}
function loadPlanned(start: string, end: string) {
  return api.plannedWorkouts(props.athleteId, { start, end })
}
function deletePlanned(id: number) {
  return api.deletePlannedWorkout(props.athleteId, id)
}
function loadTemplates() {
  return api.workoutTemplates()
}
async function createPlanned(body: {
  planned_day: string
  template_id: string
  notes?: string
}) {
  await api.createPlannedWorkout(props.athleteId, body)
}
function loadForecast(period: '3m' | '6m' | '1y' | 'all') {
  return api.athletePmc(props.athleteId, {
    period,
    forecastDays: 56,
    includePlanned: true,
  })
}

let scrollspyObserver: IntersectionObserver | null = null

function refreshScrollspy() {
  scrollspyObserver?.disconnect()
  const scrollElement = workspace.value?.scrollElement
  if (!scrollElement) return
  const els = Array.from(
    scrollElement.querySelectorAll<HTMLElement>('[data-block-key]'),
  )
  if (els.length === 0) {
    activeBlock.value = blockFromRoute()
    return
  }
  scrollspyObserver = new IntersectionObserver(
    (entries) => {
      const visible = entries.filter((e) => e.isIntersecting)
      if (visible.length === 0) return
      visible.sort(
        (a, b) => a.boundingClientRect.top - b.boundingClientRect.top,
      )
      activeBlock.value =
        (visible[0].target as HTMLElement).dataset.blockKey ?? null
    },
    {
      root: scrollElement,
      rootMargin: '-15% 0px -70% 0px',
      threshold: [0, 0.5, 1],
    },
  )
  els.forEach((el) => scrollspyObserver!.observe(el))
}

onMounted(load)
onBeforeUnmount(() => {
  clearCrumb()
  scrollspyObserver?.disconnect()
})
watch(() => props.athleteId, load)
watch([athlete, viewMode, activeSection, activeBlock], updateCrumb)

watch(
  () => [route.query.section, route.hash] as const,
  () => {
    if (!loading.value) {
      syncRouteState(true)
    }
  },
)

watch(activeSection, async () => {
  await nextTick()
  refreshScrollspy()
})

// Trigger section-specific loads when the active section changes (covers
// both sidebar clicks and direct ?section=<key> URL navigation).
watch(
  [activeSection, athlete],
  ([section, ath]) => {
    if (!ath) return
    if (section === 'performance') {
      if (!pmcData.value && !pmcLoading.value) loadPmc()
      loadActivityYears()
      if (!pcData.value && !pcLoading.value) loadPowerCurve()
      if (!mapData.value && !mapLoading.value) loadMap()
      if (!ftpData.value && !ftpLoading.value) loadFtp()
      if (!hrData.value && !hrLoading.value) loadHrMax()
    }
  },
  { immediate: true },
)

const workspaceItems = computed<WorkspaceNavItem[]>(() => {
  const items: WorkspaceNavItem[] = [
    { key: 'profile', label: 'Profile', icon: 'fa-solid fa-user' },
    {
      key: 'performance-settings',
      label: 'Performance settings',
      parentKey: 'profile',
      icon: 'fa-solid fa-bolt',
    },
  ]
  if (isOwnProfile.value) {
    items.push(
      {
        key: 'roles',
        label: 'Roles',
        parentKey: 'profile',
        icon: 'fa-solid fa-id-badge',
      },
      {
        key: 'sent-invitations',
        label: 'Sent invitations',
        parentKey: 'profile',
        icon: 'fa-solid fa-envelope',
      },
    )
  }
  items.push(
    {
      key: 'training',
      label: 'Training',
      icon: 'fa-solid fa-dumbbell',
      action: syncAction.value,
    },
    {
      key: 'weekly-training-summary',
      label: 'Weekly training summary',
      parentKey: 'training',
      icon: 'fa-solid fa-chart-column',
    },
    {
      key: 'weekly-summary',
      label: 'Weekly summary',
      parentKey: 'training',
      icon: 'fa-solid fa-chart-column',
    },
    {
      key: 'calendar',
      label: 'Calendar',
      parentKey: 'training',
      icon: 'fa-solid fa-calendar-days',
    },
    {
      key: 'performance',
      label: 'Performance',
      icon: 'fa-solid fa-gauge-high',
    },
    {
      key: 'manager',
      label: 'Performance manager',
      parentKey: 'performance',
      icon: 'fa-solid fa-chart-line',
    },
    {
      key: 'power-curve',
      label: 'Power curve',
      parentKey: 'performance',
      icon: 'fa-solid fa-bolt',
    },
    {
      key: 'map',
      label: 'MAP (Pinot & Grappe 2014)',
      parentKey: 'performance',
      icon: 'fa-solid fa-gauge-high',
    },
    {
      key: 'ftp',
      label: 'FTP',
      parentKey: 'performance',
      icon: 'fa-solid fa-stopwatch',
    },
    {
      key: 'training-zones',
      label: 'Training zones',
      parentKey: 'performance',
      icon: 'fa-solid fa-layer-group',
    },
    {
      key: 'hr',
      label: 'HRmax over recent windows',
      parentKey: 'performance',
      icon: 'fa-solid fa-heart-pulse',
    },
    {
      key: 'hr-zones',
      label: 'Heart rate zones (Grappe ESIE)',
      parentKey: 'performance',
      icon: 'fa-solid fa-layer-group',
    },
    {
      key: 'planning',
      label: 'Planning',
      icon: 'fa-solid fa-clipboard-list',
    },
    {
      key: 'planning-summary',
      label: 'Planned TSS by week',
      parentKey: 'planning',
      icon: 'fa-solid fa-list-check',
    },
    {
      key: 'planning-calendar',
      label: 'Planning calendar',
      parentKey: 'planning',
      icon: 'fa-solid fa-calendar-plus',
    },
    {
      key: 'planning-forecast',
      label: 'Forecast',
      parentKey: 'planning',
      icon: 'fa-solid fa-chart-line',
    },
    { key: 'settings', label: 'Settings', icon: 'fa-solid fa-gear' },
    {
      key: 'personal-info',
      label: 'Personal info',
      parentKey: 'settings',
      icon: 'fa-solid fa-id-card',
    },
    {
      key: 'integrations',
      label: 'Integrations',
      parentKey: 'settings',
      icon: 'fa-solid fa-plug',
    },
  )
  return items
})

async function onSelect(key: string) {
  const item = workspaceItems.value.find((i) => i.key === key)
  if (!item) return
  if (!item.parentKey) {
    activeSection.value = key
    activeBlock.value = null
    await router.replace({ query: { ...route.query, section: key }, hash: '' })
    workspace.value?.scrollElement?.scrollTo({ top: 0, behavior: 'smooth' })
    return
  }
  const parent = item.parentKey
  const switched = activeSection.value !== parent
  activeSection.value = parent
  activeBlock.value = key
  await router.replace({
    query: { ...route.query, section: parent },
    hash: `#${key}`,
  })
  if (switched) await nextTick()
  workspace.value?.scrollElement
    ?.querySelector<HTMLElement>(`#block-${key}`)
    ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function periodLabel(p: PmcPeriod): string {
  if (p === '3m') return 'last 3 months'
  if (p === '6m') return 'last 6 months'
  if (p === '1y') return 'last 12 months'
  return 'all time'
}

function pcPeriodLabel(p: string): string {
  if (p === '3m') return 'last 3 months'
  if (p === '6m') return 'last 6 months'
  if (p === 'ytd') return `${currentYear} year-to-date`
  return p
}
</script>

<template>
  <p v-if="loading" class="state">Loading…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>

  <WorkspaceLayout
    v-else-if="athlete"
    ref="workspace"
    :active-tab="activeSection"
    :active-anchor="activeBlock"
    :items="workspaceItems"
    aria-label="Athlete workspace"
    @select="onSelect"
    @action="syncActivities"
  >
    <div class="athlete-content">
      <template v-if="activeSection === 'profile'">
        <div
          id="block-performance-settings"
          data-block-key="performance-settings"
          class="block"
        >
          <AthleteProfile
            :athlete="athlete"
            :edit-athlete="editAthlete"
            @updated="load"
          />
        </div>
        <template v-if="isOwnProfile">
          <div id="block-roles" data-block-key="roles" class="block">
            <RolesCard :user="currentUser" :save-roles="saveRoles" />
          </div>
          <div
            id="block-sent-invitations"
            data-block-key="sent-invitations"
            class="block"
          >
            <SentInvitationsCard
              :invites="invites"
              :loading="invitesLoading"
              :error="invitesError"
            />
          </div>
        </template>
      </template>

      <template v-else-if="activeSection === 'training'">
        <div
          id="block-weekly-training-summary"
          data-block-key="weekly-training-summary"
          class="block"
        >
          <TrainingSummaryChart
            :athlete-id="props.athleteId"
            :load-workouts="loadWorkouts"
          />
        </div>
        <div
          id="block-weekly-summary"
          data-block-key="weekly-summary"
          class="block"
        >
          <CalendarPanel
            :athlete-id="props.athleteId"
            mode="weeks"
            :load-workouts="loadWorkouts"
            :load-pmc="loadPmcRange"
          />
        </div>
        <div id="block-calendar" data-block-key="calendar" class="block">
          <CalendarPanel
            :athlete-id="props.athleteId"
            mode="month"
            :load-workouts="loadWorkouts"
            :load-pmc="loadPmcRange"
          />
        </div>
      </template>

      <template v-else-if="activeSection === 'performance'">
        <section id="block-manager" data-block-key="manager" class="block">
          <section class="card pmc-card">
          <div class="card-header pmc-card-header">
            <h3>
              <i class="fa-solid fa-chart-line card-icon" aria-hidden="true"></i>
              Performance manager
              <span
                v-if="pmcData && pmcData.points.length > 0"
                class="pmc-info-wrap"
              >
                <button
                  type="button"
                  class="pmc-info-btn"
                  aria-label="Model details"
                >
                  <i class="fa-solid fa-circle-info" aria-hidden="true" />
                </button>
                <span class="pmc-tooltip" role="tooltip">
                  Fitness–fatigue model over {{ periodLabel(pmcPeriod) }}
                  · τ<sub>CTL</sub>={{ pmcData.tau_ctl }}d
                  · τ<sub>ATL</sub>={{ pmcData.tau_atl }}d
                  · {{ pmcData.ride_count }} TSS-bearing workouts.
                </span>
              </span>
            </h3>
            <label class="pmc-period">
              <span class="pmc-period-label">Window</span>
              <select v-model="pmcPeriod" class="pmc-period-select">
                <option value="3m">Last 3 months</option>
                <option value="6m">Last 6 months</option>
                <option value="1y">Last 12 months</option>
                <option value="all">All time</option>
              </select>
            </label>
          </div>
          <div class="card-content">
            <p v-if="pmcLoading" class="state-line text-muted">Loading PMC…</p>
            <p v-else-if="pmcError" class="state-line error">{{ pmcError }}</p>
            <PmcChart
              v-else-if="pmcData && pmcData.points.length > 0"
              :points="pmcData.points"
              :forecast-start="pmcData.forecast_start"
            />
            <p v-else class="state-line text-muted">
              No TSS data yet for this athlete. Sync some workouts first.
            </p>
          </div>
        </section>
        </section>

        <div class="pc-toolbar">
          <label class="pmc-period">
            <span class="pmc-period-label">Window</span>
            <select v-model="pcPeriod" class="pmc-period-select">
              <option value="3m">Last 3 months</option>
              <option value="6m">Last 6 months</option>
              <option value="ytd">{{ currentYear }} year-to-date</option>
              <option
                v-for="y in historicalYears"
                :key="y"
                :value="String(y)"
              >
                {{ y }}
              </option>
            </select>
          </label>
        </div>

        <section id="block-power-curve" data-block-key="power-curve" class="block">
        <section class="card pmc-card">
          <div class="card-header pmc-card-header">
            <h3>
              <i class="fa-solid fa-bolt card-icon" aria-hidden="true"></i>
              Power curve
              <span
                v-if="pcData && pcData.points.length > 0"
                class="pmc-info-wrap"
              >
                <button
                  type="button"
                  class="pmc-info-btn"
                  aria-label="Aggregation details"
                >
                  <i class="fa-solid fa-circle-info" aria-hidden="true" />
                </button>
                <span class="pmc-tooltip" role="tooltip">
                  Best power-duration curve over {{ pcPeriodLabel(pcPeriod) }}
                  · {{ pcData.ride_count }} rides aggregated.
                </span>
              </span>
            </h3>
          </div>
          <div class="card-content">
            <p v-if="pcLoading" class="state-line text-muted">
              Loading power curve…
            </p>
            <p v-else-if="pcError" class="state-line error">{{ pcError }}</p>
            <PowerCurveCompare
              v-else-if="pcData && pcData.points.length > 0"
              :ride="null"
              :athlete="pcData"
              :athlete-label="`Best (${pcPeriodLabel(pcPeriod)})`"
              :heading="false"
            />
            <p v-else class="state-line text-muted">
              No rides with power data in this window.
            </p>
          </div>
        </section>
        </section>

        <section id="block-map" data-block-key="map" class="block">
        <section class="card pmc-card">
          <div class="card-header pmc-card-header">
            <h3>
              <i class="fa-solid fa-gauge-high card-icon" aria-hidden="true"></i>
              MAP (Pinot & Grappe 2014)
              <span
                v-if="mapData && mapData.fit_points.length > 0"
                class="pmc-info-wrap"
              >
                <button
                  type="button"
                  class="pmc-info-btn"
                  aria-label="MAP method details"
                >
                  <i class="fa-solid fa-circle-info" aria-hidden="true" />
                </button>
                <span class="pmc-tooltip" role="tooltip">
                  Log-linear fit of PO vs. ln(t) on 10 min – 4 h record powers,
                  candidate scan over 3 – 7 min. MAP is the first candidate to
                  re-enter the ±2·SD band of the regression
                  · {{ mapData.ride_count }} rides aggregated.
                </span>
              </span>
            </h3>
          </div>
          <div class="card-content">
            <p v-if="mapLoading" class="state-line text-muted">
              Loading MAP regression…
            </p>
            <p v-else-if="mapError" class="state-line error">{{ mapError }}</p>
            <MapChart
              v-else-if="mapData && mapData.fit_points.length >= 3"
              :data="mapData"
            />
            <p v-else class="state-line text-muted">
              Not enough record powers in the 10 min – 4 h window to fit the
              regression. Try a wider period.
            </p>
          </div>
        </section>
        </section>

        <section id="block-ftp" data-block-key="ftp" class="block">
        <section class="card pmc-card">
          <div class="card-header pmc-card-header">
            <h3>
              <i class="fa-solid fa-stopwatch card-icon" aria-hidden="true"></i>
              FTP
              <span
                v-if="ftpData && ftpData.fit_points.length > 0"
                class="pmc-info-wrap"
              >
                <button
                  type="button"
                  class="pmc-info-btn"
                  aria-label="FTP method details"
                >
                  <i class="fa-solid fa-circle-info" aria-hidden="true" />
                </button>
                <span class="pmc-tooltip" role="tooltip">
                  Four estimators: P<sub>20</sub>·0.95, direct P<sub>60</sub>,
                  2-param CP (linear regression P = W'/t + CP on 3–20 min)
                  and 3-param Morton P = W'/(t−k) + CP. FTP = 0.96 × CP for the
                  CP methods · {{ ftpData.ride_count }} rides aggregated.
                </span>
              </span>
            </h3>
          </div>
          <div class="card-content">
            <p v-if="ftpLoading" class="state-line text-muted">
              Loading FTP estimate…
            </p>
            <p v-else-if="ftpError" class="state-line error">{{ ftpError }}</p>
            <FtpChart
              v-else-if="ftpData && ftpData.fit_points.length >= 2"
              :data="ftpData"
            />
            <p v-else class="state-line text-muted">
              Not enough record powers in the 3 – 20 min window to fit a CP
              model. Try a wider period.
            </p>
          </div>
        </section>
        </section>

        <section
          v-if="
            zonesFtpValue !== null &&
            (availableFtpMethods.length > 0 ||
              zonesFtpSource === 'manual' ||
              zonesFtpSource === 'tp')
          "
          id="block-training-zones"
          data-block-key="training-zones"
          class="block"
        >
        <section
          class="card pmc-card"
        >
          <div class="card-header pmc-card-header">
            <h3>
              <i class="fa-solid fa-layer-group card-icon" aria-hidden="true"></i>
              Training zones
            </h3>
            <div class="zones-controls">
              <label class="pmc-period">
                <span class="pmc-period-label">FTP from</span>
                <select v-model="zonesFtpSource" class="pmc-period-select">
                  <option
                    v-for="m in availableFtpMethods"
                    :key="m"
                    :value="m"
                  >
                    {{ FTP_METHOD_LABELS[m] }} ({{ Math.round(ftpData![m]!) }} W)
                  </option>
                  <option
                    value="tp"
                    :disabled="tpFtp === null"
                  >
                    TrainingPeaks zones<template v-if="tpFtp !== null"> ({{ Math.round(tpFtp) }} W)</template>
                    <template v-else> (not synced)</template>
                  </option>
                  <option value="manual">Manual override…</option>
                </select>
                <input
                  v-if="zonesFtpSource === 'manual'"
                  v-model.number="zonesFtpManual"
                  type="number"
                  min="50"
                  max="600"
                  step="1"
                  class="manual-input"
                  aria-label="Manual FTP (W)"
                />
                <span v-if="zonesFtpSource === 'manual'" class="manual-unit">W</span>
              </label>
              <label class="pmc-period">
                <span class="pmc-period-label">MAP from</span>
                <select v-model="zonesMapSource" class="pmc-period-select">
                  <option value="estimate">
                    Pinot &amp; Grappe
                    <template v-if="mapData?.map_power != null">
                      ({{ Math.round(mapData.map_power) }} W)
                    </template>
                  </option>
                  <option
                    value="ftp"
                    :disabled="zonesFtpValue === null"
                  >
                    FTP / 0.79<template v-if="zonesFtpValue !== null"> ({{ Math.round(zonesFtpValue / MAP_FROM_FTP_RATIO) }} W)</template>
                  </option>
                  <option value="manual">Manual override…</option>
                </select>
                <input
                  v-if="zonesMapSource === 'manual'"
                  v-model.number="zonesMapManual"
                  type="number"
                  min="100"
                  max="800"
                  step="1"
                  class="manual-input"
                  aria-label="Manual MAP (W)"
                />
                <span v-if="zonesMapSource === 'manual'" class="manual-unit">W</span>
              </label>
            </div>
          </div>
          <div class="card-content">
            <ZonesTable :ftp="zonesFtpValue" :map="zonesMapValue" />
          </div>
        </section>
        </section>

        <div id="block-hr" data-block-key="hr" class="block">
          <p v-if="hrLoading" class="state-line text-muted">Loading HRmax…</p>
        <p v-else-if="hrError" class="state-line error">{{ hrError }}</p>
        <section v-else-if="hrData" class="card pmc-card">
            <div class="card-header pmc-card-header">
              <h3>
                <i class="fa-solid fa-heart-pulse card-icon" aria-hidden="true"></i>
                HRmax over recent windows
              </h3>
            </div>
            <div class="card-content">
              <div class="hr-window-grid">
                <div
                  v-for="key in (['3m', '6m', '1y'] as const)"
                  :key="key"
                  class="hr-window-card"
                >
                  <div class="hr-window-label">
                    {{ HR_SOURCE_LABELS[key] }}
                  </div>
                  <div
                    v-if="hrData.periods[key].hr_max != null"
                    class="hr-window-value"
                  >
                    {{ Math.round(hrData.periods[key].hr_max!) }}
                    <span class="hr-window-unit">bpm</span>
                  </div>
                  <div v-else class="hr-window-value muted">—</div>
                  <div class="hr-window-meta">
                    <span v-if="hrData.periods[key].workout_count > 0">
                      {{ hrData.periods[key].workout_count }} workouts
                      <template v-if="hrData.periods[key].best_day">
                        · best on
                        <RouterLink
                          v-if="hrData.periods[key].best_workout_id"
                          :to="{
                            name: 'workout',
                            params: { workoutId: hrData.periods[key].best_workout_id },
                          }"
                          class="hr-best-link"
                        >
                          {{ hrData.periods[key].best_day }}
                        </RouterLink>
                        <template v-else>
                          {{ hrData.periods[key].best_day }}
                        </template>
                      </template>
                    </span>
                    <span v-else class="muted">No HR-bearing workouts</span>
                  </div>
                </div>
              </div>
            </div>
          </section>
        </div>

          <section
            v-if="hrData && hrMaxValue !== null"
            id="block-hr-zones"
            data-block-key="hr-zones"
            class="block card pmc-card"
          >
            <div class="card-header pmc-card-header">
              <h3>
                <i class="fa-solid fa-layer-group card-icon" aria-hidden="true"></i>
                Heart rate zones (Grappe ESIE)
              </h3>
              <label class="pmc-period">
                <span class="pmc-period-label">HRmax from</span>
                <select v-model="hrSource" class="pmc-period-select">
                  <option
                    v-for="key in (['3m', '6m', '1y'] as const)"
                    :key="key"
                    :value="key"
                    :disabled="hrData.periods[key].hr_max == null"
                  >
                    {{ HR_SOURCE_LABELS[key] }}
                    <template v-if="hrData.periods[key].hr_max != null">
                      ({{ Math.round(hrData.periods[key].hr_max!) }} bpm)
                    </template>
                    <template v-else>(no data)</template>
                  </option>
                  <option
                    value="tp"
                    :disabled="tpHrMax === null"
                  >
                    TrainingPeaks zones<template v-if="tpHrMax !== null"> ({{ Math.round(tpHrMax) }} bpm)</template>
                    <template v-else> (not synced)</template>
                  </option>
                  <option value="manual">Manual override…</option>
                </select>
                <input
                  v-if="hrSource === 'manual'"
                  v-model.number="hrManual"
                  type="number"
                  min="100"
                  max="230"
                  step="1"
                  class="manual-input"
                  aria-label="Manual HRmax (bpm)"
                />
                <span v-if="hrSource === 'manual'" class="manual-unit">bpm</span>
              </label>
            </div>
            <div class="card-content">
              <HrZonesTable :hr-max="hrMaxValue" />
            </div>
          </section>
      </template>

      <template v-else-if="activeSection === 'planning'">
        <div
          id="block-planning-summary"
          data-block-key="planning-summary"
          class="block"
        >
          <PlanningSummary
            :athlete-id="props.athleteId"
            :load-planned="loadPlanned"
          />
        </div>

        <section
          id="block-planning-calendar"
          data-block-key="planning-calendar"
          class="block"
        >
          <section class="card pmc-card">
            <div class="card-header pmc-card-header">
              <h3>
                <i class="fa-solid fa-calendar-plus card-icon" aria-hidden="true"></i>
                Planning calendar
              </h3>
            </div>
            <div class="card-content">
              <PlanningCalendar
                :athlete-id="props.athleteId"
                :load-planned="loadPlanned"
                :delete-planned="deletePlanned"
                :load-templates="loadTemplates"
                :create-planned="createPlanned"
              />
            </div>
          </section>
        </section>

        <div
          id="block-planning-forecast"
          data-block-key="planning-forecast"
          class="block"
        >
          <PlanningForecasting
            :athlete-id="props.athleteId"
            :load-forecast="loadForecast"
          />
        </div>
      </template>

      <template v-else-if="activeSection === 'settings'">
        <AthleteSettings
          :athlete="athlete"
          :edit-athlete="editAthlete"
          :sync-activities-fn="syncActivitiesFn"
          @updated="load"
        />
      </template>
    </div>
  </WorkspaceLayout>
</template>

<style scoped>
.state {
  padding: 2rem;
  color: var(--content-tertiary);
}
.state.error {
  color: var(--content-negative);
}

.athlete-content {
  width: 100%;
  min-width: 0;
  padding: 1.5rem 0 2.5rem;
  font-family: var(--font-family-workspace);
  color: var(--content-primary);
  font-size: var(--text-size-chart-title);
}

.block {
  scroll-margin-top: 1rem;
}
.block + .block,
.pc-toolbar + .block {
  margin-top: 1.25rem;
}

@media (max-width: 768px) {
  .athlete-content {
    padding: 1rem 0 2rem;
  }
}

.back-bar {
  margin-bottom: 0.9rem;
}
.breadcrumb-back {
  display: inline-block;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  color: var(--content-secondary);
  text-decoration: none;
  padding: 0.35rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--background-primary);
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}
.breadcrumb-back:hover {
  color: var(--color-brand);
  border-color: var(--color-brand);
  background: var(--background-tertiary);
}

.pc-toolbar {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 1.25rem;
}
.zones-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem 1rem;
  align-items: center;
}
.manual-input {
  font: inherit;
  font-size: var(--text-size-control);
  width: 5rem;
  padding: 0.3rem 0.4rem;
  margin-left: 0.35rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.manual-input:focus {
  outline: none;
  border-color: var(--color-brand);
  box-shadow: var(--focus-ring);
}
.manual-unit {
  margin-left: 0.25rem;
  font-size: var(--text-size-compact);
  color: var(--content-tertiary);
}
.hr-window-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 0.85rem;
}
.hr-window-card {
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
  padding: 0.85rem 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.hr-window-label {
  font-size: var(--text-size-caption);
  color: var(--content-tertiary);
  text-transform: uppercase;
  letter-spacing: var(--tracking-overline);
}
.hr-window-value {
  font-size: var(--text-size-page-stat);
  font-weight: var(--font-weight-bold);
  color: var(--content-primary);
  line-height: var(--line-height-tight);
}
.hr-window-value.muted {
  color: var(--content-tertiary);
  font-weight: var(--font-weight-medium);
}
.hr-window-unit {
  font-size: var(--text-size-control);
  font-weight: var(--font-weight-medium);
  color: var(--content-tertiary);
  margin-left: 0.2rem;
}
.hr-window-meta {
  font-size: var(--text-size-caption);
  color: var(--content-secondary);
}
.hr-window-meta .muted {
  color: var(--content-tertiary);
}
.hr-best-link {
  color: var(--color-brand);
  text-decoration: none;
  font-weight: var(--font-weight-semibold);
}
.hr-best-link:hover {
  text-decoration: underline;
}
</style>
