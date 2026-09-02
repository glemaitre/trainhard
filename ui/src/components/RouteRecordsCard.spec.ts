import { flushPromises, mount } from "@vue/test-utils";
import L from "leaflet";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SavedRouteDetail, SavedRouteSummary } from "../lib/api";
import RouteRecordsCard from "./RouteRecordsCard.vue";

function summary(id: number): SavedRouteSummary {
  return {
    id,
    athlete_id: "a1",
    name: `Loop ${id}`,
    distance_m: 20000,
    ascent_m: 300,
    descent_m: 280,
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
}

function detail(id: number): SavedRouteDetail {
  const route = summary(id);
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

function callbacks() {
  return {
    loadSavedRoute: vi.fn((id: number) => Promise.resolve(detail(id))),
    createSavedRoute: vi.fn((geometry: SavedRouteDetail["geometry"]) =>
      Promise.resolve({ ...detail(99), geometry })
    ),
    patchSavedRoute: vi.fn((_id: number, geometry: SavedRouteDetail["geometry"]) =>
      Promise.resolve({ ...detail(_id), geometry })
    ),
    duplicateSavedRoute: vi.fn((id: number, geometry: SavedRouteDetail["geometry"]) =>
      Promise.resolve({ ...detail(id), geometry })
    ),
  };
}

const wrappers: ReturnType<typeof mount>[] = [];

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
  document.body.querySelectorAll(".confirm-dialog").forEach((node) => node.remove());
});

