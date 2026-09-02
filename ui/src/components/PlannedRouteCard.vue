<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import type {
  PlannedRoute,
  PlannedRoutePoint,
  PlannedRouteWaypoint,
  RouteElevation,
  RouteLeg,
} from "../lib/plannedRoute";
import {
  clonePlannedRoute,
  downloadPlannedRouteGpx,
  emptyPlannedRoute,
  limitRouteCoordinates,
  routePoints,
} from "../lib/plannedRoute";
import { readThemeToken } from "../lib/theme";
import type { SavedRouteDetail, SavedRouteSummary } from "../lib/api";
import { routesInViewport, type LatLngBoundsBox } from "../lib/savedRouteMap";
import ExpandableCard from "./ExpandableCard.vue";
import PlannedRouteElevationChart from "./PlannedRouteElevationChart.vue";
import ResizablePlot from "./ResizablePlot.vue";
import SavedRoutesTable from "./SavedRoutesTable.vue";

/** Transparent ring around each marker so grabbing it does not require pixel accuracy. */
const HIT_PADDING = 5;
/** Pixels a route-line drag must travel before it inserts a waypoint instead of counting as a click. */
const DRAG_THRESHOLD = 10;

const props = withDefaults(
  defineProps<{
    modelValue?: PlannedRoute | null;
    routeLeg?: RouteLeg;
    routeElevation?: RouteElevation;
    name?: string;
    initiallyEditable?: boolean;
    editable?: boolean;
    loadSavedRoutes?: () => Promise<SavedRouteSummary[]>;
    loadSavedRoute?: (id: number) => Promise<SavedRouteDetail>;
  }>(),
  {
    modelValue: null,
    name: "Planned route",
    initiallyEditable: false,
    editable: true,
    routeLeg: (start, end) => Promise.resolve([start, end]),
    routeElevation: (points: PlannedRouteWaypoint[]) => Promise.resolve(points.map(() => null)),
  }
);
const emit = defineEmits<{
  "update:modelValue": [value: PlannedRoute | null];
}>();

const mapEl = ref<HTMLDivElement | null>(null);
const card = ref<{ expand: () => void } | null>(null);
const route = ref<PlannedRoute>(
  props.modelValue ? clonePlannedRoute(props.modelValue) : emptyPlannedRoute()
);
const editing = ref(props.editable && props.initiallyEditable);
const source = ref<"manual" | "library">("manual");
const libraryRoutes = ref<SavedRouteSummary[]>([]);
const listedViewport = ref<LatLngBoundsBox | null>(null);
const libraryVisible = ref<SavedRouteSummary[]>([]);
const libraryLoading = ref(false);
const libraryError = ref<string | null>(null);
const libraryHovered = ref<number | null>(null);
const applyingLibrary = ref(false);
const loading = ref(false);
const routingError = ref<string | null>(null);
const elevationError = ref<string | null>(null);
const history = ref<PlannedRoute[]>([clonePlannedRoute(route.value)]);
const historyIndex = ref(0);
let map: L.Map | null = null;
let line: L.Polyline | null = null;
let markers: L.Marker[] = [];
let tempMarker: L.Marker | null = null;
let chartCursorMarker: L.CircleMarker | null = null;
let request: AbortController | null = null;
let sizeObserver: ResizeObserver | null = null;
const libraryLines = new Map<number, L.Polyline>();
const libraryBadges = new Map<number, L.Marker>();
let fitted = false;
let suppressNextClick = false;
let panning = false;
let draggingRoute = false;

const hasLibrary = computed(() => props.loadSavedRoutes != null && props.loadSavedRoute != null);
const drawing = computed(() => editing.value && source.value === "manual");
const browsingLibrary = computed(() => editing.value && source.value === "library");
const listedLibraryRoutes = computed(() =>
  routesInViewport(libraryRoutes.value, listedViewport.value)
);
const canUndo = computed(() => drawing.value && historyIndex.value > 0 && !loading.value);
const canRedo = computed(
  () => drawing.value && historyIndex.value < history.value.length - 1 && !loading.value
);
const canExport = computed(() => route.value.points.length >= 2 && !loading.value);
const elevations = computed(() =>
  route.value.points.filter(
    (point): point is typeof point & { elevation_m: number } => point.elevation_m != null
  )
);
const showElevation = computed(() => elevations.value.length >= 2 || elevationError.value != null);
const contextMenu = ref({ visible: false, x: 0, y: 0, waypointIndex: -1 });

