import { Chart as ChartJS } from "chart.js";
import { readThemeToken } from "./theme";

export function applyChartDefaults(): void {
  // Scale-only defaults leave dataset and legend colors untouched.
  ChartJS.defaults.set("scale", {
    ticks: { color: readThemeToken("--content-secondary") },
    title: { color: readThemeToken("--content-secondary") },
    border: { color: readThemeToken("--content-tertiary") },
    grid: { color: readThemeToken("--data-grid") },
  });
}
