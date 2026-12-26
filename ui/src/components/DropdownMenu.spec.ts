import { mount } from "@vue/test-utils";
import { h, nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import DropdownMenu from "./DropdownMenu.vue";

const triggerRect: DOMRect = {
  bottom: 48,
  height: 40,
  left: 40,
  right: 140,
  top: 8,
  width: 100,
  x: 40,
  y: 8,
  toJSON: () => ({}),
};

function mountDropdown({ frame = false }: { frame?: boolean } = {}) {
  return mount(DropdownMenu, {
    attachTo: document.body,
    props: {
      align: "right",
      maxVisibleItems: 5,
    },
    slots: {
      trigger: ({ open, toggle, triggerAttrs }) => {
        const button = h(
          "button",
          {
            ...triggerAttrs,
            type: "button",
            onClick: toggle,
          },
          open ? "Close" : "Open"
        );
        return frame ? h("div", { "data-dropdown-anchor": "" }, [button]) : button;
      },
      default: () =>
        Array.from({ length: 6 }, (_, index) =>
          h("button", { class: "test-item", role: "menuitem" }, `Item ${index + 1}`)
        ),
    },
  });
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("DropdownMenu", () => {
  it("opens below its trigger with a five-row scroll limit", async () => {
    const wrapper = mountDropdown();
    vi.spyOn(
      wrapper.get("[data-dropdown-trigger]").element,
      "getBoundingClientRect"
    ).mockReturnValue(triggerRect);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await nextTick();

    expect(wrapper.get(".dropdown-panel").classes()).toContain("align-right");
    const style = wrapper.get(".dropdown-panel").attributes("style");
    expect(style).toContain("top: 56px");
    // Hung off the trigger's right edge (1024 - 140), never a measured width.
    expect(style).toContain("right: 884px");
    expect(style).toContain("left: auto");
    expect(wrapper.findAll(".test-item")).toHaveLength(6);
    expect(wrapper.get(".dropdown-body").attributes("style")).toContain("max-height: 13.75rem");
  });

  it("hangs off the framing anchor rather than the trigger inside it", async () => {
    const wrapper = mountDropdown({ frame: true });
    vi.spyOn(
      wrapper.get("[data-dropdown-anchor]").element,
      "getBoundingClientRect"
    ).mockReturnValue({ ...triggerRect, bottom: 56, right: 150 } as DOMRect);

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await nextTick();

    const style = wrapper.get(".dropdown-panel").attributes("style");
    expect(style).toContain("right: 874px");
    expect(style).toContain("top: 64px");
  });

  it("closes outside and restores trigger focus on Escape", async () => {
    const wrapper = mountDropdown();
    const trigger = wrapper.get<HTMLButtonElement>("[data-dropdown-trigger]");

    await trigger.trigger("click");
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await nextTick();

    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
    expect(document.activeElement).toBe(trigger.element);

    await trigger.trigger("click");
    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    await nextTick();

    expect(wrapper.find(".dropdown-panel").exists()).toBe(false);
  });

  it("emits open and close state changes", async () => {
    const onOpen = vi.fn();
    const onClose = vi.fn();
    const wrapper = mount(DropdownMenu, {
      props: { onOpen, onClose },
      slots: {
        trigger: ({ toggle, triggerAttrs }) =>
          h("button", { ...triggerAttrs, onClick: toggle }, "Toggle"),
      },
    });

    await wrapper.get("button").trigger("click");
    await wrapper.get("button").trigger("click");

    expect(onOpen).toHaveBeenCalledOnce();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("opens over its anchor without menu semantics when in place", async () => {
    const wrapper = mount(DropdownMenu, {
      attachTo: document.body,
      props: { align: "right", inPlace: true, menu: false },
      slots: {
        trigger: ({ toggle, triggerAttrs }) =>
          h("button", { ...triggerAttrs, type: "button", onClick: toggle }, "Legend"),
        default: () => h("p", { class: "panel-body" }, "Settings"),
      },
    });
    vi.spyOn(
      wrapper.get("[data-dropdown-trigger]").element,
      "getBoundingClientRect"
    ).mockReturnValue({ ...triggerRect, top: 40 });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await nextTick();

    const panel = wrapper.get(".dropdown-panel");
    expect(panel.classes()).toContain("in-place");
    expect(panel.attributes("role")).toBeUndefined();
    expect(panel.attributes("style")).toContain("top: 40px");
    expect(wrapper.get("[data-dropdown-trigger]").attributes("aria-haspopup")).toBeUndefined();
    // The 14rem scroll cap belongs to hanging menus, not the in-place panel.
    expect(wrapper.get(".dropdown-body").attributes("style")).toBeUndefined();
    wrapper.unmount();
  });
});
