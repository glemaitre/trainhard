import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import MenuSelect from "./MenuSelect.vue";

describe("MenuSelect", () => {
  it("shows the selected label and emits a new value from the menu", async () => {
    const wrapper = mount(MenuSelect, {
      props: {
        label: "Window",
        modelValue: "3m",
        options: [
          { value: "3m", label: "Last 3 months" },
          { value: "6m", label: "Last 6 months" },
        ],
      },
    });

    expect(wrapper.get(".caption").text()).toBe("Window");
    expect(wrapper.get("[data-dropdown-trigger]").text()).toContain("Last 3 months");

    await wrapper.get("[data-dropdown-trigger]").trigger("click");
    await wrapper.findAll('[role="menuitem"]')[1].trigger("click");

    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual(["6m"]);
    expect(wrapper.get("[data-dropdown-trigger]").attributes("aria-expanded")).toBe("false");
    expect(wrapper.find('[role="menu"]').exists()).toBe(false);
  });
});
