import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import WorkspaceLayout, { type WorkspaceNavItem } from "./WorkspaceLayout.vue";

const items: WorkspaceNavItem[] = [
  { key: "profile", label: "Profile", icon: "fa-solid fa-user" },
  { key: "training", label: "Training" },
  { key: "planning", label: "Planning", disabled: true },
  { key: "summary", label: "Summary", parentKey: "training" },
  { key: "calendar", label: "Calendar", parentKey: "training", disabled: true },
  { key: "overview", label: "Overview", parentKey: "profile", icon: "fa-solid fa-chart-pie" },
];

type Listener = (event: MediaQueryListEvent) => void;

/** Drives the component's `(max-width: 768px)` check and returns a trigger for
 * viewport changes. */
function stubViewport(mobile: boolean) {
  const listeners = new Set<Listener>();
  vi.spyOn(window, "matchMedia").mockImplementation(
    (media: string) =>
      ({
        matches: mobile,
        media,
        addEventListener: (_: string, listener: Listener) => listeners.add(listener),
        removeEventListener: (_: string, listener: Listener) => listeners.delete(listener),
      }) as unknown as MediaQueryList
  );
  return (matches: boolean) => {
    listeners.forEach((listener) => listener({ matches } as MediaQueryListEvent));
    return nextTick();
  };
}

