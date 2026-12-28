<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import type { SavedRouteDetail, SavedRouteSummary } from "../lib/api";
import type {
  PlannedRoute,
  PlannedRouteWaypoint,
  RouteElevation,
  RouteLeg,
} from "../lib/plannedRoute";
import {
  boundsIntersect,
  CLUSTER_CELL_PX,
  clusterByGrid,
  POLYLINE_MIN_ZOOM,
  routesInViewport,
  shouldDrawPolylines,
  type LatLngBoundsBox,
} from "../lib/savedRouteMap";
import { readThemeToken } from "../lib/theme";
import ConfirmDialog from "./ConfirmDialog.vue";
import ExpandableCard from "./ExpandableCard.vue";
import ResizablePlot from "./ResizablePlot.vue";
import SavedRouteEditorDrawer from "./SavedRouteEditorDrawer.vue";
import SavedRoutesTable from "./SavedRoutesTable.vue";

const props = withDefaults(
  defineProps<{
    loadSavedRoutes: () => Promise<SavedRouteSummary[]>;
    loadSavedRoute: (id: number) => Promise<SavedRouteDetail>;
    createSavedRoute: (geometry: PlannedRoute) => Promise<SavedRouteDetail>;
    patchSavedRoute: (id: number, geometry: PlannedRoute) => Promise<SavedRouteDetail>;
    duplicateSavedRoute: (id: number, geometry: PlannedRoute) => Promise<SavedRouteDetail>;
    deleteSavedRoute: (id: number) => Promise<void>;
    routeLeg?: RouteLeg;
    routeElevation?: RouteElevation;
  }>(),
  {
    routeLeg: (start, end) => Promise.resolve([start, end]),
    routeElevation: (points: PlannedRouteWaypoint[]) => Promise.resolve(points.map(() => null)),
  }
);
const emit = defineEmits<{
  expanded: [isExpanded: boolean];
}>();

const routes = ref<SavedRouteSummary[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);
const hoveredId = ref<number | null>(null);
const pendingDelete = ref<SavedRouteSummary | null>(null);
const editingRoute = ref<SavedRouteDetail | null>(null);
const editorOpen = ref(false);
const editorMode = ref<"new" | "edit" | "duplicate">("edit");
const editorSaving = ref(false);
const editorError = ref<string | null>(null);
const expanded = ref(false);
const listedViewport = ref<LatLngBoundsBox | null>(null);
const visiblePage = ref<SavedRouteSummary[]>([]);
const mapEl = ref<HTMLDivElement | null>(null);
const card = ref<{ expand: () => void } | null>(null);

let map: L.Map | null = null;
let layers: L.Layer[] = [];
const polylines = new Map<number, L.Polyline>();
const badges = new Map<number, L.Marker>();
let clusters: { ids: number[]; marker: L.Marker }[] = [];
let sizeObserver: ResizeObserver | null = null;
let invalidateTimer: number | null = null;
let fitted = false;

const listedRoutes = computed(() => routesInViewport(routes.value, listedViewport.value));
const deleteMessage = computed(() =>
  pendingDelete.value ? `Are you sure you want to delete "${pendingDelete.value.name}"?` : ""
);

function viewportBox(): LatLngBoundsBox | null {
  if (!map) return null;
  const bounds = map.getBounds();
  return {
    south: bounds.getSouth(),
    west: bounds.getWest(),
    north: bounds.getNorth(),
    east: bounds.getEast(),
  };
}

function captureListing() {
  listedViewport.value = viewportBox();
}

function routeColor(id: number, emphasize: boolean): string {
  if (hoveredId.value != null && hoveredId.value !== id) {
    return readThemeToken("--border-muted");
  }
  return readThemeToken(emphasize ? "--map-route-selected" : "--map-route");
}

function clearLayers() {
  layers.forEach((layer) => layer.remove());
  layers = [];
  polylines.clear();
  badges.clear();
  clusters = [];
}