function sameRoute(left: PlannedRoute, right: PlannedRoute): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function publish(next: PlannedRoute, record = true) {
  route.value = clonePlannedRoute(next);
  if (record) {
    const states = history.value.slice(0, historyIndex.value + 1);
    states.push(clonePlannedRoute(next));
    history.value = states.slice(-51);
    historyIndex.value = history.value.length - 1;
  }
  emit("update:modelValue", next.waypoints.length >= 2 ? clonePlannedRoute(next) : null);
  renderRoute();
}

async function rebuild(waypoints: PlannedRouteWaypoint[], record = true) {
  request?.abort();
  const active = new AbortController();
  request = active;
  loading.value = true;
  routingError.value = null;
  elevationError.value = null;
  try {
    let coordinates: PlannedRouteWaypoint[] = [];
    if (waypoints.length < 2) {
      coordinates = [...waypoints];
    } else {
      for (let index = 1; index < waypoints.length; index += 1) {
        const leg = await props.routeLeg(waypoints[index - 1], waypoints[index], active.signal);
        coordinates.push(...(index === 1 ? leg : leg.slice(1)));
      }
    }
    coordinates = limitRouteCoordinates(coordinates);
    if (active.signal.aborted) return;
    let pointData = routePoints(coordinates);
    if (coordinates.length >= 2) {
      try {
        const heights = await props.routeElevation(coordinates, active.signal);
        if (active.signal.aborted) return;
        pointData = routePoints(coordinates, heights);
      } catch (error) {
        if ((error as Error).name === "AbortError") return;
        elevationError.value = (error as Error).message;
      }
    }
    publish({ version: 1, waypoints: [...waypoints], ...pointData }, record);
  } catch (error) {
    if ((error as Error).name !== "AbortError") routingError.value = (error as Error).message;
  } finally {
    if (request === active) {
      request = null;
      loading.value = false;
    }
  }
}

function undo() {
  if (!drawing.value || !canUndo.value) return;
  historyIndex.value -= 1;
  publish(history.value[historyIndex.value], false);
}

function redo() {
  if (!drawing.value || !canRedo.value) return;
  historyIndex.value += 1;
  publish(history.value[historyIndex.value], false);
}

function clear() {
  if (!drawing.value || route.value.waypoints.length === 0) return;
  request?.abort();
  publish(emptyPlannedRoute());
}

function removeWaypoint(index: number) {
  if (!drawing.value) return;
  hideContextMenu();
  const waypoints = route.value.waypoints.filter((_, current) => current !== index);
  void rebuild(waypoints);
}

function addWaypoint(waypoint: PlannedRouteWaypoint) {
  if (!drawing.value) return;
  void rebuild([...route.value.waypoints, waypoint]);
}

function insertWaypoint(index: number, waypoint: PlannedRouteWaypoint) {
  if (!drawing.value) return;
  const waypoints = [...route.value.waypoints];
  waypoints.splice(index, 0, waypoint);
  void rebuild(waypoints);
}

function waypointBoundaryIndexes(): number[] {
  return route.value.waypoints.map((waypoint) => {
    let closest = 0;
    let distance = Number.POSITIVE_INFINITY;
    route.value.points.forEach((point, index) => {
      const candidate = (point.lat - waypoint.lat) ** 2 + (point.lng - waypoint.lng) ** 2;
      if (candidate < distance) {
        closest = index;
        distance = candidate;
      }
    });
    return closest;
  });
}

function projectedInsertion(
  point: L.Point
): { waypoint: PlannedRouteWaypoint; index: number } | null {
  if (!map || route.value.points.length < 2) return null;
  let closest: L.Point | null = null;
  let closestSegment = 0;
  let closestDistance = Number.POSITIVE_INFINITY;
  for (let index = 1; index < route.value.points.length; index += 1) {
    const start = map.latLngToLayerPoint(route.value.points[index - 1]);
    const end = map.latLngToLayerPoint(route.value.points[index]);
    const candidate = L.LineUtil.closestPointOnSegment(point, start, end);
    const distance = candidate.distanceTo(point);
    if (distance < closestDistance) {
      closest = candidate;
      closestDistance = distance;
      closestSegment = index;
    }
  }
  if (!closest) return null;
  const boundaries = waypointBoundaryIndexes();
  const nextBoundary = boundaries.findIndex(
    (boundary, waypointIndex) => waypointIndex > 0 && boundary >= closestSegment
  );
  const latLng = map.layerPointToLatLng(closest);
  return {
    waypoint: { lat: latLng.lat, lng: latLng.lng },
    index: nextBoundary < 1 ? route.value.waypoints.length - 1 : nextBoundary,
  };
}

