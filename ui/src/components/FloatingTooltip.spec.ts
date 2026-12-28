import { mount } from "@vue/test-utils";
import { h } from "vue";
import { afterEach, describe, expect, it } from "vitest";
import FloatingTooltip from "./FloatingTooltip.vue";

afterEach(() => {
  document.body
    .querySelectorAll(".floating-tooltip-content")
    .forEach((element) => element.remove());
});

describe("FloatingTooltip", () => {
  it("teleports plain text while the reference is hovered", async () => {
    const wrapper = mount(FloatingTooltip, {
      props: { text: "Helpful text" },
      slots: {
        default: ({ tooltipId }: { tooltipId: string }) =>
          h("button", { "aria-describedby": tooltipId }, "Help"),
      },
    });

    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
    await wrapper.get(".floating-tooltip").trigger("mouseenter");

    const tooltip = document.body.querySelector<HTMLElement>('[role="tooltip"]');
    expect(tooltip?.textContent).toBe("Helpful text");
    expect(wrapper.get("button").attributes("aria-describedby")).toBe(tooltip?.id);

    await wrapper.get(".floating-tooltip").trigger("mouseleave");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
  });

  it("shows rich content while its reference contains focus", async () => {
    const wrapper = mount(FloatingTooltip, {
      slots: {
        default: '<button type="button">Details</button>',
        tooltipContent: '<strong class="rich-help">Rich help</strong>',
      },
      attachTo: document.body,
    });

    await wrapper.get("button").trigger("focusin");
    expect(document.body.querySelector(".rich-help")?.textContent).toBe("Rich help");

    await wrapper.get("button").trigger("focusout");
    expect(document.body.querySelector(".rich-help")).toBeNull();
    wrapper.unmount();
  });

  it("stays hidden when disabled", async () => {
    const wrapper = mount(FloatingTooltip, {
      props: { text: "Hidden", enabled: false },
      slots: { default: "<span>Reference</span>" },
    });

    await wrapper.get(".floating-tooltip").trigger("mouseenter");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
  });

  it("does not retain clicked state while disabled", async () => {
    const wrapper = mount(FloatingTooltip, {
      props: { text: "Help", enabled: false },
      slots: { default: "<button>Help</button>" },
    });
    const reference = wrapper.get(".floating-tooltip");

    await reference.trigger("click");
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();

    await wrapper.setProps({ enabled: true });
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();

    await reference.trigger("click");
    expect(document.body.querySelector('[role="tooltip"]')).not.toBeNull();

    await wrapper.setProps({ enabled: false });
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();

    await wrapper.setProps({ enabled: true });
    expect(document.body.querySelector('[role="tooltip"]')).toBeNull();
  });
});
