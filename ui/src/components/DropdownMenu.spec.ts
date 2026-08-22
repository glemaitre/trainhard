import { mount } from "@vue/test-utils";
import { h, nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import DropdownMenu from "./DropdownMenu.vue";

function mountDropdown() {
  return mount(DropdownMenu, {
    attachTo: document.body,
    props: {
      align: "right",
      maxVisibleItems: 5,
    },
    slots: {
      trigger: ({ open, toggle, triggerAttrs }) =>
        h(
          "button",
          {
            ...triggerAttrs,
            type: "button",
            onClick: toggle,
          },
          open ? "Close" : "Open"
        ),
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
    ).mockReturnValue({
      bottom: 48,
      height: 40,
      left: 40,
      right: 140,
      top: 8,
      width: 100,
      x: 40,
      y: 8,
      toJSON: () => ({}),
    });

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await nextTick();

    expect(wrapper.get(".dropdown-panel").classes()).toContain("align-right");
    expect(wrapper.get(".dropdown-panel").attributes("style")).toContain("top: 56px");
    expect(wrapper.findAll(".test-item")).toHaveLength(6);
    expect(wrapper.get(".dropdown-body").attributes("style")).toContain("max-height: 13.75rem");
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
});
