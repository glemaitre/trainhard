import { describe, expect, it } from "vitest";
import {
  boundsIntersect,
  clusterByGrid,
  MAX_VISIBLE_POLYLINES,
  POLYLINE_MIN_ZOOM,
  routesInViewport,
  shouldDrawPolylines,
} from "./savedRouteMap";

describe("savedRouteMap", () => {
  it("detects overlapping bounds", () => {
    expect(
      boundsIntersect(
        { south: 45, west: 6, north: 46, east: 7 },
        { south: 45.5, west: 6.5, north: 47, east: 8 }
      )
    ).toBe(true);
    expect(
      boundsIntersect(
        { south: 45, west: 6, north: 46, east: 7 },
        { south: 47, west: 8, north: 48, east: 9 }
      )
    ).toBe(false);
  });

  it("clusters nearby points into one cell", () => {
    const clusters = clusterByGrid(
      [
        { id: 1, x: 10, y: 10 },
        { id: 2, x: 12, y: 11 },
        { id: 3, x: 200, y: 10 },
      ],
      60
    );
    expect(clusters).toHaveLength(2);
    const nearby = clusters.find((cluster) => cluster.ids.includes(1));
    expect(nearby?.ids).toEqual([1, 2]);
  });

  it("keeps only routes that intersect the viewport", () => {
    const inView = { south: 45, west: 6, north: 46, east: 7 };
    const outOfView = { south: 47, west: 8, north: 48, east: 9 };
    const viewport = { south: 45.2, west: 6.2, north: 45.8, east: 6.8 };
    expect(routesInViewport([inView, outOfView], viewport)).toEqual([inView]);
    expect(routesInViewport([inView], null)).toEqual([]);
  });

  it("draws polylines only when zoomed in with few routes", () => {
    expect(shouldDrawPolylines(POLYLINE_MIN_ZOOM - 1, 3)).toBe(false);
    expect(shouldDrawPolylines(POLYLINE_MIN_ZOOM, MAX_VISIBLE_POLYLINES + 1)).toBe(false);
    expect(shouldDrawPolylines(POLYLINE_MIN_ZOOM, 3)).toBe(true);
  });
});
