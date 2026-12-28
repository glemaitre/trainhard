<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { SavedRouteSummary } from "../lib/api";
import { fmtKm, fmtMeters } from "../lib/format";

const PAGE_SIZE = 10;

const props = withDefaults(
  defineProps<{
    routes: SavedRouteSummary[];
    hoveredId?: number | null;
    canDelete?: boolean;
    canEdit?: boolean;
    canDuplicate?: boolean;
    selectable?: boolean;
    /** Replaces the name column with the position on the current page, matching map labels. */
    numbered?: boolean;
    emptyLabel?: string;
  }>(),
  {
    hoveredId: null,
    canDelete: false,
    canEdit: false,
    canDuplicate: false,
    selectable: false,
    numbered: false,
    emptyLabel: "No saved routes yet.",
  }
);

const emit = defineEmits<{
  hover: [id: number | null];
  select: [route: SavedRouteSummary];
  edit: [route: SavedRouteSummary];
  duplicate: [route: SavedRouteSummary];
  delete: [route: SavedRouteSummary];
  visible: [routes: SavedRouteSummary[]];
}>();

const page = ref(1);

const pageCount = computed(() => Math.max(1, Math.ceil(props.routes.length / PAGE_SIZE)));
const pagedRoutes = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE;
  return props.routes.slice(start, start + PAGE_SIZE);
});
const rangeLabel = computed(() => {
  const total = props.routes.length;
  if (total === 0) return "0 routes";
  const start = (page.value - 1) * PAGE_SIZE + 1;
  const end = Math.min(start + PAGE_SIZE - 1, total);
  return `${start}–${end} of ${total} routes`;
});

function updatedLabel(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso.slice(0, 10);
  return at.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

watch(
  () => props.routes.length,
  () => {
    page.value = 1;
  }
);
watch(pageCount, (count) => {
  if (page.value > count) page.value = count;
});
watch(pagedRoutes, (routes) => emit("visible", routes), { immediate: true });
</script>

<template>
  <div class="saved-routes-table">
    <p v-if="routes.length === 0" class="state">{{ emptyLabel }}</p>
    <div v-else class="table-scroll">
      <table>
        <colgroup>
          <col :class="numbered ? 'index-column' : 'name-column'" />
          <col />
          <col />
          <col />
          <col v-if="canEdit || canDuplicate || canDelete" class="actions-column" />
        </colgroup>
        <thead>
          <tr>
            <th>{{ numbered ? "#" : "Route" }}</th>
            <th class="number">Distance</th>
            <th class="number">Elevation</th>
            <th>Updated</th>
            <th v-if="canEdit || canDuplicate || canDelete" class="actions">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(route, index) in pagedRoutes"
            :key="route.id"
            :class="{ hovered: hoveredId === route.id, selectable }"
            :tabindex="selectable ? 0 : undefined"
            @mouseenter="emit('hover', route.id)"
            @mouseleave="emit('hover', null)"
            @click="selectable && emit('select', route)"
            @keydown.enter.self.prevent="selectable && emit('select', route)"
            @keydown.space.self.prevent="selectable && emit('select', route)"
          >
            <td>
              <span v-if="numbered" class="route-number">{{ index + 1 }}</span>
              <strong v-else>{{ route.name }}</strong>
            </td>
            <td class="number">{{ fmtKm(route.distance_m) }}</td>
            <td class="number">
              +{{ fmtMeters(route.ascent_m) }} / −{{ fmtMeters(route.descent_m) }}
            </td>
            <td>{{ updatedLabel(route.updated_at) }}</td>
            <td v-if="canEdit || canDuplicate || canDelete" class="actions">
              <div class="actions-row">
                <button
                  v-if="canEdit"
                  type="button"
                  class="btn-icon"
                  aria-label="Edit route"
                  title="Edit"
                  @click.stop="emit('edit', route)"
                >
                  <i class="fa-solid fa-pen" aria-hidden="true" />
                </button>
                <button
                  v-if="canDuplicate"
                  type="button"
                  class="btn-icon"
                  aria-label="Duplicate route"
                  title="Duplicate"
                  @click.stop="emit('duplicate', route)"
                >
                  <i class="fa-solid fa-copy" aria-hidden="true" />
                </button>
                <button
                  v-if="canDelete"
                  type="button"
                  class="btn-icon danger"
                  :aria-label="`Delete ${route.name}`"
                  title="Delete"
                  @click.stop="emit('delete', route)"
                >
                  <i class="fa-solid fa-trash" aria-hidden="true" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <nav v-if="pageCount > 1" class="pagination" aria-label="Saved routes pages">
        <span>{{ rangeLabel }}</span>
        <div class="page-actions">
          <button
            type="button"
            class="pager"
            aria-label="Previous page"
            :disabled="page === 1"
            @click="page -= 1"
          >
            <i class="fa-solid fa-chevron-left" aria-hidden="true" />
          </button>
          <span>Page {{ page }} of {{ pageCount }}</span>
          <button
            type="button"
            class="pager"
            aria-label="Next page"
            :disabled="page === pageCount"
            @click="page += 1"
          >
            <i class="fa-solid fa-chevron-right" aria-hidden="true" />
          </button>
        </div>
      </nav>
    </div>
  </div>
</template>

<style scoped>
.saved-routes-table {
  min-width: 0;
}

.state {
  margin: 0;
  color: var(--content-tertiary);
}

.table-scroll {
  max-width: 100%;
  overflow-x: auto;
}

table {
  width: 100%;
  min-width: 40rem;
  border-collapse: collapse;
  table-layout: fixed;
}

.name-column {
  width: 30%;
}

.index-column {
  width: var(--numbers-56);
}

/* Icon-only buttons, so the column only needs to fit them; the data columns
   share whatever width is left. */
.actions-column {
  width: var(--numbers-128);
}

th,
td {
  padding: var(--numbers-8) var(--numbers-10);
  border-bottom: var(--stroke-width-md) solid var(--border-primary);
  text-align: left;
  vertical-align: middle;
}

th {
  color: var(--content-secondary);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

td {
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  white-space: nowrap;
}

.number {
  font-variant-numeric: tabular-nums;
}

.number,
.actions {
  text-align: right;
}

.route-number {
  display: inline-flex;
  width: var(--numbers-24);
  height: var(--numbers-24);
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-on-brand);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

tbody tr.hovered,
tbody tr:hover {
  background: var(--background-hover);
}

tbody tr.selectable {
  cursor: pointer;
}

.pagination,
.page-actions {
  display: flex;
  align-items: center;
}

.pagination {
  justify-content: space-between;
  padding-top: var(--numbers-12);
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-16);
}

.page-actions {
  gap: var(--numbers-10);
}

.pager {
  display: inline-flex;
  width: var(--numbers-28);
  height: var(--numbers-28);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
}

.pager:disabled {
  color: var(--content-muted);
  cursor: default;
  opacity: 0.6;
}

.actions-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--numbers-8);
}
</style>
