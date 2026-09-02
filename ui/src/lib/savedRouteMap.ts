export const POLYLINE_MIN_ZOOM = 11;
export const MAX_VISIBLE_POLYLINES = 40;
export const CLUSTER_CELL_PX = 60;

export interface LatLngBoundsBox {
  south: number;
  west: number;
  north: number;
  east: number;
}

export interface GridItem {
  id: number;
  x: number;
  y: number;
}

export interface ClusteredIds {
  ids: number[];
  x: number;
  y: number;
}

export function boundsIntersect(a: LatLngBoundsBox, b: LatLngBoundsBox): boolean {
  return a.south <= b.north && a.north >= b.south && a.west <= b.east && a.east >= b.west;
}

export function routesInViewport<T extends LatLngBoundsBox>(
  routes: T[],
  box: LatLngBoundsBox | null
): T[] {
  if (!box) return [];
  return routes.filter((route) => boundsIntersect(route, box));
}

export function clusterByGrid(items: GridItem[], cellSize: number): ClusteredIds[] {
  const buckets = new Map<string, { ids: number[]; x: number; y: number }>();
  for (const item of items) {
    const key = `${Math.floor(item.x / cellSize)}:${Math.floor(item.y / cellSize)}`;
    const bucket = buckets.get(key);
    if (bucket) {
      bucket.ids.push(item.id);
      bucket.x += item.x;
      bucket.y += item.y;
    } else {
      buckets.set(key, { ids: [item.id], x: item.x, y: item.y });
    }
  }
  return [...buckets.values()].map((bucket) => ({
    ids: bucket.ids,
    x: bucket.x / bucket.ids.length,
    y: bucket.y / bucket.ids.length,
  }));
}

export function shouldDrawPolylines(zoom: number, visibleCount: number): boolean {
  return zoom >= POLYLINE_MIN_ZOOM && visibleCount > 0 && visibleCount <= MAX_VISIBLE_POLYLINES;
}
