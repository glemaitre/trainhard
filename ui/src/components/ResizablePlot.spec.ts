import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import ResizablePlot from "./ResizablePlot.vue";

describe("ResizablePlot", () => {
  const STORAGE_KEY = "trainhard-plot-height:test-plot";
  // The runner's global localStorage is a stub without the Storage methods.
  const store = new Map<string, string>();

  function mountPlot() {
    return mount(ResizablePlot, {
      props: { storageKey: "test-plot" },
      slots: { default: "<p>Chart</p>" },
      attachTo: document.body,
    });
  }

  function drag(wrapper: ReturnType<typeof mountPlot>, deltaY: number) {
    const handle = wrapper.get(".resize-handle").element;
    handle.dispatchEvent(new PointerEvent("pointerdown", { button: 0, clientY: 100 }));
    handle.dispatchEvent(new PointerEvent("pointermove", { clientY: 100 + deltaY }));
    handle.dispatchEvent(new PointerEvent("pointerup", { clientY: 100 + deltaY }));
  }

  beforeEach(() => {
    store.clear();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
      removeItem: (key: string) => store.delete(key),
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the plot content above its own handle", () => {
    const wrapper = mountPlot();

    expect(wrapper.get(".plot").text()).toBe("Chart");
    expect(wrapper.get(".resize-handle").attributes("aria-label")).toBe("Resize plot height");
  });

  it("sets the plot height from a drag and remembers it", async () => {
    const wrapper = mountPlot();
    // The test DOM has no layout, so the unmeasurable plot starts at the minimum.
    drag(wrapper, 120);
    await nextTick();

    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 360px");
    expect(localStorage.getItem(STORAGE_KEY)).toBe("360");
  });

  it("restores a stored height on mount and resets on double-click", async () => {
    localStorage.setItem(STORAGE_KEY, "500");
    const wrapper = mountPlot();

    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 500px");

    await wrapper.get(".resize-handle").trigger("dblclick");
    expect(wrapper.get(".plot").attributes("style")).toBeUndefined();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("adjusts with the arrow keys and clamps to the allowed range", async () => {
    localStorage.setItem(STORAGE_KEY, "400");
    const wrapper = mountPlot();

    await wrapper.get(".resize-handle").trigger("keydown", { key: "ArrowDown" });
    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 432px");

    await wrapper.get(".resize-handle").trigger("keydown", { key: "ArrowUp" });
    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 400px");

    drag(wrapper, -5000);
    await nextTick();
    expect(wrapper.get(".plot").attributes("style")).toContain("--chart-height: 240px");
  });
});
