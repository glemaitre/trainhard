<script setup lang="ts">
import RouteRecordsCard from "../../components/RouteRecordsCard.vue";
import SavedRoutesTable from "../../components/SavedRoutesTable.vue";
import type { SavedRouteDetail, SavedRouteSummary } from "../../lib/api";
import type { PlannedRoute } from "../../lib/plannedRoute";

const routes: SavedRouteSummary[] = [
  {
    id: 1,
    athlete_id: "demo",
    name: "Col de la Forclaz",
    distance_m: 42000,
    ascent_m: 980,
    descent_m: 960,
    south: 45.8,
    west: 6.2,
    north: 46.1,
    east: 6.6,
    centroid_lat: 45.95,
    centroid_lng: 6.4,
    preview_points: [
      { lat: 45.8, lng: 6.2 },
      { lat: 45.95, lng: 6.4 },
      { lat: 46.1, lng: 6.6 },
    ],
    created_at: "2026-07-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
  },
  {
    id: 2,
    athlete_id: "demo",
    name: "Lakeside loop",
    distance_m: 18000,
    ascent_m: 120,
    descent_m: 120,
    south: 46.2,
    west: 6.1,
    north: 46.35,
    east: 6.3,
    centroid_lat: 46.27,
    centroid_lng: 6.2,
    preview_points: [
      { lat: 46.2, lng: 6.1 },
      { lat: 46.35, lng: 6.3 },
    ],
    created_at: "2026-07-15T00:00:00Z",
    updated_at: "2026-08-10T00:00:00Z",
  },
];

function loadSavedRoutes() {
  return Promise.resolve(routes);
}

function detail(route: SavedRouteSummary): SavedRouteDetail {
  return {
    ...route,
    geometry: {
      version: 1,
      waypoints: route.preview_points,
      points: route.preview_points.map((point, index) => ({
        ...point,
        distance_m: index * route.distance_m,
        elevation_m: null,
      })),
      distance_m: route.distance_m,
      ascent_m: route.ascent_m,
      descent_m: route.descent_m,
    },
  };
}

function loadSavedRoute(id: number) {
  return Promise.resolve(detail(routes.find((route) => route.id === id) ?? routes[0]));
}

function createSavedRoute(geometry: PlannedRoute) {
  return Promise.resolve({ ...detail(routes[0]), geometry });
}

function patchSavedRoute(id: number, geometry: PlannedRoute) {
  return Promise.resolve({
    ...detail(routes.find((route) => route.id === id) ?? routes[0]),
    geometry,
  });
}

function duplicateSavedRoute(id: number, geometry: PlannedRoute) {
  return patchSavedRoute(id, geometry);
}

function deleteSavedRoute() {
  return Promise.resolve();
}
</script>

<template>
  <section class="playground">
    <h2>Route records card</h2>
    <RouteRecordsCard
      :load-saved-routes="loadSavedRoutes"
      :load-saved-route="loadSavedRoute"
      :create-saved-route="createSavedRoute"
      :patch-saved-route="patchSavedRoute"
      :duplicate-saved-route="duplicateSavedRoute"
      :delete-saved-route="deleteSavedRoute"
    />

    <h2>Saved routes table</h2>
    <SavedRoutesTable :routes="routes" can-delete numbered />
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  gap: var(--numbers-24);
}

h2 {
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-section-title);
}
</style>
