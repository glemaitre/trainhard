<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import type { TrackBounds, TrackPoint } from "../lib/api";
import { readThemeToken } from "../lib/theme";
import { useTheme } from "../composables/useTheme";

const props = defineProps<{
  points: TrackPoint[];
  bounds: TrackBounds | null;
  cursorPoint?: TrackPoint | null;
  selectedRange?: { start: number; end: number } | null;
}>();

const { resolved: resolvedTheme } = useTheme();

const mapEl = ref<HTMLDivElement | null>(null);
let map: L.Map | null = null;
let polyline: L.Polyline | null = null;
let selectedPolyline: L.Polyline | null = null;
let startMarker: L.CircleMarker | null = null;
let endMarker: L.CircleMarker | null = null;
let cursorMarker: L.CircleMarker | null = null;

function gpsCoords(): [number, number][] {
  return props.points
    .filter((p) => p.lat != null && p.lng != null)
    .map((p) => [p.lat as number, p.lng as number]);
}

function selectedGpsCoords(): [number, number][] {
  const range = props.selectedRange;
  if (!range) return [];
  const timed = props.points.filter(
    (p) => p.t != null && p.lat != null && p.lng != null
  ) as (TrackPoint & { t: number; lat: number; lng: number })[];
  if (timed.length === 0) return [];
  return [
    coordinateAt(timed, range.start),
    ...timed
      .filter((p) => p.t > range.start && p.t < range.end)
      .map((p): [number, number] => [p.lat, p.lng]),
    coordinateAt(timed, range.end),
  ];
}

function coordinateAt(
  points: (TrackPoint & { t: number; lat: number; lng: number })[],
  time: number
): [number, number] {
  if (time <= points[0].t) return [points[0].lat, points[0].lng];
  const last = points[points.length - 1];
  if (time >= last.t) return [last.lat, last.lng];
  const rightIndex = points.findIndex((point) => point.t >= time);
  const left = points[rightIndex - 1];
  const right = points[rightIndex];
  const ratio = (time - left.t) / (right.t - left.t || 1);
  return [left.lat + (right.lat - left.lat) * ratio, left.lng + (right.lng - left.lng) * ratio];
}

function render() {
  if (!mapEl.value) return;
  if (!map) {
    map = L.map(mapEl.value, { zoomControl: true, attributionControl: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap",
      maxZoom: 19,
    }).addTo(map);
  }
  polyline?.remove();
  selectedPolyline?.remove();
  startMarker?.remove();
  endMarker?.remove();
  cursorMarker?.remove();
  polyline = null;
  selectedPolyline = null;
  startMarker = null;
  endMarker = null;
  cursorMarker = null;

  const coords = gpsCoords();
  if (coords.length === 0) return;

  polyline = L.polyline(coords, {
    color: readThemeToken("--map-route"),
    weight: 4,
    opacity: props.selectedRange ? 0.35 : 0.95,
  }).addTo(map);

  const selectedCoords = selectedGpsCoords();
  if (selectedCoords.length >= 2) {
    selectedPolyline = L.polyline(selectedCoords, {
      color: readThemeToken("--map-route-selected"),
      weight: 6,
      opacity: 1,
    }).addTo(map);
  }

  const markerBorder = readThemeToken("--map-marker-border");
  startMarker = L.circleMarker(coords[0], {
    color: markerBorder,
    fillColor: readThemeToken("--map-start"),
    fillOpacity: 1,
    weight: 2,
    radius: 6,
  }).addTo(map);
  endMarker = L.circleMarker(coords[coords.length - 1], {
    color: markerBorder,
    fillColor: readThemeToken("--map-end"),
    fillOpacity: 1,
    weight: 2,
    radius: 6,
  }).addTo(map);

  if (selectedPolyline) {
    map.fitBounds(selectedPolyline.getBounds(), { padding: [28, 28] });
  } else if (props.bounds) {
    map.fitBounds(
      [
        [props.bounds.min_lat, props.bounds.min_lng],
        [props.bounds.max_lat, props.bounds.max_lng],
      ],
      { padding: [20, 20] }
    );
  } else {
    map.fitBounds(polyline.getBounds(), { padding: [20, 20] });
  }
  setTimeout(() => map?.invalidateSize(), 0);

  applyCursor(props.cursorPoint ?? null);
}

function applyCursor(p: TrackPoint | null) {
  if (!map) return;
  if (!p || p.lat == null || p.lng == null) {
    if (cursorMarker) {
      cursorMarker.remove();
      cursorMarker = null;
    }
    return;
  }
  const latlng: L.LatLngExpression = [p.lat, p.lng];
  if (!cursorMarker) {
    cursorMarker = L.circleMarker(latlng, {
      radius: 7,
      color: readThemeToken("--map-marker-border"),
      fillColor: readThemeToken("--map-cursor"),
      fillOpacity: 1,
      weight: 2,
      pane: "markerPane",
    }).addTo(map);
  } else {
    cursorMarker.setLatLng(latlng);
  }
}

onMounted(render);
watch(() => props.points, render, { deep: false });
watch(() => props.selectedRange, render, { deep: false });
watch(
  () => props.cursorPoint,
  (p) => applyCursor(p ?? null)
);
// Leaflet paints onto canvas/SVG, so token values must be re-read on a theme swap.
watch(resolvedTheme, render);
onBeforeUnmount(() => {
  map?.remove();
  map = null;
});
</script>

<template>
  <div ref="mapEl" class="route-map" />
</template>

<style scoped>
.route-map {
  overflow: hidden;
  height: clamp(240px, 50vh, 380px);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
}
</style>
