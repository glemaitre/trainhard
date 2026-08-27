import { DOMWrapper, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import ConfirmDialog from "./ConfirmDialog.vue";

function factory(open = true) {
  return mount(ConfirmDialog, {
    attachTo: document.body,
    props: {
      open,
      title: "Delete workout session",
      message: 'Are you sure you want to delete "Endurance"?',
      confirmText: "Delete",
    },
  });
}

function dialogButton(selector: string) {
  return new DOMWrapper(document.body.querySelector(selector)!);
}

describe("ConfirmDialog", () => {
  afterEach(() => {
    document.body.querySelectorAll(".confirm-dialog").forEach((node) => node.remove());
  });

  it("is hidden until opened", () => {
    factory(false);
    expect(document.body.querySelector('[aria-label="Delete workout session"]')).toBeNull();
  });

  it("confirms, cancels, and closes from the overlay", async () => {
    const wrapper = factory();
    const dialog = document.body.querySelector('[aria-label="Delete workout session"]')!;
    expect(dialog.textContent).toContain('Are you sure you want to delete "Endurance"?');

    await dialogButton(".confirm").trigger("click");
    expect(wrapper.emitted("confirm")).toHaveLength(1);

    await dialogButton(".ghost").trigger("click");
    expect(wrapper.emitted("cancel")).toHaveLength(1);

    await dialogButton(".confirm-dialog").trigger("click");
    expect(wrapper.emitted("cancel")).toHaveLength(2);
  });
});
