import { enableAutoUnmount, mount } from "@vue/test-utils";
import { defineComponent, nextTick, ref } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useWorkspaceStats } from "../composables/useWorkspaceStats";
import WorkspaceLayout, { type WorkspaceNavItem } from "./WorkspaceLayout.vue";

// Unmount between cases so the panel's debounced resize notification is cleared
// before the environment tears down.
enableAutoUnmount(afterEach);

const items: WorkspaceNavItem[] = [
  { key: "profile", label: "Profile", icon: "fa-solid fa-user" },
  { key: "training", label: "Training" },
  { key: "planning", label: "Planning", disabled: true },
  { key: "summary", label: "Summary", parentKey: "training" },
  { key: "calendar", label: "Calendar", parentKey: "training", disabled: true },
  { key: "overview", label: "Overview", parentKey: "profile", icon: "fa-solid fa-chart-pie" },
  {
    key: "overview-details",
    label: "Details",
    parentKey: "overview",
    icon: "fa-solid fa-list",
  },
];

type Listener = (event: MediaQueryListEvent) => void;

/** Drives the component's `(max-width: 800px)` check and returns a trigger for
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

beforeEach(() => {
  localStorage.clear();
  useWorkspaceStats().statsOpen.value = false;
});

afterEach(() => {
  useWorkspaceStats().statsOpen.value = false;
  localStorage.clear();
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

  it("renders a custom detail control beside the heading", () => {
    stubViewport(false);
    const wrapper = mount(WorkspaceLayout, {
      props: { activeTab: "training", items, heading: "Sweet spot" },
      slots: {
        default: '<p class="content">Body</p>',
        detail: '<button class="date-control">Sun, Aug 23, 2026</button>',
      },
    });

    expect(wrapper.get(".bar-detail .date-control").text()).toBe("Sun, Aug 23, 2026");
  });

  it("shows the active tab children with collapse in the Contents header", () => {
    stubViewport(false);
    const wrapper = mountLayout();

    expect(wrapper.findAll(".panel-item").map((item) => item.text())).toEqual([
      "Summary",
      "Calendar",
    ]);
    expect(wrapper.find(".panel-title").exists()).toBe(false);
    expect(wrapper.get(".workspace-body").classes()).toContain("with-panel");
    expect(wrapper.find(".workspace-bar .panel-toggle").exists()).toBe(false);
    const collapse = wrapper.get(".toc-header .collapse-toggle");
    expect(collapse.attributes("aria-expanded")).toBe("true");
    expect(collapse.attributes("aria-label")).toBe("Collapse sidebar");
    expect(wrapper.get(".panel-card").element.firstElementChild).toBe(
      wrapper.get(".pane.toc").element
    );
    expect(wrapper.find(".workspace-panel").classes()).not.toContain("drawer");
    expect(wrapper.find('[data-testid="workspace-backdrop"]').exists()).toBe(false);
    expect(wrapper.find(".panel-card").exists()).toBe(true);
    expect(wrapper.find(".pane.stats").exists()).toBe(false);
  });

  it("indents the entries belonging to a submenu entry and selects them", async () => {
    stubViewport(false);
    const wrapper = mountLayout({ activeTab: "profile" });

    const [overview, details] = wrapper.findAll(".panel-item");
    expect([overview.text(), details.text()]).toEqual(["Overview", "Details"]);
    expect(overview.classes()).not.toContain("nested");
    expect(details.classes()).toContain("nested");
    expect(overview.find(".panel-icon").exists()).toBe(true);
    expect(details.find(".panel-icon").exists()).toBe(false);

    await details.trigger("click");
    expect(wrapper.emitted("select")).toEqual([["overview-details"]]);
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
    const toggle = wrapper.get(".panel-collapse .panel-toggle");

    expect(toggle.attributes("aria-expanded")).toBe("true");
    expect(toggle.text()).toBe("");
    expect(toggle.attributes("title")).toBe("Collapse sidebar");
    await toggle.trigger("click");

    expect(wrapper.get(".workspace-panel").classes()).toContain("collapsed");
    expect(wrapper.get(".workspace-body").classes()).toContain("panel-collapsed");

    // The rail keeps one entry per child, icon only. Nested h2 entries have
    // no icon, so they drop out of the folded strip.
    const railItem = wrapper.get(".panel-item");
    expect(railItem.text()).toBe("");
    expect(railItem.get(".panel-icon").classes()).toContain("fa-chart-pie");
    expect(railItem.attributes("title")).toBe("Overview");
    expect(wrapper.get(".panel-item.nested").isVisible()).toBe(false);

    const expand = wrapper.get(".panel-collapse .panel-toggle");
    expect(expand.attributes("aria-expanded")).toBe("false");
    expect(expand.attributes("aria-label")).toBe("Expand sidebar");
    await expand.trigger("click");
    expect(wrapper.get(".workspace-panel").classes()).not.toContain("collapsed");
    expect(wrapper.get(".panel-item").text()).toBe("Overview");
  });

  it("toggles the current key-stats content", async () => {
    stubViewport(false);
    const wrapper = mount(WorkspaceLayout, {
      attachTo: document.body,
      props: { activeTab: "profile", items },
      slots: {
        default: '<p class="content">Body</p>',
        "panel-stats": '<p class="glance">MAP 320 W</p>',
      },
    });

    const toggle = wrapper.get(".stats-toggle");
    const content = wrapper.get(".stats-content");
    expect(toggle.attributes("aria-expanded")).toBe("false");
    expect(toggle.attributes("aria-controls")).toBe(content.attributes("id"));
    expect(toggle.get(".stats-chevron").classes()).toContain("fa-chevron-down");
    expect(content.isVisible()).toBe(false);

    await toggle.trigger("click");
    expect(toggle.attributes("aria-expanded")).toBe("true");
    expect(toggle.get(".stats-chevron").classes()).toContain("fa-chevron-down");
    expect(toggle.get(".stats-chevron").classes()).toContain("open");
    expect(content.isVisible()).toBe(true);
    expect(content.get(".glance").text()).toBe("MAP 320 W");

    await toggle.trigger("click");
    expect(toggle.attributes("aria-expanded")).toBe("false");
    expect(toggle.get(".stats-chevron").classes()).not.toContain("open");
    expect(content.isVisible()).toBe(false);
  });

  it("restores the shared key-stats state when the workspace remounts", async () => {
    stubViewport(false);
    const mountStats = () =>
      mount(WorkspaceLayout, {
        attachTo: document.body,
        props: { activeTab: "profile", items },
        slots: {
          default: '<p class="content">Body</p>',
          "panel-stats": '<p class="glance">MAP 320 W</p>',
        },
      });

    const first = mountStats();
    await first.get(".stats-toggle").trigger("click");
    expect(localStorage.getItem("trainhard-workspace-stats-open")).toBe("true");
    first.unmount();

    const second = mountStats();
    expect(second.get(".stats-toggle").attributes("aria-expanded")).toBe("true");
    expect(second.get(".stats-content").isVisible()).toBe(true);
  });

  it("renders the stats pane when slotted and tells it when the rail folds", async () => {
    stubViewport(false);
    const wrapper = mount(WorkspaceLayout, {
      attachTo: document.body,
      props: { activeTab: "profile", items },
      slots: {
        default: '<p class="content">Body</p>',
        "panel-stats": '<p class="glance">{{ params.collapsed }}</p>',
      },
    });

    const stats = wrapper.get(".pane.stats");
    expect(stats.isVisible()).toBe(true);
    expect(stats.get(".glance").text()).toBe("false");

    // The rail renders outside the full-stats transition.
    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");
    expect(wrapper.get(".pane.stats").isVisible()).toBe(true);
    expect(wrapper.find(".pane.stats .stats-content").exists()).toBe(false);
    expect(wrapper.get(".pane.stats .glance").isVisible()).toBe(true);
    expect(wrapper.get(".pane.stats .glance").text()).toBe("true");

    // Unfolding cannot flash the full table while the closed stats leave.
    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");
    expect(wrapper.get(".pane.stats .stats-content").isVisible()).toBe(false);
    expect(wrapper.get(".pane.stats .glance").text()).toBe("false");
  });

  it("titles Contents and Key stats and labels the icon-only collapse control", async () => {
    stubViewport(false);
    const wrapper = mount(WorkspaceLayout, {
      attachTo: document.body,
      props: { activeTab: "profile", items },
      slots: {
        default: '<p class="content">Body</p>',
        "panel-stats": '<p class="glance">MAP 320 W</p>',
      },
    });

    expect(wrapper.get(".pane.toc .pane-title").text()).toBe("Contents");
    expect(wrapper.get(".pane.stats .pane-title").text()).toBe("Key stats");
    const collapse = wrapper.get(".toc-header .collapse-toggle");
    expect(collapse.text()).toBe("");
    expect(collapse.attributes("aria-label")).toBe("Collapse sidebar");

    // The rail keeps icons only, so both titles drop out of the folded strip.
    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");
    expect(wrapper.get(".pane.toc .pane-title").isVisible()).toBe(false);
  });

  it("omits the stats pane when the caller gates the slot off", async () => {
    stubViewport(false);
    const Host = defineComponent({
      components: { WorkspaceLayout },
      setup() {
        const showStats = ref(true);
        return { items, showStats };
      },
      template: `
        <WorkspaceLayout active-tab="profile" :items="items">
          <template v-if="showStats" #panel-stats>
            <p class="glance">MAP 320 W</p>
          </template>
          <p class="content">Body</p>
        </WorkspaceLayout>
      `,
    });
    const host = mount(Host, { attachTo: document.body });

    expect(host.find(".pane.stats").exists()).toBe(true);
    host.vm.showStats = false;
    await nextTick();
    expect(host.find(".pane.stats").exists()).toBe(false);
  });

  it("notifies responsive charts when the desktop panel width changes", async () => {
    stubViewport(false);
    const dispatch = vi.spyOn(window, "dispatchEvent");
    const wrapper = mountLayout();

    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");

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

  it("emits back from a left-bar button without selecting a tab", async () => {
    stubViewport(false);
    const wrapper = mountLayout({
      back: { label: "Back" },
      items: items.filter((item) => item.parentKey != null || item.key === "training"),
    });

    const back = wrapper.get(".bar-back");
    expect(back.text()).toBe("Back");
    expect(back.find(".fa-arrow-left").exists()).toBe(true);
    await back.trigger("click");

    expect(wrapper.emitted("back")).toEqual([[]]);
    expect(wrapper.emitted("select")).toBeUndefined();
  });

  it("renders a heading and detail in the bar, aligned with the content column", () => {
    stubViewport(false);
    const wrapper = mountLayout({
      heading: "Sweet spot",
      headingIcon: "fa-solid fa-person-biking",
      detail: "Thu, Mar 12, 2026, 8:30 AM",
      items: items.filter((item) => item.parentKey === "training"),
    });

    expect(wrapper.get(".bar-heading .bar-title").text()).toBe("Sweet spot");
    expect(wrapper.find(".bar-title .fa-person-biking").exists()).toBe(true);
    expect(wrapper.get(".bar-heading .bar-detail").text()).toBe("Thu, Mar 12, 2026, 8:30 AM");
    expect(wrapper.get(".workspace-bar").classes()).toContain("aligned");
    expect(wrapper.find(".tab").exists()).toBe(false);
  });

  it("keeps the bar unaligned when there is no heading or no panel", () => {
    stubViewport(false);
    const withoutHeading = mountLayout();
    expect(withoutHeading.get(".workspace-bar").classes()).not.toContain("aligned");

    const withoutPanel = mountLayout({
      heading: "Sweet spot",
      items: items.filter((item) => item.parentKey == null),
    });
    expect(withoutPanel.get(".workspace-bar").classes()).not.toContain("aligned");
  });

  it("emits action from the bar button without selecting a tab", async () => {
    stubViewport(false);
    const wrapper = mountLayout({
      action: { icon: "fa-solid fa-rotate", label: "Sync all integrations" },
    });

    const action = wrapper.get(".bar-action");
    expect(action.attributes("aria-label")).toBe("Sync all integrations");
    expect(action.text()).toContain("Sync all integrations");
    expect(wrapper.get(".workspace-bar").element.lastElementChild).toBe(action.element);
    expect(wrapper.find(".tab-slot .bar-action").exists()).toBe(false);
    await action.trigger("click");

    expect(wrapper.emitted("action")).toEqual([[]]);
    expect(wrapper.emitted("select")).toBeUndefined();
  });

  it("ignores clicks on a disabled bar action", async () => {
    stubViewport(false);
    const wrapper = mountLayout({
      action: {
        icon: "fa-solid fa-rotate fa-spin",
        label: "Syncing all integrations…",
        disabled: true,
      },
    });

    await wrapper.get(".bar-action").trigger("click");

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

  it("uses one outer scroller for the left menu and exposes the main scroller", () => {
    stubViewport(false);
    const wrapper = mountLayout();

    expect(wrapper.get(".workspace-scroller").attributes("data-simplebar")).toBeDefined();
    expect(
      wrapper.get(".workspace-panel > .panel-scroller").attributes("data-simplebar")
    ).toBeDefined();
    expect(wrapper.find(".panel-scroller .panel-card").exists()).toBe(true);
    expect(wrapper.find(".pane.toc .panel-scroller").exists()).toBe(false);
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

  it("places an optional View pane above Contents and keeps it on the rail", async () => {
    stubViewport(false);
    const wrapper = mount(WorkspaceLayout, {
      props: { activeTab: "profile", items },
      slots: {
        default: '<p class="content">Body</p>',
        "panel-view": '<button class="view-control">Compact</button>',
      },
    });

    const panes = wrapper.findAll(".panel-card > .pane");
    expect(panes).toHaveLength(2);
    expect(panes[0].classes()).toContain("panel-view");
    expect(panes[1].classes()).toContain("toc");
    expect(panes[0].get(".pane-title").text()).toBe("View");
    expect(panes[1].find(".panel-collapse .panel-toggle").exists()).toBe(true);

    await wrapper.get(".panel-collapse .panel-toggle").trigger("click");
    expect(wrapper.get(".view-control").isVisible()).toBe(true);
    expect(wrapper.find(".panel-view .pane-title").exists()).toBe(false);
  });

  it("keeps curve toggles labelled on the rail and open in the mobile drawer", async () => {
    const toggleItems: WorkspaceNavItem[] = [
      { key: "training", label: "Training" },
      {
        key: "curves",
        label: "Ride curves",
        icon: "fa-solid fa-chart-line",
        parentKey: "training",
        expanded: true,
      },
      {
        key: "curve-power",
        label: "Power",
        icon: "fa-solid fa-bolt",
        parentKey: "curves",
        toggle: true,
        pressed: true,
      },
    ];
    stubViewport(false);
    const desktop = mountLayout({ items: toggleItems });
    await desktop.get(".panel-collapse .panel-toggle").trigger("click");
    const railToggle = desktop.get(".panel-item.toggle");
    expect(railToggle.isVisible()).toBe(true);
    expect(railToggle.attributes("aria-label")).toBe("Power");
    expect(railToggle.attributes("aria-pressed")).toBe("true");
    expect(railToggle.attributes("title")).toBe("Hide Power");
    await desktop.setProps({
      items: toggleItems.map((item) =>
        item.key === "curve-power" ? { ...item, pressed: false } : item
      ),
    });
    expect(railToggle.attributes("aria-label")).toBe("Power");
    expect(railToggle.attributes("aria-pressed")).toBe("false");
    expect(railToggle.attributes("title")).toBe("Show Power");
    desktop.unmount();

    stubViewport(true);
    const mobile = mountLayout({ items: toggleItems });
    await mobile.get(".workspace-bar .panel-toggle").trigger("click");
    const drawerToggle = mobile.get(".panel-item.toggle");
    await drawerToggle.trigger("click");
    expect(mobile.emitted("select")).toEqual([["curve-power"]]);
    expect(mobile.find(".workspace-panel.drawer").exists()).toBe(true);

    await mobile.setProps({
      items: toggleItems.map((item) =>
        item.key === "curve-power" ? { ...item, pressed: false } : item
      ),
    });
    expect(drawerToggle.attributes("aria-pressed")).toBe("false");
    expect(drawerToggle.classes()).toContain("off");
    expect(drawerToggle.get(".toggle-state").classes()).toContain("fa-eye-slash");
    expect(mobile.find(".workspace-panel.drawer").exists()).toBe(true);
  });

  it("renders icon-only trailing tabs with accessible label and right alignment class", () => {
    stubViewport(false);
    const wrapper = mountLayout({
      activeTab: "profile",
      items: [
        { key: "profile", label: "Profile", icon: "fa-solid fa-user" },
        { key: "performance", label: "Performance", icon: "fa-solid fa-gauge-high" },
        {
          key: "settings",
          label: "Settings",
          icon: "fa-solid fa-gear",
          iconOnly: true,
          trailing: true,
        },
      ],
    });

    const slots = wrapper.findAll(".tab-slot");
    expect(slots[2].classes()).toContain("trailing");
    const settingsTab = slots[2].get(".tab");
    expect(settingsTab.classes()).toContain("icon-only");
    expect(settingsTab.text()).toBe("");
    expect(settingsTab.attributes("aria-label")).toBe("Settings");
    expect(settingsTab.attributes("title")).toBe("Settings");
    expect(settingsTab.find(".fa-gear").exists()).toBe(true);
  });
});