function mountLayout(props: Partial<InstanceType<typeof WorkspaceLayout>["$props"]> = {}) {
  return mount(WorkspaceLayout, {
    attachTo: document.body,
    props: { activeTab: "training", items, ...props },
    slots: { default: '<p class="content">Body</p>' },
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

describe("WorkspaceLayout", () => {
  it("renders parentless items as tabs and marks the active one", () => {
    stubViewport(false);
    const wrapper = mountLayout();

    const tabs = wrapper.findAll(".tab");
    expect(tabs.map((tab) => tab.text())).toEqual(["Profile", "Training", "Planning"]);
    expect(tabs[1].attributes("aria-selected")).toBe("true");
    expect(tabs[0].attributes("aria-selected")).toBe("false");
    expect(tabs[1].attributes("tabindex")).toBe("0");
    expect(tabs[0].attributes("tabindex")).toBe("-1");
    expect(wrapper.get(".workspace-main .content").text()).toBe("Body");
  });

  it("shows only the active tab children in the panel, open by default on desktop", () => {
    stubViewport(false);
    const wrapper = mountLayout();

    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Summary",
      "Calendar",
    ]);
    expect(wrapper.find(".panel-title").exists()).toBe(false);
    expect(wrapper.get(".workspace-body").classes()).toContain("with-panel");
    expect(wrapper.find(".workspace-bar .panel-toggle").exists()).toBe(false);
    expect(wrapper.get(".panel-footer .panel-toggle").attributes("aria-expanded")).toBe("true");
    expect(wrapper.find(".workspace-panel").classes()).not.toContain("drawer");
    expect(wrapper.find('[data-testid="workspace-backdrop"]').exists()).toBe(false);
  });

  it("marks the child matching activeAnchor as current", () => {
    stubViewport(false);
    const wrapper = mountLayout({ activeAnchor: "calendar" });

    const [summary, calendar] = wrapper.findAll(".panel-item");
    expect(summary.classes()).not.toContain("active");
    expect(calendar.classes()).toContain("active");
    expect(calendar.attributes("aria-current")).toBe("true");
  });

  it("hides the panel and its toggle when the active tab has no children", () => {
    stubViewport(false);
    const wrapper = mountLayout({ activeTab: "planning" });

    expect(wrapper.find(".workspace-panel").exists()).toBe(false);
    expect(wrapper.find(".panel-toggle").exists()).toBe(false);
    expect(wrapper.get(".workspace-body").classes()).not.toContain("with-panel");
  });

  it("folds the desktop panel into an icon rail and expands it again", async () => {
    stubViewport(false);
    const wrapper = mountLayout({ activeTab: "profile" });
    const toggle = wrapper.get(".panel-footer .panel-toggle");

    expect(toggle.attributes("aria-expanded")).toBe("true");
    expect(toggle.text()).toBe("Collapse sidebar");
    await toggle.trigger("click");

    expect(wrapper.get(".workspace-panel").classes()).toContain("collapsed");
    expect(wrapper.get(".workspace-body").classes()).toContain("panel-collapsed");

    // The rail keeps one entry per child, icon only.
    const railItem = wrapper.get(".panel-item");
    expect(railItem.text()).toBe("");
    expect(railItem.get(".panel-icon").classes()).toContain("fa-chart-pie");
    expect(railItem.attributes("title")).toBe("Overview");

    const expand = wrapper.get(".panel-footer .panel-toggle");
    expect(expand.attributes("aria-expanded")).toBe("false");
    expect(expand.attributes("aria-label")).toBe("Expand sidebar");
    await expand.trigger("click");
    expect(wrapper.get(".workspace-panel").classes()).not.toContain("collapsed");
    expect(wrapper.get(".panel-item").text()).toBe("Overview");
  });

  it("notifies responsive charts when the desktop panel width changes", async () => {
    stubViewport(false);
    const dispatch = vi.spyOn(window, "dispatchEvent");
    const wrapper = mountLayout();

    await wrapper.get(".panel-footer .panel-toggle").trigger("click");

    expect(dispatch.mock.calls.some(([event]) => event.type === "resize")).toBe(true);
  });

  it("emits select for tabs and submenu entries but not for disabled items", async () => {
    stubViewport(false);
    const wrapper = mountLayout();

    await wrapper.findAll(".tab")[0].trigger("click");
    await wrapper.findAll(".panel-item")[0].trigger("click");
    expect(wrapper.emitted("select")).toEqual([["profile"], ["summary"]]);

    const disabledTab = wrapper.findAll(".tab")[2];
    const disabledChild = wrapper.findAll(".panel-item")[1];
    expect(disabledTab.attributes("disabled")).toBeDefined();
    expect(disabledChild.attributes("disabled")).toBeDefined();

    await disabledTab.trigger("click");
    await disabledChild.trigger("click");
    expect(wrapper.emitted("select")).toHaveLength(2);
  });

  it("emits action from the button sitting next to a tab, without selecting it", async () => {
    stubViewport(false);
    const wrapper = mountLayout({
      items: items.map((item) =>
        item.key === "training"
          ? { ...item, action: { icon: "fa-solid fa-rotate", label: "Sync activities" } }
          : item
      ),
    });

    const action = wrapper.get(".tab-action");
    expect(action.attributes("aria-label")).toBe("Sync activities");
    await action.trigger("click");

    expect(wrapper.emitted("action")).toEqual([["training"]]);
    expect(wrapper.emitted("select")).toBeUndefined();
  });

  it("ignores clicks on a disabled tab action", async () => {
    stubViewport(false);
    const wrapper = mountLayout({
      items: items.map((item) =>
        item.key === "training"
          ? {
              ...item,
              action: {
                icon: "fa-solid fa-rotate fa-spin",
                label: "Syncing activities…",
                disabled: true,
              },
            }
          : item
      ),
    });

    await wrapper.get(".tab-action").trigger("click");

    expect(wrapper.emitted("action")).toBeUndefined();
  });

  it("moves tab focus with arrow keys, skipping disabled tabs", async () => {
    stubViewport(false);
    const wrapper = mountLayout();
    const tabs = wrapper.findAll(".tab");

    await tabs[1].trigger("keydown", { key: "ArrowRight" });
    expect(document.activeElement).toBe(tabs[0].element);

    await tabs[0].trigger("keydown", { key: "ArrowLeft" });
    expect(document.activeElement).toBe(tabs[1].element);
  });

  it("exposes the scrollable main pane as scrollElement", () => {
    stubViewport(false);
    const wrapper = mountLayout();

    expect(wrapper.get(".workspace-scroller").attributes("data-simplebar")).toBeDefined();
    expect(wrapper.find(".panel-scroller").attributes("data-simplebar")).toBeDefined();
    expect(wrapper.vm.scrollElement).toBe(
      wrapper.get(".workspace-scroller .simplebar-content-wrapper").element
    );
  });

  it("starts closed on mobile and opens as an overlay drawer", async () => {
    stubViewport(true);
    const wrapper = mountLayout();

    expect(wrapper.find(".workspace-panel").exists()).toBe(false);

    const toggle = wrapper.get(".workspace-bar .panel-toggle");
    expect(toggle.attributes("aria-expanded")).toBe("false");
    await toggle.trigger("click");

    expect(wrapper.get(".workspace-panel").classes()).toContain("drawer");
    expect(wrapper.find('[data-testid="workspace-backdrop"]').exists()).toBe(true);
    expect(wrapper.get(".workspace-body").classes()).not.toContain("with-panel");
  });

  it("dismisses the mobile drawer on Escape, backdrop click and submenu selection", async () => {
    stubViewport(true);
    const wrapper = mountLayout();

    await wrapper.get(".workspace-bar .panel-toggle").trigger("click");
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await nextTick();
    expect(wrapper.find(".workspace-panel").exists()).toBe(false);

    await wrapper.get(".workspace-bar .panel-toggle").trigger("click");
    await wrapper.get('[data-testid="workspace-backdrop"]').trigger("click");
    expect(wrapper.find(".workspace-panel").exists()).toBe(false);

    await wrapper.get(".workspace-bar .panel-toggle").trigger("click");
    await wrapper.findAll(".panel-item")[0].trigger("click");
    expect(wrapper.find(".workspace-panel").exists()).toBe(false);
    expect(wrapper.emitted("select")).toEqual([["summary"]]);
  });

  it("follows viewport changes between desktop and mobile", async () => {
    const changeViewport = stubViewport(false);
    const wrapper = mountLayout();

    expect(wrapper.find(".workspace-panel").exists()).toBe(true);

    await changeViewport(true);
    expect(wrapper.find(".workspace-panel").exists()).toBe(false);

    await changeViewport(false);
    expect(wrapper.get(".workspace-panel").classes()).not.toContain("drawer");
  });
});
