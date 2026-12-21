import { describe, expect, it, vi } from "vitest";
import { workspaceCrumbSelects } from "./useBreadcrumb";

const items = [
  { key: "profile", label: "Profile" },
  { key: "power", label: "Power", parentKey: "profile" },
  { key: "power-estimate", label: "Set MAP and FTP", parentKey: "power" },
  { key: "power-history", label: "History", parentKey: "power" },
  { key: "heart-rate", label: "Heart rate", parentKey: "profile" },
  { key: "planning", label: "Planning" },
];

describe("workspaceCrumbSelects", () => {
  it("keeps the tab and its submenu entry when a submenu entry is active", () => {
    const select = vi.fn();
    const { tab, block, entry } = workspaceCrumbSelects(items, "profile", "power", select);

    expect(tab).toMatchObject({ activeKey: "profile", label: "Profile" });
    expect(tab?.options.map((option) => option.key)).toEqual(["profile", "planning"]);
    expect(block).toMatchObject({ activeKey: "power", label: "Power" });
    expect(block?.options.map((option) => option.key)).toEqual(["power", "heart-rate"]);
    expect(entry).toBeUndefined();
  });

  it("adds a segment for a section owned by a submenu entry", () => {
    const select = vi.fn();
    const { block, entry } = workspaceCrumbSelects(items, "profile", "power-history", select);

    expect(block).toMatchObject({ activeKey: "power", label: "Power" });
    expect(entry).toMatchObject({ activeKey: "power-history", label: "History" });
    expect(entry?.options.map((option) => option.key)).toEqual(["power-estimate", "power-history"]);

    entry?.select("power-estimate");
    expect(select).toHaveBeenCalledWith("power-estimate");
  });

  it("drops both lower segments when nothing below the tab is active", () => {
    const { block, entry } = workspaceCrumbSelects(items, "profile", null, vi.fn());

    expect(block).toBeUndefined();
    expect(entry).toBeUndefined();
  });
});
