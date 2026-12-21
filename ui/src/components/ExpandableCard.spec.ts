import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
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

  it("lets the title slot replace the title text", () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Ride", icon: "fa-solid fa-bicycle" },
      slots: { title: '<input aria-label="Title" value="Ride" />' },
    });

    expect(wrapper.find('.title-text [aria-label="Title"]').exists()).toBe(true);
    expect(wrapper.get(".title-text").text()).not.toContain("Ride");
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
    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("false");
    await wrapper.get(".more").trigger("click");
    expect(wrapper.text()).toContain("More");
    expect(wrapper.get(".more .text").text()).toBe("See less");
    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("true");
    expect(wrapper.emitted("expanded")).toEqual([[true]]);

    await wrapper.get(".more").trigger("click");
    expect(wrapper.get(".more .text").text()).toBe("See more");
    expect(wrapper.get(".more").attributes("aria-expanded")).toBe("false");
    expect(wrapper.emitted("expanded")).toEqual([[true], [false]]);
  });

  it("leaves resizing to the plot it wraps", () => {
    const wrapper = mount(ExpandableCard, {
      props: { title: "Plot", icon: "fa-solid fa-chart-line" },
      slots: { default: "<p>Chart</p>", expandableContent: "<p>More</p>" },
    });

    expect(wrapper.find(".resize-handle").exists()).toBe(false);
    expect(wrapper.get(".pane").attributes("style")).toBeUndefined();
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