describe("RouteRecordsCard", () => {
  it("shows an empty state before any routes are saved", async () => {
    const wrapper = mount(RouteRecordsCard, {
      props: {
        ...callbacks(),
        loadSavedRoutes: vi.fn().mockResolvedValue([]),
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();
    expect(wrapper.text()).toContain("Routes appear here when you save");
  });

  it("highlights a table row on hover after expanding See more", async () => {
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: {
        ...callbacks(),
        loadSavedRoutes: vi.fn().mockResolvedValue([summary(1), summary(2)]),
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();
    await wrapper.get(".more").trigger("click");
    const rows = wrapper.findAll("tbody tr");
    await rows[0].trigger("mouseenter");
    expect(rows[0].classes()).toContain("hovered");
  });

  it("expands the route list and keeps fitting the cluster when its number is clicked", async () => {
    const fitBounds = vi.spyOn(L.Map.prototype, "fitBounds");
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: {
        ...callbacks(),
        loadSavedRoutes: vi.fn().mockResolvedValue([summary(1), summary(2)]),
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();
    fitBounds.mockClear();

    document
      .querySelector<HTMLElement>(".route-cluster")
      ?.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    await flushPromises();

    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("true");
    expect(fitBounds).toHaveBeenCalled();
    fitBounds.mockRestore();
  });

  it("numbers the expanded table and labels the matching map routes", async () => {
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: {
        ...callbacks(),
        loadSavedRoutes: vi
          .fn()
          .mockResolvedValue(Array.from({ length: 12 }, (_, i) => summary(i + 1))),
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();
    await wrapper.get(".more").trigger("click");
    await flushPromises();

    expect(wrapper.findAll("tbody tr .route-number").map((cell) => cell.text())).toEqual(
      Array.from({ length: 10 }, (_, i) => String(i + 1))
    );
    expect(wrapper.find("tbody tr strong").exists()).toBe(false);
    expect(
      [...document.querySelectorAll(".route-record-badge")].map((badge) => badge.textContent)
    ).toEqual(Array.from({ length: 10 }, (_, i) => String(i + 1)));

    await wrapper.get('button[aria-label="Next page"]').trigger("click");
    await flushPromises();
    expect(wrapper.findAll("tbody tr .route-number").map((cell) => cell.text())).toEqual([
      "1",
      "2",
    ]);
    expect(
      [...document.querySelectorAll(".route-record-badge")].map((badge) => badge.textContent)
    ).toEqual(["1", "2"]);
  });

  it("lists only routes in the current map view and follows map movement", async () => {
    const far = (id: number): SavedRouteSummary => ({
      ...summary(id),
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
    const loadSavedRoutes = vi.fn().mockResolvedValue([summary(1), far(2), far(3)]);
    const setView = vi.spyOn(L.Map.prototype, "setView");
    const getBounds = vi
      .spyOn(L.Map.prototype, "getBounds")
      .mockReturnValue(L.latLngBounds([46, 7], [46.3, 7.3]));
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: { ...callbacks(), loadSavedRoutes, deleteSavedRoute: vi.fn() },
    });
    wrappers.push(wrapper);
    await flushPromises();
    await wrapper.get(".more").trigger("click");
    await flushPromises();

    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.text()).not.toContain("No saved routes in this map view.");

    getBounds.mockReturnValue(L.latLngBounds([-40, 140], [-30, 160]));
    (setView.mock.contexts[0] as L.Map).fire("moveend");
    await flushPromises();
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(loadSavedRoutes).toHaveBeenCalledTimes(1);
    getBounds.mockRestore();
    setView.mockRestore();
  });

  it("opens the route editor and duplicates from table actions", async () => {
    const routeCallbacks = callbacks();
    const loadSavedRoutes = vi.fn().mockResolvedValue([summary(1)]);
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: {
        ...routeCallbacks,
        loadSavedRoutes,
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();
    await wrapper.get(".more").trigger("click");

    await wrapper.get('[aria-label="Edit route"]').trigger("click");
    await flushPromises();
    expect(routeCallbacks.loadSavedRoute).toHaveBeenCalledWith(1);
    expect(document.body.textContent).toContain("Edit route record");
    document.body.querySelector<HTMLButtonElement>('[aria-label="Save route record"]')?.click();
    await flushPromises();
    expect(routeCallbacks.patchSavedRoute).toHaveBeenCalledWith(1, detail(1).geometry);

    await wrapper.get('[aria-label="Duplicate route"]').trigger("click");
    await flushPromises();
    expect(document.body.textContent).toContain("Duplicate route record");
    document.body.querySelector<HTMLButtonElement>('[aria-label="Save route record"]')?.click();
    await flushPromises();
    expect(routeCallbacks.duplicateSavedRoute).toHaveBeenCalledWith(1, detail(1).geometry);
    expect(loadSavedRoutes).toHaveBeenCalledTimes(3);
  });

  it("opens a blank route editor and creates a valid route", async () => {
    const routeCallbacks = callbacks();
    const loadSavedRoutes = vi.fn().mockResolvedValue([]);
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: {
        ...routeCallbacks,
        loadSavedRoutes,
        deleteSavedRoute: vi.fn(),
      },
    });
    wrappers.push(wrapper);
    await flushPromises();

    await wrapper.get('[aria-label="Add route record"]').trigger("click");
    expect(document.body.textContent).toContain("Add route record");
    const save = document.body.querySelector<HTMLButtonElement>(
      'button[form="saved-route-editor-form"]'
    );
    expect(save?.disabled).toBe(true);

    wrapper
      .findComponent({ name: "PlannedRouteCard" })
      .vm.$emit("update:modelValue", detail(1).geometry);
    await flushPromises();
    expect(save?.disabled).toBe(false);
    save?.click();
    await flushPromises();

    expect(routeCallbacks.createSavedRoute).toHaveBeenCalledWith(detail(1).geometry);
    expect(loadSavedRoutes).toHaveBeenCalledTimes(2);
  });

  it("deletes a route after confirm", async () => {
    const deleteSavedRoute = vi.fn().mockResolvedValue(undefined);
    const loadSavedRoutes = vi
      .fn()
      .mockResolvedValueOnce([summary(1)])
      .mockResolvedValueOnce([]);
    const wrapper = mount(RouteRecordsCard, {
      attachTo: document.body,
      props: { ...callbacks(), loadSavedRoutes, deleteSavedRoute },
    });
    wrappers.push(wrapper);
    await flushPromises();
    await wrapper.get(".more").trigger("click");
    await wrapper.get('[aria-label="Delete Loop 1"]').trigger("click");
    document.body.querySelector<HTMLButtonElement>(".confirm-dialog .confirm")?.click();
    await flushPromises();
    expect(deleteSavedRoute).toHaveBeenCalledWith(1);
    expect(wrapper.text()).toContain("Routes appear here when you save");
  });
});
