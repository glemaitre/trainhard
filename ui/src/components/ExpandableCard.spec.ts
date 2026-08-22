import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import ExpandableCard from "./ExpandableCard.vue";

describe("ExpandableCard", () => {
  it("renders title and icon without a See more control when there is no extra pane", () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Details", icon: "fa-solid fa-circle-info" },
      slots: { default: "<p>Body</p>" },
    });

    expect(wrapper.get(".title-text").text()).toContain("Details");
    expect(wrapper.get(".title-icon").classes()).toContain("fa-circle-info");
    expect(wrapper.text()).toContain("Body");
    expect(wrapper.find(".more").exists()).toBe(false);
  });

  it("places title-extra and actions in the header", () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Section", icon: "fa-solid fa-bolt" },
      slots: {
        "title-extra": '<span data-testid="extra">hint</span>',
        actions: '<button type="button">Edit</button>',
        default: "<p>Body</p>",
      },
    });

    expect(wrapper.get('[data-testid="extra"]').text()).toBe("hint");
    expect(wrapper.get(".actions").text()).toBe("Edit");
  });

  it("toggles expandable content and emits expanded", async () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Section", icon: "fa-solid fa-chart-line" },
      slots: {
        default: "<p>Summary</p>",
        expandableContent: "<p>More</p>",
      },
    });

    expect(wrapper.text()).not.toContain("More");
    await wrapper.get(".more").trigger("click");
    expect(wrapper.text()).toContain("More");
    expect(wrapper.get(".more").text()).toContain("See less");
    expect(wrapper.emitted("expanded")).toEqual([[true]]);

    await wrapper.get(".more").trigger("click");
    expect(wrapper.get(".more").text()).toContain("See more");
    expect(wrapper.emitted("expanded")).toEqual([[true], [false]]);
  });

  it("exposes expand and collapse", async () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Card", icon: "fa-solid fa-gear" },
      slots: { expandableContent: "<p>Extra</p>" },
    });

    wrapper.vm.expand();
    await nextTick();
    expect(wrapper.text()).toContain("Extra");
    expect(wrapper.emitted("expanded")).toEqual([[true]]);

    wrapper.vm.collapse();
    await nextTick();
    expect(wrapper.emitted("expanded")).toEqual([[true], [false]]);
  });
});

describe("ExpandableCard resizing", () => {
  const STORAGE_KEY = "trainhard-card-height:test-card";
  // The runner's global localStorage is a stub without the Storage methods.
  const store = new Map<string, string>();

  function mountResizable(resizable = true) {
    return mount(ExpandableCard, {
      props: { title: "Plot", icon: "fa-solid fa-chart-line", resizable, resizeKey: "test-card" },
      slots: { default: "<p>Body</p>" },
      attachTo: document.body,
    });
  }

  function drag(wrapper: ReturnType<typeof mountResizable>, deltaY: number) {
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

  it("only shows the handle when resizable", () => {
    expect(mountResizable(false).find(".resize-handle").exists()).toBe(false);
    expect(mountResizable().find(".resize-handle").exists()).toBe(true);
  });

  it("sets the pane height from a drag and remembers it", async () => {
    const wrapper = mountResizable();
    // The test DOM has no layout, so the unmeasurable pane starts at the minimum.
    drag(wrapper, 120);
    await nextTick();

    expect(wrapper.get(".pane").attributes("style")).toContain("--chart-height: 360px");
    expect(localStorage.getItem(STORAGE_KEY)).toBe("360");
  });

  it("restores a stored height on mount and resets on double-click", async () => {
    localStorage.setItem(STORAGE_KEY, "500");
    const wrapper = mountResizable();

    expect(wrapper.get(".pane").attributes("style")).toContain("--chart-height: 500px");

    await wrapper.get(".resize-handle").trigger("dblclick");
    expect(wrapper.get(".pane").attributes("style")).toBeUndefined();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("adjusts with the arrow keys and clamps to the allowed range", async () => {
    localStorage.setItem(STORAGE_KEY, "400");
    const wrapper = mountResizable();

    await wrapper.get(".resize-handle").trigger("keydown", { key: "ArrowDown" });
    expect(wrapper.get(".pane").attributes("style")).toContain("--chart-height: 432px");

    await wrapper.get(".resize-handle").trigger("keydown", { key: "ArrowUp" });
    expect(wrapper.get(".pane").attributes("style")).toContain("--chart-height: 400px");

    drag(wrapper, -5000);
    await nextTick();
    expect(wrapper.get(".pane").attributes("style")).toContain("--chart-height: 240px");
  });
});