function markerSize(): { size: number; fontSize: number } {
  const zoom = map?.getZoom() ?? 6;
  const size = Math.round(Math.max(20, Math.min(44, 8 + (zoom - 6) * 2.5)));
  return { size, fontSize: Math.round(size * 0.45) };
}

function markerIcon(index: number, temporary = false): L.DivIcon {
  const { size, fontSize } = markerSize();
  const box = size + HIT_PADDING * 2;
  const position =
    index === 0
      ? "start"
      : index === route.value.waypoints.length - 1 && index > 0
        ? "end"
        : "intermediate";
  return L.divIcon({
    className: "planned-route-marker",
    html: `<div class="planned-route-waypoint waypoint-${temporary ? "dragging" : position}" style="width:${size}px;height:${size}px;margin:${HIT_PADDING}px;font-size:${fontSize}px">${index + 1}</div>`,
    iconSize: [box, box],
    iconAnchor: [box / 2, box / 2],
  });
}

function hideContextMenu() {
  contextMenu.value.visible = false;
  contextMenu.value.waypointIndex = -1;
}

function showContextMenu(index: number, event: L.LeafletMouseEvent) {
  const mouse = event.originalEvent as MouseEvent;
  mouse.preventDefault();
  mouse.stopPropagation();
  contextMenu.value = {
    visible: true,
    x: mouse.clientX,
    y: mouse.clientY,
    waypointIndex: index,
  };
}

function updateMapCursor() {
  if (!map) return;
  map.getContainer().style.cursor =
    draggingRoute || panning ? "grabbing" : drawing.value ? "crosshair" : "";
}

function removeTempMarker() {
  tempMarker?.remove();
  tempMarker = null;
}

function showTempMarker(insertion: { waypoint: PlannedRouteWaypoint; index: number }) {
  if (!map) return;
  if (!tempMarker) {
    tempMarker = L.marker(insertion.waypoint, {
      interactive: false,
      zIndexOffset: 1000,
      icon: markerIcon(insertion.index, true),
    }).addTo(map);
  } else {
    tempMarker.setLatLng(insertion.waypoint);
    tempMarker.setIcon(markerIcon(insertion.index, true));
  }
}

function bindRouteDrag(polyline: L.Polyline) {
  polyline.on("mouseover", () => {
    if (drawing.value && !draggingRoute && map) map.getContainer().style.cursor = "grab";
  });
  polyline.on("mouseout", updateMapCursor);
  polyline.on("mousedown", (event: L.LeafletMouseEvent) => {
    if (!map || !drawing.value || loading.value) return;
    event.originalEvent.preventDefault();
    L.DomEvent.stopPropagation(event.originalEvent);
    // The grabbed spot decides where the waypoint lands in the list; from then on the
    // marker follows the cursor freely so the reroute can leave the current line.
    const insertion = projectedInsertion(map.latLngToLayerPoint(event.latlng));
    if (!insertion) return;
    const index = insertion.index;
    const start = map.latLngToContainerPoint(event.latlng);
    let latest = event.latlng;
    draggingRoute = true;
    map.dragging.disable();
    updateMapCursor();
    showTempMarker({ waypoint: { lat: latest.lat, lng: latest.lng }, index });
    const move = (next: L.LeafletMouseEvent) => {
      latest = next.latlng;
      showTempMarker({ waypoint: { lat: latest.lat, lng: latest.lng }, index });
    };
    const up = () => {
      map?.off("mousemove", move);
      map?.off("mouseup", up);
      document.removeEventListener("mouseup", up);
      map?.dragging.enable();
      draggingRoute = false;
      removeTempMarker();
      updateMapCursor();
      suppressNextClick = true;
      window.setTimeout(() => {
        suppressNextClick = false;
      }, 100);
      if (!map || map.latLngToContainerPoint(latest).distanceTo(start) < DRAG_THRESHOLD) return;
      insertWaypoint(index, { lat: latest.lat, lng: latest.lng });
    };
    map.on("mousemove", move);
    map.on("mouseup", up);
    // Releasing outside the map never reaches Leaflet, and would otherwise leave
    // panning disabled.
    document.addEventListener("mouseup", up);
  });
}

