<script setup lang="ts">
import { computed, ref } from 'vue'
import WorkspaceLayout, {
  type WorkspaceNavItem,
} from '../../components/WorkspaceLayout.vue'

const refreshing = ref(false)

const items = computed<WorkspaceNavItem[]>(() => [
  { key: 'overview', label: 'Overview', icon: 'fa-solid fa-circle-info' },
  {
    key: 'analysis',
    label: 'Analysis',
    icon: 'fa-solid fa-chart-line',
    action: {
      icon: refreshing.value ? 'fa-solid fa-rotate fa-spin' : 'fa-solid fa-rotate',
      label: refreshing.value ? 'Refreshing…' : 'Refresh data',
      disabled: refreshing.value,
    },
  },
  {
    key: 'power-curve',
    label: 'Power curve',
    parentKey: 'analysis',
    icon: 'fa-solid fa-bolt',
  },
  {
    key: 'heart-rate',
    label: 'Heart rate',
    parentKey: 'analysis',
    icon: 'fa-solid fa-heart-pulse',
  },
  {
    key: 'laps',
    label: 'Laps',
    icon: 'fa-solid fa-flag-checkered',
    disabled: true,
  },
])

const activeTab = ref('analysis')
const activeAnchor = ref<string | null>('power-curve')

function onAction() {
  refreshing.value = true
  setTimeout(() => {
    refreshing.value = false
  }, 1200)
}

function onSelect(key: string) {
  const item = items.value.find((candidate) => candidate.key === key)
  if (!item || item.disabled) return
  if (!item.parentKey) {
    activeTab.value = key
    activeAnchor.value = key === 'analysis' ? 'power-curve' : null
    return
  }
  activeTab.value = item.parentKey
  activeAnchor.value = key
}
</script>

<template>
  <section class="playground">
    <h2>Nested workspace (tabs, foldable panel, cards)</h2>
    <div class="frame">
      <WorkspaceLayout
        :active-tab="activeTab"
        :active-anchor="activeAnchor"
        :items="items"
        aria-label="Fixture workspace"
        @select="onSelect"
        @action="onAction"
      >
        <article
          v-if="activeTab === 'overview'"
          id="block-overview"
          class="card"
          data-block-key="overview"
        >
          <h3>Overview</h3>
          <p>Tab with no side-panel children. The panel hides entirely.</p>
        </article>

        <template v-else>
          <article
            id="block-power-curve"
            class="card"
            data-block-key="power-curve"
          >
            <h3>Power curve</h3>
            <p>Anchor card. Use the side panel to jump here.</p>
          </article>
          <article
            id="block-heart-rate"
            class="card"
            data-block-key="heart-rate"
          >
            <h3>Heart rate</h3>
            <p>Second anchor card for the Analysis tab.</p>
          </article>
        </template>
      </WorkspaceLayout>
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1.5rem 0 2.5rem;
  color: var(--content-primary);
}

h2 {
  margin: 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.frame {
  height: 28rem;
  min-height: 28rem;
  overflow: hidden;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-primary);
}

.card {
  margin: 1rem 0;
  padding: 1rem 1.1rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}

h3 {
  margin: 0 0 0.4rem;
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
}

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}
</style>
