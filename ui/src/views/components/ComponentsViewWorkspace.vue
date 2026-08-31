<script setup lang="ts">
import { computed, ref } from "vue";
import ExpandableCard from "../../components/ExpandableCard.vue";
import SyncProgressLog from "../../components/SyncProgressLog.vue";
import WorkspaceLayout, { type WorkspaceNavItem } from "../../components/WorkspaceLayout.vue";
import WorkspaceStatsPane from "../../components/WorkspaceStatsPane.vue";

const refreshing = ref(false);

const items = computed<WorkspaceNavItem[]>(() => [
  { key: "overview", label: "Overview", icon: "fa-solid fa-circle-info" },
  {
    key: "analysis",
    label: "Analysis",
    icon: "fa-solid fa-chart-line",
  },
  {
    key: "power-curve",
    label: "Power curve",
    parentKey: "analysis",
    icon: "fa-solid fa-bolt",
  },
  {
    key: "heart-rate",
    label: "Heart rate",
    parentKey: "analysis",
    icon: "fa-solid fa-heart-pulse",
  },
  {
    key: "laps",
    label: "Laps",
    icon: "fa-solid fa-flag-checkered",
    disabled: true,
  },
]);

const activeTab = ref("analysis");
const activeAnchor = ref<string | null>("power-curve");

const action = computed(() => ({
  icon: refreshing.value ? "fa-solid fa-rotate fa-spin" : "fa-solid fa-rotate",
  label: refreshing.value ? "Refreshing…" : "Refresh data",
  disabled: refreshing.value,
}));

function onAction() {
  refreshing.value = true;
  setTimeout(() => {
    refreshing.value = false;
  }, 1200);
}

function onSelect(key: string) {
  const item = items.value.find((candidate) => candidate.key === key);
  if (!item || item.disabled) return;
  if (!item.parentKey) {
    activeTab.value = key;
    activeAnchor.value = key === "analysis" ? "power-curve" : null;
    return;
  }
  activeTab.value = item.parentKey;
  activeAnchor.value = key;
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
        :action="action"
        aria-label="Fixture workspace"
        @select="onSelect"
        @action="onAction"
      >
        <template #panel-stats="{ collapsed }">
          <WorkspaceStatsPane
            :map-watts="320"
            :ftp-watts="250"
            :hr-max-bpm="188"
            :ctl="50.2"
            :atl="54.3"
            :tsb="-4.1"
            map-set-on="2026-07-01"
            ftp-set-on="2026-07-01"
            hr-max-set-on="2026-05-18"
            pmc-day="2026-08-30"
            :collapsed="collapsed"
          />
        </template>
        <SyncProgressLog
          :open="refreshing"
          :running="refreshing"
          integration="TrainingPeaks"
          :current="refreshing ? 1 : 0"
          :total="3"
        />
        <ExpandableCard
          v-if="activeTab === 'overview'"
          id="block-overview"
          data-block-key="overview"
          title="Overview"
          icon="fa-solid fa-circle-info"
        >
          <p>Tab with no side-panel children. The panel hides entirely.</p>
        </ExpandableCard>

        <template v-else>
          <ExpandableCard
            id="block-power-curve"
            data-block-key="power-curve"
            title="Power curve"
            icon="fa-solid fa-bolt"
          >
            <p>Anchor card. Use the side panel to jump here.</p>
          </ExpandableCard>
          <ExpandableCard
            id="block-heart-rate"
            data-block-key="heart-rate"
            title="Heart rate"
            icon="fa-solid fa-heart-pulse"
          >
            <p>Second anchor card for the Analysis tab.</p>
          </ExpandableCard>
        </template>
      </WorkspaceLayout>
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-16);
}

h2 {
  margin: 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.frame {
  overflow: hidden;
  height: 28rem;
  min-height: 28rem;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-primary);
}

.frame :deep(.expandable-card + .expandable-card) {
  margin-top: var(--numbers-16);
}

p {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
}
</style>
