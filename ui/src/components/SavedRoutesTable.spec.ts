import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { SavedRouteSummary } from "../lib/api";
import SavedRoutesTable from "./SavedRoutesTable.vue";

function route(id: number, name = `Route ${id}`): SavedRouteSummary {
  return {
    id,
    athlete_id: "a1",
    name,
    distance_m: 25000,
    ascent_m: 400,
    descent_m: 380,
    south: 45,
    west: 6,
    north: 45.2,
    east: 6.2,
    centroid_lat: 45.1,
    centroid_lng: 6.1,
    preview_points: [
      { lat: 45, lng: 6 },
      { lat: 45.2, lng: 6.2 },
    ],
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-02T00:00:00Z",
  };
}

describe("SavedRoutesTable", () => {
  it("highlights a hovered row and emits hover", async () => {
    const wrapper = mount(SavedRoutesTable, {
      props: { routes: [route(1), route(2)], hoveredId: 2 },
    });
    const rows = wrapper.findAll("tbody tr");
    expect(rows[1].classes()).toContain("hovered");
    await rows[0].trigger("mouseenter");
    expect(wrapper.emitted("hover")?.[0]).toEqual([1]);
  });

  it("emits delete without selecting", async () => {
    const wrapper = mount(SavedRoutesTable, {
      props: { routes: [route(1, "Loop")], canDelete: true, selectable: true },
    });
    await wrapper.get('button[aria-label="Delete Loop"]').trigger("click");
    expect(wrapper.emitted("delete")?.[0]?.[0]).toMatchObject({ id: 1 });
    expect(wrapper.emitted("select")).toBeUndefined();
  });

  it("emits edit and duplicate without selecting", async () => {
    const wrapper = mount(SavedRoutesTable, {
      props: {
        routes: [route(1)],
        canEdit: true,
        canDuplicate: true,
        selectable: true,
      },
    });
    await wrapper.get('[aria-label="Edit route"]').trigger("click");
    await wrapper.get('[aria-label="Duplicate route"]').trigger("click");
    expect(wrapper.emitted("edit")?.[0]?.[0]).toMatchObject({ id: 1 });
    expect(wrapper.emitted("duplicate")?.[0]?.[0]).toMatchObject({ id: 1 });
    expect(wrapper.emitted("select")).toBeUndefined();
  });

  it("emits select when selectable", async () => {
    const wrapper = mount(SavedRoutesTable, {
      props: { routes: [route(4)], selectable: true },
    });
    await wrapper.get("tbody tr").trigger("click");
    expect(wrapper.emitted("select")?.[0]?.[0]).toMatchObject({ id: 4 });
  });

  it("numbers rows per page and publishes the visible page", async () => {
    const routes = Array.from({ length: 12 }, (_, index) => route(index + 1));
    const wrapper = mount(SavedRoutesTable, { props: { routes, numbered: true } });

    expect(wrapper.text()).not.toContain("Route 1");
    expect(wrapper.findAll("tbody tr .route-number").map((cell) => cell.text())).toEqual(
      Array.from({ length: 10 }, (_, index) => String(index + 1))
    );
    expect(wrapper.emitted("visible")?.at(-1)?.[0]).toHaveLength(10);

    await wrapper.get('button[aria-label="Next page"]').trigger("click");
    expect(wrapper.findAll("tbody tr .route-number").map((cell) => cell.text())).toEqual([
      "1",
      "2",
    ]);
    expect(wrapper.emitted("visible")?.at(-1)?.[0]).toMatchObject([{ id: 11 }, { id: 12 }]);
  });
});
