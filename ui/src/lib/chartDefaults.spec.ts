import { Chart as ChartJS } from "chart.js";
import { afterEach, describe, expect, it } from "vitest";
import { applyChartDefaults } from "./chartDefaults";

const scale = ChartJS.defaults.get("scale");
const original = {
  ticks: scale.ticks.color,
  title: scale.title.color,
  border: scale.border.color,
  grid: scale.grid.color,
};
const tokens = ["--content-secondary", "--content-tertiary", "--data-grid"];

afterEach(() => {
  scale.ticks.color = original.ticks;
  scale.title.color = original.title;
  scale.border.color = original.border;
  scale.grid.color = original.grid;
  for (const token of tokens) document.documentElement.style.removeProperty(token);
});

describe("chart defaults", () => {
  it("applies theme colors to ticks, titles, axis borders, and grids", () => {
    document.documentElement.style.setProperty("--content-secondary", "rgb(1 2 3)");
    document.documentElement.style.setProperty("--content-tertiary", "rgb(4 5 6)");
    document.documentElement.style.setProperty("--data-grid", "rgb(7 8 9)");

    applyChartDefaults();

    expect(scale).toMatchObject({
      ticks: { color: "rgb(1 2 3)" },
      title: { color: "rgb(1 2 3)" },
      border: { color: "rgb(4 5 6)" },
      grid: { color: "rgb(7 8 9)" },
    });
  });
});
