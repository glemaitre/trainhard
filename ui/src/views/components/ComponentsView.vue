<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import WorkspaceLayout, { type WorkspaceNavItem } from "../../components/WorkspaceLayout.vue";
import ComponentsViewBreadcrumb from "./ComponentsViewBreadcrumb.vue";
import ComponentsViewCalendarEntry from "./ComponentsViewCalendarEntry.vue";
import ComponentsViewDropdown from "./ComponentsViewDropdown.vue";
import ComponentsViewExpandableCard from "./ComponentsViewExpandableCard.vue";
import ComponentsViewPrescription from "./ComponentsViewPrescription.vue";
import ComponentsViewTypography from "./ComponentsViewTypography.vue";
import ComponentsViewUserMenu from "./ComponentsViewUserMenu.vue";
import ComponentsViewWorkspace from "./ComponentsViewWorkspace.vue";

const catalogItems: WorkspaceNavItem[] = [
  { key: "dropdown", label: "Dropdown", icon: "fa-solid fa-caret-down" },
  { key: "breadcrumb", label: "Breadcrumb", icon: "fa-solid fa-shoe-prints" },
  { key: "user-menu", label: "User menu", icon: "fa-solid fa-user" },
  { key: "workspace", label: "Workspace", icon: "fa-solid fa-table-columns" },
  { key: "card", label: "Card", icon: "fa-solid fa-address-card" },
  { key: "calendar-entry", label: "Calendar entry", icon: "fa-solid fa-calendar-day" },
  { key: "prescription", label: "Prescription", icon: "fa-solid fa-chart-simple" },
  { key: "typography", label: "Typography", icon: "fa-solid fa-font" },
];

const catalogKeys = new Set(catalogItems.map((item) => item.key));

const route = useRoute();
const router = useRouter();

const activeTab = computed(() => {
  const hash = route.hash.replace(/^#/, "");
  return catalogKeys.has(hash) ? hash : "dropdown";
});

function onSelect(key: string) {
  if (!catalogKeys.has(key) || key === activeTab.value) return;
  void router.replace({ hash: `#${key}` });
}
</script>

<template>
  <WorkspaceLayout
    :active-tab="activeTab"
    :items="catalogItems"
    aria-label="Components library"
    @select="onSelect"
  >
    <div class="catalog">
      <h1>Components library</h1>
      <ComponentsViewDropdown v-if="activeTab === 'dropdown'" />
      <ComponentsViewBreadcrumb v-else-if="activeTab === 'breadcrumb'" />
      <ComponentsViewUserMenu v-else-if="activeTab === 'user-menu'" />
      <ComponentsViewWorkspace v-else-if="activeTab === 'workspace'" />
      <ComponentsViewExpandableCard v-else-if="activeTab === 'card'" />
      <ComponentsViewCalendarEntry v-else-if="activeTab === 'calendar-entry'" />
      <ComponentsViewPrescription v-else-if="activeTab === 'prescription'" />
      <ComponentsViewTypography v-else-if="activeTab === 'typography'" />
    </div>
  </WorkspaceLayout>
</template>

<style scoped>
.catalog {
  min-width: 0;
  padding: 1.25rem 0 2rem;
}

h1 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-page-title);
  font-weight: var(--font-weight-semibold);
}
</style>
