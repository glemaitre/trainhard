export interface PlannedRouteWaypoint {
  lat: number;
  lng: number;
}

export interface PlannedRoutePoint {
  lat: number;
  lng: number;
  distance_m: number;
  elevation_m: number | null;
}

export interface PlannedRoute {
  version: 1;
  waypoints: PlannedRouteWaypoint[];
  points: PlannedRoutePoint[];
  distance_m: number;
  ascent_m: number;
  descent_m: number;
}

export type RouteLeg = (
  start: PlannedRouteWaypoint,
  end: PlannedRouteWaypoint,
  signal?: AbortSignal
) => Promise<PlannedRouteWaypoint[]>;

export type RouteElevation = (
  points: PlannedRouteWaypoint[],
  signal?: AbortSignal
) => Promise<(number | null)[]>;

const EARTH_RADIUS_M = 6_371_000;

export function distanceBetween(start: PlannedRouteWaypoint, end: PlannedRouteWaypoint): number {
  const toRadians = Math.PI / 180;
  const lat1 = start.lat * toRadians;
  const lat2 = end.lat * toRadians;
  const deltaLat = (end.lat - start.lat) * toRadians;
  const deltaLng = (end.lng - start.lng) * toRadians;
  const a =
    Math.sin(deltaLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(deltaLng / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function routePoints(
  coordinates: PlannedRouteWaypoint[],
  elevations: (number | null)[] = []
): Pick<PlannedRoute, "points" | "distance_m" | "ascent_m" | "descent_m"> {
  let distance_m = 0;
  let ascent_m = 0;
  let descent_m = 0;
  const points = coordinates.map((point, index): PlannedRoutePoint => {
    if (index > 0) distance_m += distanceBetween(coordinates[index - 1], point);
    const elevation_m = elevations[index] ?? null;
    const previousElevation = elevations[index - 1];
    if (
      index > 0 &&
      elevation_m != null &&
      previousElevation != null &&
      Number.isFinite(elevation_m) &&
      Number.isFinite(previousElevation)
    ) {
      const change = elevation_m - previousElevation;
      if (change >= 1) ascent_m += change;
      if (change <= -1) descent_m -= change;
    }
    return {
      lat: Number(point.lat.toFixed(6)),
      lng: Number(point.lng.toFixed(6)),
      distance_m: Number(distance_m.toFixed(1)),
      elevation_m: elevation_m == null ? null : Number(elevation_m.toFixed(1)),
    };
  });
  return {
    points,
    distance_m: Number(distance_m.toFixed(1)),
    ascent_m: Number(ascent_m.toFixed(1)),
    descent_m: Number(descent_m.toFixed(1)),
  };
}

export function limitRouteCoordinates(
  points: PlannedRouteWaypoint[],
  maximum = 10_000
): PlannedRouteWaypoint[] {
  if (points.length <= maximum) return points;
  return Array.from({ length: maximum }, (_, index) => {
    const sourceIndex = Math.round((index * (points.length - 1)) / (maximum - 1));
    return points[sourceIndex];
  });
}

export function emptyPlannedRoute(): PlannedRoute {
  return {
    version: 1,
    waypoints: [],
    points: [],
    distance_m: 0,
    ascent_m: 0,
    descent_m: 0,
  };
}

export function clonePlannedRoute(route: PlannedRoute): PlannedRoute {
  return JSON.parse(JSON.stringify(route)) as PlannedRoute;
}

export function plannedRouteToGpx(route: PlannedRoute, name: string): string {
  if (route.points.length < 2) throw new Error("A route needs at least two points to export.");
  const escapeXml = (value: string) =>
    value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const points = route.points
    .map((point) => {
      const elevation =
        point.elevation_m == null ? "" : `<ele>${point.elevation_m.toFixed(1)}</ele>`;
      return `<trkpt lat="${point.lat}" lon="${point.lng}">${elevation}</trkpt>`;
    })
    .join("");
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<gpx version="1.1" creator="TrainHard" xmlns="http://www.topografix.com/GPX/1/1">',
    `<trk><name>${escapeXml(name || "Planned route")}</name><trkseg>${points}</trkseg></trk>`,
    "</gpx>",
  ].join("");
}

export function downloadPlannedRouteGpx(route: PlannedRoute, name: string): void {
  const blob = new Blob([plannedRouteToGpx(route, name)], {
    type: "application/gpx+xml;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const filename =
    name
      .trim()
      .replace(/[^a-z0-9_-]+/gi, "-")
      .replace(/^-+|-+$/g, "") || "planned-route";
  link.href = url;
  link.download = `${filename}.gpx`;
  link.click();
  URL.revokeObjectURL(url);
}
