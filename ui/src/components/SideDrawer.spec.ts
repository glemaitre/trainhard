import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import SideDrawer from "./SideDrawer.vue";

const wrappers: ReturnType<typeof mount>[] = [];

function mountDrawer(open = true) {
  const wrapper = mount(SideDrawer, {
    props: { open, ariaLabel: "Activity details" },
    slots: {
      toolbar: '<button class="tool">Close</button>',
      title: "<h2>Morning ride</h2>",
      default: "<p>Drawer body</p>",
    },
    attachTo: document.body,
  });
  wrappers.push(wrapper);
  return wrapper;
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("SideDrawer", () => {
  it("teleports an accessible drawer and its slots", async () => {
    mountDrawer();
    await flushPromises();

    const dialog = document.body.querySelector<HTMLElement>('[role="dialog"]');
    expect(dialog?.getAttribute("aria-label")).toBe("Activity details");
    expect(dialog?.textContent).toContain("Morning ride");
    expect(dialog?.textContent).toContain("Drawer body");
    expect(document.activeElement).toBe(dialog);
  });

  it("closes from the backdrop and Escape", async () => {
    const wrapper = mountDrawer();
    document.body.querySelector<HTMLElement>(".backdrop")?.click();
    await flushPromises();
    expect(wrapper.emitted("close")).toHaveLength(1);

    document.body
      .querySelector<HTMLElement>(".surface")
      ?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await flushPromises();
    expect(wrapper.emitted("close")).toHaveLength(2);
  });

  it("does not render while closed", () => {
    mountDrawer(false);
    expect(document.body.querySelector('[role="dialog"]')).toBeNull();
  });
});
