<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { api, type AthleteDetail, type AthletePmc } from '../lib/api'
import WorkoutSidebar, { type SidebarItem } from '../components/WorkoutSidebar.vue'
import AthleteOverview from '../components/AthleteOverview.vue'
import CalendarPanel from '../components/CalendarPanel.vue'
import PmcChart from '../components/PmcChart.vue'

const props = defineProps<{ athleteId: string }>()

const route = useRoute()
const router = useRouter()

const athlete = ref<AthleteDetail | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const activeSection = ref<string>('overview')

const athleteIdNum = computed(() => Number(props.athleteId))

function sectionFromRoute(): string {
  const s = route.query.section
  if (
    s === 'summary' ||
    s === 'calendar' ||
    s === 'overview' ||
    s === 'performance'
  )
    return s
  return 'overview'
}

// --- Performance Manager Chart (loaded on first click) ---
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

async function load() {
  loading.value = true
  error.value = null
  athlete.value = null
  activeSection.value = sectionFromRoute()
  try {
    athlete.value = await api.athlete(athleteIdNum.value)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
    activeSection.value = sectionFromRoute()
  }
}

onMounted(load)
watch(athleteIdNum, load)

watch(
  () => route.query.section,
  () => {
    if (!loading.value) {
      activeSection.value = sectionFromRoute()
    }
  },
)

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'overview', label: 'Overview', style: 'item' },
  // "Training" is a non-clickable group label for its two sub-items.
  { key: 'training', label: 'Training', style: 'header', disabled: true },
  { key: 'summary', label: 'Summary', style: 'sub-item' },
  { key: 'calendar', label: 'Calendar', style: 'sub-item' },
  { key: 'performance', label: 'Performance', style: 'item' },
])

function onSelect(key: string) {
  activeSection.value = key
  router.replace({
    query: { ...route.query, section: key },
  })
  window.scrollTo({ top: 0, behavior: 'smooth' })
  if (key === 'performance' && !pmcData.value) {
    loadPmc()
  }
}

function periodLabel(p: PmcPeriod): string {
  if (p === '3m') return 'last 3 months'
  if (p === '6m') return 'last 6 months'
  if (p === '1y') return 'last 12 months'
  return 'all time'
}
</script>

<template>
  <p v-if="loading" class="state">Loading…</p>
  <p v-else-if="error" class="state error">{{ error }}</p>

  <div v-else-if="athlete" class="athlete-page">
    <WorkoutSidebar
      :active="activeSection"
      :items="sidebarItems"
      @select="onSelect"
    />

    <div class="athlete-content">
      <div class="back-bar">
        <RouterLink to="/" class="breadcrumb-back">← Back to athletes</RouterLink>
      </div>

      <template v-if="activeSection === 'overview'">
        <AthleteOverview :athlete="athlete" @updated="load" />
      </template>

      <template v-else-if="activeSection === 'summary'">
        <CalendarPanel :athlete-id="athleteIdNum" mode="weeks" />
      </template>

      <template v-else-if="activeSection === 'calendar'">
        <CalendarPanel :athlete-id="athleteIdNum" mode="month" />
      </template>

      <template v-else-if="activeSection === 'performance'">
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
      </template>
    </div>
  </div>
</template>

<style scoped>
.state {
  padding: 2rem;
  color: var(--text-tertiary);
}
.state.error {
  color: var(--status-error);
}

.athlete-page {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  align-items: start;
  min-height: calc(100vh - var(--navbar-height));
  font-family: 'Plus Jakarta Sans', Inter, system-ui, sans-serif;
  color: var(--text-primary);
  background: var(--bg-primary);
  font-size: 0.92rem;
}
.athlete-content {
  max-width: 1100px;
  padding: 1.5rem 2rem 2.5rem;
  min-width: 0;
}

@media (max-width: 768px) {
  .athlete-page {
    grid-template-columns: 1fr;
  }
  .athlete-content {
    padding: 1rem 1rem 2rem;
  }
}

.back-bar {
  margin-bottom: 0.9rem;
}
.breadcrumb-back {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--text-secondary);
  text-decoration: none;
  padding: 0.35rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--bg-primary);
  transition:
    color 0.12s ease,
    border-color 0.12s ease,
    background 0.12s ease;
}
.breadcrumb-back:hover {
  color: var(--brand-primary);
  border-color: var(--brand-primary);
  background: var(--bg-tertiary);
}

.pmc-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}
.pmc-period {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}
.pmc-period-label {
  font-size: 0.78rem;
  color: var(--text-tertiary);
}
.pmc-period-select {
  font: inherit;
  font-size: 0.85rem;
  padding: 0.3rem 0.55rem;
  border: 1px solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--bg-primary);
  color: var(--text-primary);
  cursor: pointer;
}
/* Info-icon + popover tooltip inline with the section title. The wrap uses
 * vertical-align: middle so the icon sits on the title's optical middle
 * rather than its baseline (inline-flex would otherwise align to baseline). */
.pmc-info-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
  margin-left: 0.2rem;
}
.pmc-info-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: help;
  /* em (not rem) so the icon scales with the surrounding h3. */
  font-size: 0.85em;
  line-height: 1;
}
.pmc-info-btn i {
  display: block;
  line-height: 1;
}
.pmc-info-btn:hover,
.pmc-info-btn:focus-visible {
  color: var(--brand-primary);
  outline: none;
}
.pmc-tooltip {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  min-width: 18rem;
  max-width: 24rem;
  padding: 0.55rem 0.7rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-primary);
  background: var(--bg-primary);
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.12);
  font-size: 0.78rem;
  font-weight: 400;
  color: var(--text-secondary);
  line-height: 1.45;
  white-space: normal;
  visibility: hidden;
  opacity: 0;
  transition: opacity 0.12s ease, visibility 0.12s ease;
  z-index: 5;
  pointer-events: none;
}
.pmc-info-wrap:hover .pmc-tooltip,
.pmc-info-wrap:focus-within .pmc-tooltip {
  visibility: visible;
  opacity: 1;
}
.state-line {
  margin: 0.4rem 0;
}
.state-line.error {
  color: var(--status-error);
}
</style>
