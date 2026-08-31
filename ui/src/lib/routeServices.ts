import type { PlannedRouteWaypoint, RouteElevation, RouteLeg } from "./plannedRoute";

const DEFAULT_OSRM_URL = "https://routing.openstreetmap.de/routed-bike";
const DEFAULT_ELEVATION_URL = "https://api.open-elevation.com/api/v1/lookup";
const ELEVATION_CHUNK_SIZE = 2_000;

function serviceUrl(name: "VITE_OSRM_URL" | "VITE_ELEVATION_URL", fallback: string): string {
  const configured = import.meta.env[name]?.trim();
  return (configured || fallback).replace(/\/$/, "");
}

export const fetchRouteLeg: RouteLeg = async (start, end, signal) => {
  const coordinates = `${start.lng},${start.lat};${end.lng},${end.lat}`;
  const url = `${serviceUrl("VITE_OSRM_URL", DEFAULT_OSRM_URL)}/route/v1/cycling/${coordinates}?overview=full&geometries=geojson`;
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error(`Routing service returned ${response.status}.`);
  const payload = (await response.json()) as {
    code?: string;
    routes?: { geometry?: { coordinates?: [number, number][] } }[];
  };
  const points = payload.routes?.[0]?.geometry?.coordinates;
  if (payload.code !== "Ok" || !points?.length) {
    throw new Error("No cycling route was found between these points.");
  }
  return points.map(([lng, lat]) => ({ lat, lng }));
};

function wait(delay: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(resolve, delay);
    signal?.addEventListener(
      "abort",
      () => {
        window.clearTimeout(timer);
        reject(new DOMException("Aborted", "AbortError"));
      },
      { once: true }
    );
  });
}

async function fetchElevationChunk(
  points: PlannedRouteWaypoint[],
  signal?: AbortSignal
): Promise<(number | null)[]> {
  let lastError: Error | null = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await fetch(serviceUrl("VITE_ELEVATION_URL", DEFAULT_ELEVATION_URL), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          locations: points.map(({ lat, lng }) => ({ latitude: lat, longitude: lng })),
        }),
        signal,
      });
      if (!response.ok) throw new Error(`Elevation service returned ${response.status}.`);
      const payload = (await response.json()) as {
        results?: { elevation?: number | null }[];
      };
      if (payload.results?.length !== points.length) {
        throw new Error("Elevation service returned an incomplete route.");
      }
      return payload.results.map(({ elevation }) =>
        elevation == null || !Number.isFinite(elevation) ? null : elevation
      );
    } catch (error) {
      if ((error as Error).name === "AbortError") throw error;
      lastError = error as Error;
      if (attempt < 2) await wait(1_000 * 2 ** attempt, signal);
    }
  }
  throw lastError ?? new Error("Elevation lookup failed.");
}

export const fetchRouteElevations: RouteElevation = async (points, signal) => {
  const elevations: (number | null)[] = [];
  for (let index = 0; index < points.length; index += ELEVATION_CHUNK_SIZE) {
    elevations.push(
      ...(await fetchElevationChunk(points.slice(index, index + ELEVATION_CHUNK_SIZE), signal))
    );
  }
  return elevations;
};
