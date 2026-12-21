import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchRouteElevations, fetchRouteLeg } from "./routeServices";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("route services", () => {
  it("maps OSRM longitude-latitude coordinates", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          code: "Ok",
          routes: [
            {
              geometry: {
                coordinates: [
                  [7.1, 46.2],
                  [7.2, 46.3],
                ],
              },
            },
          ],
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchRouteLeg({ lat: 46.2, lng: 7.1 }, { lat: 46.3, lng: 7.2 })).resolves.toEqual([
      { lat: 46.2, lng: 7.1 },
      { lat: 46.3, lng: 7.2 },
    ]);
    expect(fetchMock.mock.calls[0][0]).toContain("7.1,46.2;7.2,46.3");
  });

  it("surfaces an OSRM failure instead of returning an empty leg", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ code: "NoRoute", routes: [] }),
      })
    );

    await expect(fetchRouteLeg({ lat: 46.2, lng: 7.1 }, { lat: 46.3, lng: 7.2 })).rejects.toThrow(
      "No cycling route"
    );
  });

  it("chunks elevation lookups and preserves unavailable samples", async () => {
    const fetchMock = vi.fn().mockImplementation((_, init: RequestInit) => {
      const count = JSON.parse(init.body as string).locations.length;
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            results: Array.from({ length: count }, (_, index) => ({
              elevation: index === 0 ? null : 500 + index,
            })),
          }),
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const points = Array.from({ length: 2_001 }, (_, index) => ({
      lat: 46 + index / 100_000,
      lng: 7,
    }));

    const elevations = await fetchRouteElevations(points);

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(elevations).toHaveLength(2_001);
    expect(elevations[0]).toBeNull();
  });

  it("does not wait out a retry after the lookup was already aborted", async () => {
    const controller = new AbortController();
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(() => {
        controller.abort();
        return Promise.reject(new Error("Elevation service returned 503."));
      })
      .mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ results: [{ elevation: 500 }] }),
      });
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      fetchRouteElevations([{ lat: 46, lng: 7 }], controller.signal)
    ).rejects.toMatchObject({ name: "AbortError" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
