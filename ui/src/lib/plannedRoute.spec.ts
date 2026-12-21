import { describe, expect, it, vi } from "vitest";
import {
  distanceBetween,
  downloadPlannedRouteGpx,
  limitRouteCoordinates,
  plannedRouteToGpx,
  routePoints,
  type PlannedRoute,
} from "./plannedRoute";

const route: PlannedRoute = {
  version: 1,
  waypoints: [
    { lat: 46, lng: 7 },
    { lat: 46.01, lng: 7.01 },
  ],
  points: [
    { lat: 46, lng: 7, distance_m: 0, elevation_m: 500 },
    { lat: 46.01, lng: 7.01, distance_m: 1350, elevation_m: 525 },
  ],
  distance_m: 1350,
  ascent_m: 25,
  descent_m: 0,
};

describe("planned route helpers", () => {
  it("computes cumulative distance and significant climbing", () => {
    const result = routePoints(
      [
        { lat: 46, lng: 7 },
        { lat: 46.01, lng: 7.01 },
        { lat: 46.02, lng: 7.02 },
      ],
      [500, 500.5, 510]
    );

    expect(result.distance_m).toBeGreaterThan(2_000);
    expect(result.points[2].distance_m).toBe(result.distance_m);
    expect(result.ascent_m).toBe(9.5);
    expect(result.descent_m).toBe(0);
    expect(distanceBetween({ lat: 0, lng: 0 }, { lat: 0, lng: 1 })).toBeCloseTo(111_195, -1);
  });

  it("exports escaped, untimed GPX track points", () => {
    const gpx = plannedRouteToGpx(route, "A & B <ride>");

    expect(gpx).toContain("<name>A &amp; B &lt;ride&gt;</name>");
    expect(gpx.match(/<trkpt/g)).toHaveLength(2);
    expect(gpx).toContain("<ele>500.0</ele>");
    expect(gpx).not.toContain("<time>");
  });

  it("limits persisted geometry while preserving both ends", () => {
    const points = Array.from({ length: 101 }, (_, index) => ({ lat: index, lng: index }));
    const limited = limitRouteCoordinates(points, 10);

    expect(limited).toHaveLength(10);
    expect(limited[0]).toBe(points[0]);
    expect(limited.at(-1)).toBe(points.at(-1));
  });

  it("downloads a sanitized GPX filename", () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    vi.stubGlobal("URL", {
      createObjectURL: vi.fn(() => "blob:route"),
      revokeObjectURL: vi.fn(),
    });

    downloadPlannedRouteGpx(route, "Sunday / Road Ride");

    expect(click).toHaveBeenCalledOnce();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:route");
    vi.unstubAllGlobals();
  });
});
