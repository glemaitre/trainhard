import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RecoveryBattery from "./RecoveryBattery.vue";

describe("RecoveryBattery", () => {
  it("shows a red mark and no fill when recharge is unavailable", () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 0 } });
    const battery = wrapper.get(".battery");
    expect(battery.attributes("aria-label")).toBe("Nightly Recharge: unavailable");
    expect(battery.classes()).toContain("missing");
    expect(wrapper.find(".fill").exists()).toBe(false);
    expect(wrapper.get(".mark").text()).toBe("!");
  });

  it("fills one sixth and labels a very poor night", () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 1 } });
    const battery = wrapper.get(".battery");
    expect(battery.attributes("aria-label")).toBe("Nightly Recharge: very poor (1 of 6)");
    expect(battery.classes()).toContain("low");
    expect(wrapper.get(".fill").attributes("style")).toContain("16.666");
  });

  it("uses orange for OK nights", () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 4 } });
    expect(wrapper.get(".battery").classes()).toContain("mid");
    expect(wrapper.get(".fill").attributes("style")).toContain("66.666");
  });

  it("fills completely and labels a very good night", () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 6 } });
    const battery = wrapper.get(".battery");
    expect(battery.attributes("aria-label")).toBe("Nightly Recharge: very good (6 of 6)");
    expect(battery.classes()).toContain("high");
    expect(wrapper.get(".fill").attributes("style")).toContain("100%");
  });

  it("explains the score in a tooltip on hover", async () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 3 } });

    await wrapper.get(".floating-tooltip").trigger("mouseenter");

    const tooltip = document.body.querySelector('[role="tooltip"]');
    expect(tooltip?.textContent).toBe("Nightly Recharge: compromised (3 of 6)");
    expect(wrapper.get(".battery").attributes("aria-describedby")).toBe(tooltip?.id);
  });

  it("uses a help cursor when it is only a tooltip", () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 4 } });
    expect(wrapper.get(".battery").classes()).not.toContain("clickable");
  });

  it("emits open when clicked", async () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 4, clickable: true } });
    expect(wrapper.get(".battery").classes()).toContain("clickable");

    await wrapper.get(".battery").trigger("click");

    expect(wrapper.emitted("open")).toHaveLength(1);
  });

  it("does not emit open when it is not clickable", async () => {
    const wrapper = mount(RecoveryBattery, { props: { status: 4 } });

    await wrapper.get(".battery").trigger("click");

    expect(wrapper.emitted("open")).toBeUndefined();
  });
});