function renderRoute() {
  if (!map) return;
  line?.remove();
  markers.forEach((marker) => marker.remove());
  markers = [];
  line = null;
  const coordinates = route.value.points.map((point): L.LatLngTuple => [point.lat, point.lng]);
  if (coordinates.length >= 2) {
    line = L.polyline(coordinates, {
      color: readThemeToken("--map-route"),
      weight: 5,
      opacity: browsingLibrary.value ? 0.25 : 0.95,
    }).addTo(map);
    if (drawing.value) bindRouteDrag(line);
  }
  route.value.waypoints.forEach((waypoint, index) => {
    const marker = L.marker([waypoint.lat, waypoint.lng], {
      draggable: drawing.value && !loading.value,
      icon: markerIcon(index),
    }).addTo(map!);
    if (drawing.value) {
      marker.on("dragstart", () => {
        hideContextMenu();
        if (map) map.getContainer().style.cursor = "grabbing";
      });
      marker.on("dragend", () => {
        updateMapCursor();
        const next = [...route.value.waypoints];
        const position = marker.getLatLng();
        next[index] = { lat: position.lat, lng: position.lng };
        void rebuild(next);
      });
      marker.on("contextmenu", (event) => showContextMenu(index, event));
    }
    markers.push(marker);
  });
  if (!fitted && line) {
    map.fitBounds(line.getBounds(), { padding: [24, 24] });
    fitted = true;
  }
  updateMapCursor();
}

function clearLibraryPreviews() {
  libraryLines.forEach((preview) => preview.remove());
  libraryLines.clear();
  libraryBadges.forEach((badge) => badge.remove());
  libraryBadges.clear();
}

function styleLibraryPreviews() {
  const dim = libraryHovered.value != null;
  libraryLines.forEach((preview, id) => {
    const hovered = libraryHovered.value === id;
    preview.setStyle({
      color: readThemeToken(hovered ? "--map-route-selected" : "--map-route"),
      weight: hovered ? 5 : 3,
      opacity: dim && !hovered ? 0.3 : 0.85,
    });
    if (hovered) preview.bringToFront();
  });
  libraryBadges.forEach((badge, id) => {
    badge.getElement()?.classList.toggle("hovered", libraryHovered.value === id);
  });
}

function mapViewport(): LatLngBoundsBox | null {
  if (!map) return null;
  const bounds = map.getBounds();
  return {
    south: bounds.getSouth(),
    west: bounds.getWest(),
    north: bounds.getNorth(),
    east: bounds.getEast(),
  };
}

function captureLibraryListing() {
  listedViewport.value = mapViewport();
}

