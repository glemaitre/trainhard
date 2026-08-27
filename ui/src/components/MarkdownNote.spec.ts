import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import MarkdownNote from "./MarkdownNote.vue";

describe("MarkdownNote", () => {
  it("renders bold and lists in read mode", () => {
    const wrapper = mount(MarkdownNote, {
      props: { modelValue: "**Hold** the last interval\n\n- easy\n- hard" },
    });

    expect(wrapper.get(".prose").html()).toContain("<strong>Hold</strong>");
    expect(wrapper.get(".prose").html()).toContain("<li>");
    expect(wrapper.find("textarea").exists()).toBe(false);
  });

  it("wraps the selection in bold from the toolbar", async () => {
    const wrapper = mount(MarkdownNote, {
      props: {
        modelValue: "steady",
        editing: true,
        "onUpdate:modelValue": (value: string) => wrapper.setProps({ modelValue: value }),
      },
    });
    const textarea = wrapper.get("textarea").element as HTMLTextAreaElement;
    textarea.setSelectionRange(0, 6);

    await wrapper.get('[aria-label="Bold"]').trigger("click");

    expect(wrapper.props("modelValue")).toBe("**steady**");
  });

  it("inserts a markdown link from a prompted URL", async () => {
    vi.stubGlobal("prompt", () => "https://example.com");
    const wrapper = mount(MarkdownNote, {
      props: {
        modelValue: "",
        editing: true,
        "onUpdate:modelValue": (value: string) => wrapper.setProps({ modelValue: value }),
      },
    });

    await wrapper.get('[aria-label="Link"]').trigger("click");

    expect(wrapper.props("modelValue")).toBe("[link](https://example.com)");
    vi.unstubAllGlobals();
  });
});