function applyHighlight() {
  for (const [id, line] of polylines) {
    const emphasize = hoveredId.value === id;
    line.setStyle({
      color: routeColor(id, emphasize),
      weight: emphasize ? 5 : 3,
      opacity: hoveredId.value != null && !emphasize ? 0.35 : 0.9,
    });
    if (emphasize) line.bringToFront();
  }
  badges.forEach((badge, id) => {
    badge.getElement()?.classList.toggle("hovered", hoveredId.value === id);
  });
  for (const cluster of clusters) {
    const hovered = hoveredId.value != null && cluster.ids.includes(hoveredId.value);
    cluster.marker.getElement()?.classList.toggle("hovered", hovered);
  }
}

function memberBounds(ids: number[]): L.LatLngBounds | null {
  const members = routes.value.filter((route) => ids.includes(route.id));
  if (members.length === 0) return null;
  const corners = members.flatMap((route): L.LatLngTuple[] => [
    [route.south, route.west],
    [route.north, route.east],
  ]);
  return L.latLngBounds(corners);
}

function badgeIcon(position: number): L.DivIcon {
  return L.divIcon({
    className: "route-record-marker",
    html: `<div class="route-record-badge">${position}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

function renderNumberedPage() {
  if (!map) return;
  visiblePage.value.forEach((route, index) => {
    const latlngs = route.preview_points.map((point): L.LatLngTuple => [point.lat, point.lng]);
    if (latlngs.length < 2) return;
    const hover = () => {
      hoveredId.value = route.id;
    };
    const unhover = () => {
      if (hoveredId.value === route.id) hoveredId.value = null;
    };
    const line = L.polyline(latlngs, {
      color: routeColor(route.id, false),
      weight: 3,
      opacity: 0.9,
    });
    line.on("mouseover", hover).on("mouseout", unhover);
    line.on("click", () => {
      map?.fitBounds(line.getBounds().pad(0.15));
    });
    line.addTo(map!);
    layers.push(line);
    polylines.set(route.id, line);
    const badge = L.marker(latlngs[Math.floor(latlngs.length / 2)], {
      icon: badgeIcon(index + 1),
      keyboard: false,
    }).addTo(map!);
    badge.on("mouseover", hover).on("mouseout", unhover);
    layers.push(badge);
    badges.set(route.id, badge);
  });
  applyHighlight();
}

function renderMap() {
  if (!map) return;
  clearLayers();
  if (routes.value.length === 0) return;
  if (expanded.value) {
    renderNumberedPage();
    return;
  }
  const zoom = map.getZoom();
  const viewport = viewportBox();
  const visible = viewport
    ? routes.value.filter((route) => boundsIntersect(route, viewport))
    : routes.value;
  const clusterSource = zoom < POLYLINE_MIN_ZOOM ? routes.value : visible;
  if (!shouldDrawPolylines(zoom, visible.length)) {
    const items = clusterSource.map((route) => {
      const point = map!.latLngToLayerPoint(L.latLng(route.centroid_lat, route.centroid_lng));
      return { id: route.id, x: point.x, y: point.y };
    });
    const grouped = clusterByGrid(items, CLUSTER_CELL_PX);
    for (const cluster of grouped) {
      const latlng = map.layerPointToLatLng(L.point(cluster.x, cluster.y));
      const marker = L.marker(latlng, {
        icon: L.divIcon({
          className: "route-cluster",
          html: `<span>${cluster.ids.length}</span>`,
          iconSize: [28, 28],
          iconAnchor: [14, 14],
        }),
      });
      marker.on("click", () => {
        const bounds = memberBounds(cluster.ids);
        if (bounds) {
          card.value?.expand();
          map?.fitBounds(bounds.pad(0.2));
        }
      });
      marker.on("mouseover", () => {
        if (cluster.ids.length === 1) hoveredId.value = cluster.ids[0];
      });
      marker.on("mouseout", () => {
        if (cluster.ids.length === 1 && hoveredId.value === cluster.ids[0]) hoveredId.value = null;
      });
      marker.addTo(map);
      layers.push(marker);
      clusters.push({ ids: cluster.ids, marker });
    }
    applyHighlight();
    return;
  }
  for (const route of visible) {
    const latlngs = route.preview_points.map((point): L.LatLngExpression => [point.lat, point.lng]);
    if (latlngs.length < 2) continue;
    const line = L.polyline(latlngs, {
      color: routeColor(route.id, false),
      weight: 3,
      opacity: 0.9,
    });
    line.on("mouseover", () => {
      hoveredId.value = route.id;
    });
    line.on("mouseout", () => {
      if (hoveredId.value === route.id) hoveredId.value = null;
    });
    line.on("click", () => {
      map?.fitBounds(line.getBounds().pad(0.15));
    });
    line.addTo(map);
    layers.push(line);
    polylines.set(route.id, line);
  }
  applyHighlight();
}

function fitIfNeeded() {
  if (!map || fitted || routes.value.length === 0) return;
  const bounds = L.latLngBounds(
    routes.value.flatMap((route): L.LatLngTuple[] => [
      [route.south, route.west],
      [route.north, route.east],
    ])
  );
  map.fitBounds(bounds.pad(0.15), { maxZoom: 10 });
  fitted = true;
}

async function load(options: { fit?: boolean } = {}) {
  loading.value = true;
  error.value = null;
  try {
    routes.value = await props.loadSavedRoutes();
    if (options.fit !== false) {
      fitted = false;
      fitIfNeeded();
    }
    if (expanded.value) captureListing();
    renderMap();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

async function openEditor(route: SavedRouteSummary, mode: "edit" | "duplicate") {
  editorError.value = null;
  try {
    editorMode.value = mode;
    editingRoute.value = await props.loadSavedRoute(route.id);
    editorOpen.value = true;
  } catch (e) {
    error.value = (e as Error).message;
  }
}

function openNewRoute() {
  editingRoute.value = null;
  editorMode.value = "new";
  editorError.value = null;
  editorOpen.value = true;
}

function closeEditor() {
  editorOpen.value = false;
  editingRoute.value = null;
}

async function saveRoute(geometry: PlannedRoute) {
  const target = editingRoute.value;
  if (editorMode.value !== "new" && !target) return;
  editorSaving.value = true;
  editorError.value = null;
  try {
    if (editorMode.value === "new") {
      await props.createSavedRoute(geometry);
    } else if (editorMode.value === "edit") {
      await props.patchSavedRoute(target!.id, geometry);
    } else {
      await props.duplicateSavedRoute(target!.id, geometry);
    }
    closeEditor();
    await load();
  } catch (e) {
    editorError.value = (e as Error).message;
  } finally {
    editorSaving.value = false;
  }
}

async function confirmDelete() {
  const target = pendingDelete.value;
  if (!target) return;
  try {
    await props.deleteSavedRoute(target.id);
    pendingDelete.value = null;
    if (hoveredId.value === target.id) hoveredId.value = null;
    await load();
  } catch (e) {
    error.value = (e as Error).message;
    pendingDelete.value = null;
  }
}

function initializeMap() {
  if (!mapEl.value) return;
  map = L.map(mapEl.value).setView([46.8, 8.2], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap",
    maxZoom: 19,
  }).addTo(map);
  map.on("zoomend moveend", () => {
    if (expanded.value) captureListing();
    renderMap();
  });
  invalidateTimer = window.setTimeout(() => {
    invalidateTimer = null;
    map?.invalidateSize();
  }, 0);
  if (typeof ResizeObserver === "undefined") return;
  sizeObserver = new ResizeObserver(() => map?.invalidateSize());
  sizeObserver.observe(mapEl.value);
}

function onCardExpanded(open: boolean) {
  expanded.value = open;
  if (open) captureListing();
  else listedViewport.value = null;
  emit("expanded", open);
  map?.invalidateSize();
  renderMap();
}

onMounted(() => {
  initializeMap();
  void load();
});
onBeforeUnmount(() => {
  if (invalidateTimer != null) {
    clearTimeout(invalidateTimer);
    invalidateTimer = null;
  }
  clearLayers();
  sizeObserver?.disconnect();
  sizeObserver = null;
  map?.remove();
  map = null;
});

watch(hoveredId, applyHighlight);
watch(visiblePage, renderMap);

defineExpose({
  expand: () => card.value?.expand(),
  reload: load,
});
</script>

<template>
  <ExpandableCard
    ref="card"
    title="Route records"
    icon="fa-solid fa-route"
    aria-label="Route records"
    @expanded="onCardExpanded"
  >
    <template #actions>
      <button
        type="button"
        class="btn-icon large"
        aria-label="Add route record"
        title="Add route"
        @click="openNewRoute"
      >
        <i class="fa-solid fa-plus" aria-hidden="true" />
      </button>
    </template>
    <div class="route-records">
      <p v-if="loading && routes.length === 0" class="state">Loading saved routes…</p>
      <p v-else-if="error && routes.length === 0" class="state error" role="alert">{{ error }}</p>
      <p v-else-if="routes.length === 0" class="state">
        Routes appear here when you save a planned workout that has a drawn or library-picked route.
      </p>
      <p v-if="error && routes.length > 0" class="state error" role="alert">{{ error }}</p>
      <ResizablePlot storage-key="route-records-map" label="Resize map height">
        <div ref="mapEl" class="map" />
      </ResizablePlot>
    </div>
    <template #expandableContent>
      <section
        id="block-route-record-list"
        data-block-key="route-record-list"
        class="route-list"
        aria-labelledby="route-record-list-title"
      >
        <h2 id="route-record-list-title">Route list</h2>
        <SavedRoutesTable
          :routes="listedRoutes"
          :hovered-id="hoveredId"
          can-edit
          can-duplicate
          can-delete
          numbered
          empty-label="No saved routes in this map view."
          @hover="hoveredId = $event"
          @edit="openEditor($event, 'edit')"
          @duplicate="openEditor($event, 'duplicate')"
          @delete="pendingDelete = $event"
          @visible="visiblePage = $event"
        />
      </section>
    </template>
  </ExpandableCard>
  <ConfirmDialog
    :open="pendingDelete != null"
    title="Delete saved route"
    :message="deleteMessage"
    confirm-text="Delete"
    @cancel="pendingDelete = null"
    @confirm="confirmDelete"
  />
  <SavedRouteEditorDrawer
    :open="editorOpen"
    :mode="editorMode"
    :route="editingRoute"
    :saving="editorSaving"
    :error="editorError"
    :load-saved-routes="loadSavedRoutes"
    :load-saved-route="loadSavedRoute"
    :route-leg="routeLeg"
    :route-elevation="routeElevation"
    @close="closeEditor"
    @save="saveRoute"
  />
</template>

<style scoped>
.route-records {
  display: grid;
  gap: var(--numbers-12);
}

.route-list {
  display: grid;
  gap: var(--numbers-12);
  scroll-margin-top: var(--numbers-16);
}

.route-list h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
}

.state {
  margin: 0;
  color: var(--content-tertiary);
}

.state.error {
  color: var(--content-negative);
}

.map {
  height: var(--chart-height, clamp(400px, 68vh, 820px));
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-md);
}

:deep(.route-cluster) {
  display: flex;
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) solid var(--map-marker-border);
  border-radius: 50%;
  background: var(--map-route);
  color: var(--content-inverse);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
}

:deep(.route-cluster.hovered) {
  background: var(--map-route-selected);
}

:deep(.route-record-marker) {
  border: 0;
  background: transparent;
}

:deep(.route-record-badge) {
  display: flex;
  width: var(--numbers-24);
  height: var(--numbers-24);
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) solid var(--map-marker-border);
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-on-brand);
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-none);
}

:deep(.route-record-marker.hovered .route-record-badge) {
  background: var(--map-route-selected);
  transform: scale(1.15);
}
</style>