function badgeIcon(position: number): L.DivIcon {
  return L.divIcon({
    className: "planned-route-marker",
    html: `<div class="library-route-badge">${position}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

function renderLibraryPreviews() {
  clearLibraryPreviews();
  if (!map || !browsingLibrary.value) return;
  libraryVisible.value.forEach((summary, index) => {
    const coordinates = summary.preview_points.map((point): L.LatLngTuple => [
      point.lat,
      point.lng,
    ]);
    if (coordinates.length < 2) return;
    const hover = () => (libraryHovered.value = summary.id);
    const unhover = () => {
      if (libraryHovered.value === summary.id) libraryHovered.value = null;
    };
    const select = (event: L.LeafletMouseEvent) => {
      L.DomEvent.stopPropagation(event);
      void applyLibraryRoute(summary);
    };
    const preview = L.polyline(coordinates, { interactive: true }).addTo(map!);
    preview.on("mouseover", hover).on("mouseout", unhover).on("click", select);
    libraryLines.set(summary.id, preview);
    const badge = L.marker(coordinates[Math.floor(coordinates.length / 2)], {
      icon: badgeIcon(index + 1),
      keyboard: false,
    }).addTo(map!);
    badge.on("mouseover", hover).on("mouseout", unhover).on("click", select);
    libraryBadges.set(summary.id, badge);
  });
  styleLibraryPreviews();
}

function onElevationHover(point: PlannedRoutePoint | null) {
  if (!map || !point) {
    chartCursorMarker?.remove();
    chartCursorMarker = null;
    return;
  }
  if (!chartCursorMarker) {
    chartCursorMarker = L.circleMarker([point.lat, point.lng], {
      radius: 7,
      color: readThemeToken("--map-marker-border"),
      fillColor: readThemeToken("--map-cursor"),
      fillOpacity: 1,
      weight: 3,
      pane: "markerPane",
    }).addTo(map);
  } else {
    chartCursorMarker.setLatLng([point.lat, point.lng]);
  }
}

function setEditing(value: boolean) {
  if (!props.editable || editing.value === value) return;
  editing.value = value;
  if (!value) {
    source.value = "manual";
    libraryHovered.value = null;
    listedViewport.value = null;
    clearLibraryPreviews();
  }
  hideContextMenu();
  removeTempMarker();
  renderRoute();
}

async function loadLibrary() {
  if (!props.loadSavedRoutes) return;
  libraryLoading.value = true;
  libraryError.value = null;
  try {
    libraryRoutes.value = await props.loadSavedRoutes();
    captureLibraryListing();
  } catch (e) {
    libraryError.value = (e as Error).message;
  } finally {
    libraryLoading.value = false;
  }
}

async function setSource(next: "manual" | "library") {
  if (!editing.value || source.value === next) return;
  source.value = next;
  libraryHovered.value = null;
  if (next === "library") await loadLibrary();
  else listedViewport.value = null;
  renderRoute();
  renderLibraryPreviews();
}

async function applyLibraryRoute(summary: SavedRouteSummary) {
  if (!props.loadSavedRoute || applyingLibrary.value) return;
  applyingLibrary.value = true;
  libraryError.value = null;
  try {
    const detail = await props.loadSavedRoute(summary.id);
    source.value = "manual";
    libraryHovered.value = null;
    clearLibraryPreviews();
    // The applied route may sit anywhere, so let the map frame it again.
    fitted = false;
    publish(detail.geometry);
  } catch (e) {
    libraryError.value = (e as Error).message;
  } finally {
    applyingLibrary.value = false;
  }
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!(event.target as Element | null)?.closest(".waypoint-context-menu")) hideContextMenu();
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key === "Escape") hideContextMenu();
}

function initializeMap() {
  if (!mapEl.value) return;
  map = L.map(mapEl.value).setView([46.8, 8.2], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap",
    maxZoom: 19,
  }).addTo(map);
  map.on("mousedown", () => {
    hideContextMenu();
    panning = true;
    updateMapCursor();
  });
  map.on("mouseup", () => {
    panning = false;
    updateMapCursor();
  });
  map.on("mouseout", () => {
    if (!draggingRoute) panning = false;
    updateMapCursor();
  });
  map.on("zoomend", renderRoute);
  map.on("zoomend moveend", () => {
    if (!browsingLibrary.value) return;
    captureLibraryListing();
    renderLibraryPreviews();
  });
  map.on("click", (event: L.LeafletMouseEvent) => {
    hideContextMenu();
    if (!drawing.value || loading.value || suppressNextClick) return;
    void rebuild([...route.value.waypoints, { lat: event.latlng.lat, lng: event.latlng.lng }]);
  });
  renderRoute();
  window.setTimeout(() => map?.invalidateSize(), 0);
  if (typeof ResizeObserver === "undefined") return;
  sizeObserver = new ResizeObserver(() => map?.invalidateSize());
  sizeObserver.observe(mapEl.value);
}

watch(
  () => props.modelValue,
  (value) => {
    const next = value ? clonePlannedRoute(value) : emptyPlannedRoute();
    if (sameRoute(next, route.value)) return;
    // Incomplete drafts emit null so they are not persisted; keep the first
    // waypoint on the map instead of treating that as "clear the route".
    if (!value && route.value.waypoints.length === 1) return;
    route.value = next;
    history.value = [clonePlannedRoute(next)];
    historyIndex.value = 0;
    fitted = false;
    renderRoute();
  }
);
watch(
  () => props.editable,
  (value) => {
    if (!value) {
      editing.value = false;
      source.value = "manual";
      libraryHovered.value = null;
      clearLibraryPreviews();
    }
    renderRoute();
  }
);
watch(libraryHovered, styleLibraryPreviews);
watch(libraryVisible, renderLibraryPreviews);
// Markers render while a rebuild is still in flight, so they need one more pass to
// become draggable again once routing settles.
watch(drawing, () => {
  renderRoute();
});
watch(loading, (busy) => {
  if (!busy) renderRoute();
});
onMounted(() => {
  initializeMap();
  document.addEventListener("pointerdown", onDocumentPointerDown);
  document.addEventListener("keydown", onDocumentKeydown);
});
onBeforeUnmount(() => {
  request?.abort();
  document.removeEventListener("pointerdown", onDocumentPointerDown);
  document.removeEventListener("keydown", onDocumentKeydown);
  removeTempMarker();
  clearLibraryPreviews();
  chartCursorMarker?.remove();
  sizeObserver?.disconnect();
  sizeObserver = null;
  map?.remove();
  map = null;
});
defineExpose({
  expand: () => card.value?.expand(),
  addWaypoint,
  insertWaypoint,
  removeWaypoint,
  undo,
  redo,
  setEditing,
});
</script>

<template>
  <ExpandableCard ref="card" title="Route" icon="fa-solid fa-route" aria-label="Planned route">
    <template #actions>
      <div
        v-if="editing && hasLibrary"
        class="segmented"
        role="tablist"
        aria-label="Route editor source"
      >
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: source === 'manual' }"
          @click="setSource('manual')"
        >
          Manual
        </button>
        <button
          type="button"
          class="segmented-btn"
          :class="{ active: source === 'library' }"
          @click="setSource('library')"
        >
          From records
        </button>
      </div>
      <button
        v-if="drawing"
        type="button"
        :disabled="!canUndo"
        aria-label="Undo route change"
        @click="undo"
      >
        <i class="fa-solid fa-rotate-left" aria-hidden="true" />
      </button>
      <button
        v-if="drawing"
        type="button"
        :disabled="!canRedo"
        aria-label="Redo route change"
        @click="redo"
      >
        <i class="fa-solid fa-rotate-right" aria-hidden="true" />
      </button>
      <button
        type="button"
        :disabled="!canExport"
        aria-label="Export planned route as GPX"
        @click="downloadPlannedRouteGpx(route, name)"
      >
        <i class="fa-solid fa-download" aria-hidden="true" />
      </button>
      <button
        v-if="drawing"
        type="button"
        :disabled="route.waypoints.length === 0 || loading"
        aria-label="Clear planned route"
        @click="clear"
      >
        <i class="fa-solid fa-trash" aria-hidden="true" />
      </button>
      <button
        v-if="editable"
        type="button"
        :aria-label="editing ? 'Done editing route' : 'Edit route'"
        :title="editing ? 'Done' : 'Edit'"
        @click="setEditing(!editing)"
      >
        <i :class="editing ? 'fa-solid fa-floppy-disk' : 'fa-solid fa-pen'" aria-hidden="true" />
      </button>
    </template>

    <div class="planned-route-card">
      <p v-if="loading" class="status"><i class="fa-solid fa-spinner fa-spin" /> Building route…</p>
      <p v-if="routingError" class="error" role="alert">{{ routingError }}</p>
      <ResizablePlot storage-key="planned-route-map" label="Resize map height">
        <div ref="mapEl" class="map" />
      </ResizablePlot>
      <div
        v-if="contextMenu.visible"
        class="waypoint-context-menu"
        :style="{ left: `${contextMenu.x}px`, top: `${contextMenu.y}px` }"
        @click.stop
      >
        <button
          type="button"
          class="context-menu-item"
          @click="removeWaypoint(contextMenu.waypointIndex)"
        >
          <i class="fa-solid fa-trash" aria-hidden="true" />
          Delete waypoint
        </button>
      </div>
      <template v-if="editing && source === 'library'">
        <p v-if="libraryLoading" class="status">Loading saved routes…</p>
        <p v-else-if="libraryError" class="error" role="alert">{{ libraryError }}</p>
        <p v-else class="status">Routes in this map view</p>
        <SavedRoutesTable
          :routes="listedLibraryRoutes"
          :hovered-id="libraryHovered"
          selectable
          numbered
          empty-label="No saved routes in this map view."
          @hover="libraryHovered = $event"
          @select="applyLibraryRoute"
          @visible="libraryVisible = $event"
        />
      </template>
    </div>

    <template v-if="showElevation" #expandableContent>
      <section class="elevation">
        <header>
          <h3>Elevation profile</h3>
          <span v-if="route.ascent_m">+{{ Math.round(route.ascent_m) }} m</span>
          <span v-if="route.descent_m">−{{ Math.round(route.descent_m) }} m</span>
        </header>
        <p v-if="elevationError" class="error">{{ elevationError }}</p>
        <ResizablePlot
          v-else
          storage-key="planned-route-elevation"
          label="Resize elevation profile height"
        >
          <PlannedRouteElevationChart :points="route.points" @hover="onElevationHover" />
        </ResizablePlot>
      </section>
    </template>
  </ExpandableCard>
</template>

<style scoped>
.planned-route-card {
  display: grid;
  gap: var(--numbers-12);
}

.segmented {
  display: inline-flex;
  overflow: hidden;
  width: fit-content;
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-md);
  background: var(--background-tertiary);
}

.segmented-btn {
  width: auto;
  height: auto;
  padding: var(--numbers-6) var(--numbers-10);
  border: none;
  margin: 0;
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-medium);
}

.segmented-btn:hover:not(:disabled) {
  background: var(--background-hover);
  color: var(--content-primary);
}

.segmented-btn.active {
  background: var(--color-brand);
  color: var(--content-inverse);
}

.segmented-btn.active:hover:not(:disabled) {
  background: var(--color-brand);
  color: var(--content-inverse);
  filter: brightness(1.05);
}

.status,
.elevation header {
  display: flex;
  align-items: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
  gap: var(--numbers-12);
}

.status {
  margin: 0;
}

button {
  display: inline-flex;
  width: var(--numbers-32);
  height: var(--numbers-32);
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--content-tertiary);
  cursor: pointer;
}

button:disabled {
  color: var(--content-muted);
  cursor: not-allowed;
}

button:hover:not(:disabled) {
  color: var(--color-brand);
}

.map {
  height: var(--chart-height, clamp(400px, 68vh, 820px));
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-md);
}

.error {
  margin: 0;
  color: var(--content-negative);
  font-size: var(--text-size-caption);
}

.elevation {
  display: grid;
  gap: var(--numbers-8);
}

.elevation header {
  justify-content: flex-start;
}

.elevation h3 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
}

.waypoint-context-menu {
  position: fixed;
  z-index: 9000;
  overflow: hidden;
  min-width: 160px;
  padding: var(--numbers-4);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
  box-shadow: var(--shadow-popover);
}

.waypoint-context-menu .context-menu-item {
  width: 100%;
  height: auto;
  justify-content: flex-start;
  padding: var(--numbers-8) var(--numbers-10);
  border-radius: var(--radius-sm);
  color: var(--content-negative);
  gap: var(--numbers-8);
}

.waypoint-context-menu .context-menu-item:hover {
  background: var(--background-hover);
}

/* Leaflet drives the icon root with an inline transform, so the circle lives on an
   inner element: styling the root would fight both that transform and Leaflet's
   own `display: block`. */
:global(.planned-route-marker) {
  border: 0;
  border-radius: 50%;
  background: transparent;
}

:global(.planned-route-waypoint) {
  display: flex;
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-lg) solid var(--map-marker-border);
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-inverse);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-none);
  transition: transform 0.15s ease;
}

:global(.planned-route-waypoint:hover) {
  transform: scale(1.1);
}

:global(.planned-route-waypoint.waypoint-start) {
  background: var(--map-start);
}

:global(.planned-route-waypoint.waypoint-end) {
  background: var(--map-end);
}

:global(.planned-route-waypoint.waypoint-intermediate) {
  background: var(--content-tertiary);
}

:global(.planned-route-waypoint.waypoint-dragging) {
  background: var(--color-brand);
  transform: scale(1.1);
}

:global(.library-route-badge) {
  display: flex;
  width: var(--numbers-24);
  height: var(--numbers-24);
  align-items: center;
  justify-content: center;
  border: var(--stroke-width-md) solid var(--map-marker-border);
  border-radius: 50%;
  background: var(--color-brand);
  color: var(--content-inverse);
  cursor: pointer;
  font-size: var(--text-size-caption);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-none);
}

:global(.planned-route-marker.hovered .library-route-badge) {
  background: var(--map-route-selected);
  transform: scale(1.15);
}
</style>
