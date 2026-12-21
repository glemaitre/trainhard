import { flushPromises, mount } from "@vue/test-utils";
import L from "leaflet";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PlannedRoute } from "../lib/plannedRoute";
import PlannedRouteCard from "./PlannedRouteCard.vue";

const route: PlannedRoute = {
  version: 1,
  waypoints: [
    { lat: 46, lng: 7 },
    { lat: 46.1, lng: 7.1 },
    { lat: 46.2, lng: 7.2 },
  ],
  points: [
    { lat: 46, lng: 7, distance_m: 0, elevation_m: 500 },
    { lat: 46.1, lng: 7.1, distance_m: 15000, elevation_m: 550 },
    { lat: 46.2, lng: 7.2, distance_m: 30000, elevation_m: 525 },
  ],
  distance_m: 30000,
  ascent_m: 50,
  descent_m: 25,
};

const wrappers: ReturnType<typeof mount>[] = [];

function pixels(style: string): number {
  return Number(/width:\s*(\d+)px/.exec(style)?.[1] ?? NaN);
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("PlannedRouteCard", () => {
  it("reroutes across adjacent points when removing a middle waypoint", async () => {
    const routeLeg = vi.fn((start, end) => Promise.resolve([start, end]));
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        routeLeg,
        routeElevation: (points) => Promise.resolve(points.map(() => 500)),
      },
    });
    wrappers.push(wrapper);

    wrapper.vm.removeWaypoint(1);
    await flushPromises();

    expect(routeLeg).toHaveBeenCalledExactlyOnceWith(
      route.waypoints[0],
      route.waypoints[2],
      expect.any(AbortSignal)
    );
    const updated = wrapper.emitted("update:modelValue")?.at(-1)?.[0] as PlannedRoute;
    expect(updated.waypoints).toEqual([route.waypoints[0], route.waypoints[2]]);
  });

  it("keeps a single in-progress waypoint when the parent clears the persisted route", async () => {
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        routeLeg: (start, end) => Promise.resolve([start, end]),
      },
    });
    wrappers.push(wrapper);

    wrapper.vm.removeWaypoint(2);
    await flushPromises();
    wrapper.vm.removeWaypoint(1);
    await flushPromises();

    expect(wrapper.emitted("update:modelValue")?.at(-1)?.[0]).toBeNull();
    await wrapper.setProps({ modelValue: null });
    await flushPromises();

    expect(wrapper.findAll(".planned-route-waypoint")).toHaveLength(1);
  });

  it("undoes and redoes a waypoint change", async () => {
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        routeLeg: (start, end) => Promise.resolve([start, end]),
        routeElevation: (points) => Promise.resolve(points.map(() => 500)),
      },
    });
    wrappers.push(wrapper);

    wrapper.vm.addWaypoint({ lat: 46.3, lng: 7.3 });
    await flushPromises();
    wrapper.vm.undo();
    expect(
      (wrapper.emitted("update:modelValue")?.at(-1)?.[0] as PlannedRoute).waypoints
    ).toHaveLength(3);
    wrapper.vm.redo();
    expect(
      (wrapper.emitted("update:modelValue")?.at(-1)?.[0] as PlannedRoute).waypoints
    ).toHaveLength(4);
  });

  it("opens in read-only mode and ignores exposed route mutations", async () => {
    const routeLeg = vi.fn((start, end) => Promise.resolve([start, end]));
    const wrapper = mount(PlannedRouteCard, { props: { modelValue: route, routeLeg } });
    wrappers.push(wrapper);

    expect(wrapper.find('[aria-label="Undo route change"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Clear planned route"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Edit route"]').exists()).toBe(true);
    expect(wrapper.text()).not.toContain("Click the map to add stops");

    wrapper.vm.addWaypoint({ lat: 46.3, lng: 7.3 });
    wrapper.vm.removeWaypoint(1);
    await flushPromises();
    expect(routeLeg).not.toHaveBeenCalled();
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });

  it("switches explicitly between read-only and edit modes", async () => {
    const wrapper = mount(PlannedRouteCard, { props: { modelValue: route } });
    wrappers.push(wrapper);

    await wrapper.get('[aria-label="Edit route"]').trigger("click");
    expect(wrapper.find('[aria-label="Undo route change"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Clear planned route"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label="Done editing route"]').exists()).toBe(true);

    await wrapper.get('[aria-label="Done editing route"]').trigger("click");
    expect(wrapper.find('[aria-label="Undo route change"]').exists()).toBe(false);
  });

  it("inserts a waypoint off the current route and reroutes through it", async () => {
    const routeLeg = vi.fn((start, end) => Promise.resolve([start, end]));
    const wrapper = mount(PlannedRouteCard, {
      props: { modelValue: route, initiallyEditable: true, routeLeg },
    });
    wrappers.push(wrapper);
    const detour = { lat: 46.5, lng: 6.5 };

    wrapper.vm.insertWaypoint(1, detour);
    await flushPromises();

    expect(routeLeg.mock.calls.map((call) => [call[0], call[1]])).toEqual([
      [route.waypoints[0], detour],
      [detour, route.waypoints[1]],
      [route.waypoints[1], route.waypoints[2]],
    ]);
    const updated = wrapper.emitted("update:modelValue")?.at(-1)?.[0] as PlannedRoute;
    expect(updated.waypoints).toEqual([
      route.waypoints[0],
      detour,
      route.waypoints[1],
      route.waypoints[2],
    ]);
  });

  it("keeps markers draggable once routing settles", async () => {
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        routeLeg: (start, end) => Promise.resolve([start, end]),
      },
    });
    wrappers.push(wrapper);

    wrapper.vm.addWaypoint({ lat: 46.3, lng: 7.3 });
    await flushPromises();

    const roots = wrapper.findAll(".planned-route-marker");
    expect(roots).toHaveLength(4);
    roots.forEach((root) => expect(root.classes()).toContain("leaflet-marker-draggable"));
  });

  it("resizes the map through the shared plot handle", () => {
    const wrapper = mount(PlannedRouteCard, { props: { modelValue: route } });
    wrappers.push(wrapper);

    expect(wrapper.find(".resizable-plot .map").exists()).toBe(true);
    expect(wrapper.findComponent({ name: "ResizablePlot" }).props("storageKey")).toBe(
      "planned-route-map"
    );
  });

  it("styles marker types and opens a dismissible delete menu", async () => {
    const wrapper = mount(PlannedRouteCard, {
      props: { modelValue: route, initiallyEditable: true },
    });
    wrappers.push(wrapper);
    const markers = wrapper.findAll(".planned-route-waypoint");

    expect(markers[0].classes()).toContain("waypoint-start");
    expect(markers[1].classes()).toContain("waypoint-intermediate");
    expect(markers[2].classes()).toContain("waypoint-end");
    // The circle sits inside a wider transparent root so it stays easy to grab.
    const rootWidth = wrapper.findAll(".planned-route-marker")[0].attributes("style") ?? "";
    expect(pixels(rootWidth)).toBeGreaterThan(pixels(markers[0].attributes("style") ?? ""));

    await markers[1].trigger("contextmenu", { clientX: 120, clientY: 80 });
    expect(wrapper.get(".waypoint-context-menu").attributes("style")).toContain("left: 120px");
    expect(wrapper.get(".context-menu-item").text()).toContain("Delete waypoint");

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await wrapper.vm.$nextTick();
    expect(wrapper.find(".waypoint-context-menu").exists()).toBe(false);
  });

  it("shows elevation only after expanding See more", async () => {
    const wrapper = mount(PlannedRouteCard, { props: { modelValue: route } });
    wrappers.push(wrapper);

    expect(wrapper.get(".more").text()).toContain("See more");
    expect(wrapper.findComponent({ name: "PlannedRouteElevationChart" }).exists()).toBe(false);
    await wrapper.get(".more").trigger("click");
    expect(wrapper.findComponent({ name: "PlannedRouteElevationChart" }).exists()).toBe(true);
  });

  it("hides the library toggle until loaders are provided", () => {
    const wrapper = mount(PlannedRouteCard, {
      props: { modelValue: route, initiallyEditable: true },
    });
    wrappers.push(wrapper);
    expect(wrapper.find('[aria-label="Route editor source"]').exists()).toBe(false);
  });

  it("applies a library route and returns to manual editing", async () => {
    const geometry: PlannedRoute = {
      ...route,
      waypoints: [
        { lat: 47, lng: 8 },
        { lat: 47.1, lng: 8.1 },
      ],
    };
    const loadSavedRoutes = vi.fn().mockResolvedValue([
      {
        id: 3,
        athlete_id: "a1",
        name: "Col loop",
        distance_m: geometry.distance_m,
        ascent_m: geometry.ascent_m,
        descent_m: geometry.descent_m,
        south: 46,
        west: 7,
        north: 46.2,
        east: 7.2,
        centroid_lat: 46.1,
        centroid_lng: 7.1,
        preview_points: geometry.waypoints,
        created_at: "2026-08-01T00:00:00Z",
        updated_at: "2026-08-02T00:00:00Z",
      },
    ]);
    const loadSavedRoute = vi.fn().mockResolvedValue({
      id: 3,
      athlete_id: "a1",
      name: "Col loop",
      distance_m: geometry.distance_m,
      ascent_m: geometry.ascent_m,
      descent_m: geometry.descent_m,
      south: 47,
      west: 8,
      north: 47.1,
      east: 8.1,
      centroid_lat: 47.05,
      centroid_lng: 8.05,
      preview_points: geometry.waypoints,
      created_at: "2026-08-01T00:00:00Z",
      updated_at: "2026-08-02T00:00:00Z",
      geometry,
    });
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        loadSavedRoutes,
        loadSavedRoute,
      },
    });
    wrappers.push(wrapper);

    await wrapper
      .get('[aria-label="Route editor source"] .segmented-btn:last-child')
      .trigger("click");
    await flushPromises();
    expect(loadSavedRoutes).toHaveBeenCalled();
    expect(wrapper.get("tbody tr .route-number").text()).toBe("1");
    expect(wrapper.text()).not.toContain("Col loop");
    await wrapper.get("tbody tr").trigger("click");
    await flushPromises();
    expect(loadSavedRoute).toHaveBeenCalledWith(3);
    const updated = wrapper.emitted("update:modelValue")?.at(-1)?.[0] as PlannedRoute;
    expect(updated.waypoints).toEqual(geometry.waypoints);
    expect(wrapper.get('[aria-label="Route editor source"] .segmented-btn.active').text()).toBe(
      "Manual"
    );
  });

  it("previews library routes on the map and highlights the hovered row", async () => {
    const summary = {
      id: 7,
      athlete_id: "a1",
      name: "Lake loop",
      distance_m: 30000,
      ascent_m: 50,
      descent_m: 25,
      south: 46,
      west: 7,
      north: 46.2,
      east: 7.2,
      centroid_lat: 46.1,
      centroid_lng: 7.1,
      preview_points: [
        { lat: 46, lng: 7 },
        { lat: 46.2, lng: 7.2 },
      ],
      created_at: "2026-08-01T00:00:00Z",
      updated_at: "2026-08-02T00:00:00Z",
    };
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        loadSavedRoutes: vi.fn().mockResolvedValue([summary]),
        loadSavedRoute: vi.fn(),
      },
      attachTo: document.body,
    });
    wrappers.push(wrapper);

    await wrapper
      .get('[aria-label="Route editor source"] .segmented-btn:last-child')
      .trigger("click");
    await flushPromises();

    const preview = () => document.querySelectorAll(".leaflet-overlay-pane path")[1];
    expect(preview()).toBeTruthy();
    expect(preview().getAttribute("stroke-width")).toBe("3");

    await wrapper.get("tbody tr").trigger("mouseenter");
    expect(preview().getAttribute("stroke-width")).toBe("5");

    await wrapper.get("tbody tr").trigger("mouseleave");
    expect(preview().getAttribute("stroke-width")).toBe("3");
  });

  it("lists only library routes in the current map view and does not fit the whole library", async () => {
    const nearby = {
      id: 7,
      athlete_id: "a1",
      name: "Lake loop",
      distance_m: 30000,
      ascent_m: 50,
      descent_m: 25,
      south: 46,
      west: 7,
      north: 46.2,
      east: 7.2,
      centroid_lat: 46.1,
      centroid_lng: 7.1,
      preview_points: [
        { lat: 46, lng: 7 },
        { lat: 46.2, lng: 7.2 },
      ],
      created_at: "2026-08-01T00:00:00Z",
      updated_at: "2026-08-02T00:00:00Z",
    };
    const far = (id: number) => ({
      ...nearby,
      id,
      name: `Sydney loop ${id}`,
      south: -34,
      west: 150,
      north: -33,
      east: 151,
      centroid_lat: -33.5,
      centroid_lng: 150.5,
      preview_points: [
        { lat: -34, lng: 150 },
        { lat: -33, lng: 151 },
      ],
    });
    const loadSavedRoutes = vi.fn().mockResolvedValue([nearby, far(8), far(9)]);
    const setView = vi.spyOn(L.Map.prototype, "setView");
    const wrapper = mount(PlannedRouteCard, {
      props: {
        modelValue: route,
        initiallyEditable: true,
        loadSavedRoutes,
        loadSavedRoute: vi.fn(),
      },
      attachTo: document.body,
    });
    wrappers.push(wrapper);
    await flushPromises();
    vi.spyOn(L.Map.prototype, "getBounds").mockReturnValue(L.latLngBounds([45, 6], [47, 9]));
    const fitBounds = vi.spyOn(L.Map.prototype, "fitBounds");
    const fitCalls = fitBounds.mock.calls.length;

    await wrapper
      .get('[aria-label="Route editor source"] .segmented-btn:last-child')
      .trigger("click");
    await flushPromises();

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(fitBounds.mock.calls.length).toBe(fitCalls);

    vi.mocked(L.Map.prototype.getBounds).mockReturnValue(L.latLngBounds([-40, 140], [-30, 160]));
    (setView.mock.contexts[0] as L.Map).fire("moveend");
    await flushPromises();
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(loadSavedRoutes).toHaveBeenCalledTimes(1);
    expect(fitBounds.mock.calls.length).toBe(fitCalls);
    fitBounds.mockRestore();
    setView.mockRestore();
    vi.mocked(L.Map.prototype.getBounds).mockRestore();
  });
});
