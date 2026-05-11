<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { api, type AthleteDetail } from '../lib/api'
import WorkoutSidebar, { type SidebarItem } from '../components/WorkoutSidebar.vue'
import AthleteOverview from '../components/AthleteOverview.vue'
import CalendarPanel from '../components/CalendarPanel.vue'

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
  if (s === 'calendar' || s === 'overview') return s
  return 'overview'
}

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
  { key: 'calendar', label: 'Calendar', style: 'item' },
])

function onSelect(key: string) {
  activeSection.value = key
  router.replace({
    query: { ...route.query, section: key },
  })
  window.scrollTo({ top: 0, behavior: 'smooth' })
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

      <template v-else-if="activeSection === 'calendar'">
        <CalendarPanel :athlete-id="athleteIdNum" />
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
  color: #b91c1c;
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
</style>
