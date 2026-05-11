<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import L from 'leaflet'
import type { TrackBounds, TrackPoint } from '../lib/api'

const props = defineProps<{
  points: TrackPoint[]
  bounds: TrackBounds | null
  cursorPoint?: TrackPoint | null
}>()

const mapEl = ref<HTMLDivElement | null>(null)
let map: L.Map | null = null
let polyline: L.Polyline | null = null
let startMarker: L.CircleMarker | null = null
let endMarker: L.CircleMarker | null = null
let cursorMarker: L.CircleMarker | null = null

function gpsCoords(): [number, number][] {
  return props.points
    .filter((p) => p.lat != null && p.lng != null)
    .map((p) => [p.lat as number, p.lng as number])
}

function render() {
  if (!mapEl.value) return
  if (!map) {
    map = L.map(mapEl.value, { zoomControl: true, attributionControl: true })
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap',
      maxZoom: 19,
    }).addTo(map)
  }
  polyline?.remove()
  startMarker?.remove()
  endMarker?.remove()
  cursorMarker?.remove()
  polyline = null
  startMarker = null
  endMarker = null
  cursorMarker = null

  const coords = gpsCoords()
  if (coords.length === 0) return

  polyline = L.polyline(coords, {
    color: '#ff6600',
    weight: 4,
    opacity: 0.95,
  }).addTo(map)

  startMarker = L.circleMarker(coords[0], {
    color: '#fff',
    fillColor: '#10b981',
    fillOpacity: 1,
    weight: 2,
    radius: 6,
  }).addTo(map)
  endMarker = L.circleMarker(coords[coords.length - 1], {
    color: '#fff',
    fillColor: '#ef4444',
    fillOpacity: 1,
    weight: 2,
    radius: 6,
  }).addTo(map)

  if (props.bounds) {
    map.fitBounds(
      [
        [props.bounds.min_lat, props.bounds.min_lng],
        [props.bounds.max_lat, props.bounds.max_lng],
      ],
      { padding: [20, 20] },
    )
  } else {
    map.fitBounds(polyline.getBounds(), { padding: [20, 20] })
  }
  setTimeout(() => map?.invalidateSize(), 0)

  applyCursor(props.cursorPoint ?? null)
}

function applyCursor(p: TrackPoint | null) {
  if (!map) return
  if (!p || p.lat == null || p.lng == null) {
    if (cursorMarker) {
      cursorMarker.remove()
      cursorMarker = null
    }
    return
  }
  const latlng: L.LatLngExpression = [p.lat, p.lng]
  if (!cursorMarker) {
    cursorMarker = L.circleMarker(latlng, {
      radius: 7,
      color: '#fff',
      fillColor: '#1e293b',
      fillOpacity: 1,
      weight: 2,
      pane: 'markerPane',
    }).addTo(map)
  } else {
    cursorMarker.setLatLng(latlng)
  }
}

onMounted(render)
watch(() => props.points, render, { deep: false })
watch(
  () => props.cursorPoint,
  (p) => applyCursor(p ?? null),
)
onBeforeUnmount(() => {
  map?.remove()
  map = null
})
</script>

<template>
  <div ref="mapEl" class="route-map" />
</template>

<style scoped>
.route-map {
  height: clamp(240px, 50vh, 380px);
  border-radius: var(--radius-md);
  overflow: hidden;
  border: 1px solid var(--border-primary);
}
</style>
