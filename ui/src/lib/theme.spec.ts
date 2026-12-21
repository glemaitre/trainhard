import { describe, expect, it } from "vitest";
import themeCss from "../styles/_theme.css?inline";
import { readThemeNumber, readThemeToken } from "./theme";

const sourceFiles = import.meta.glob("../**/*.{css,ts,vue}", {
  eager: true,
  import: "default",
  query: "?raw",
}) as Record<string, string>;

describe("theme tokens", () => {
  it("reads string and numeric custom properties", () => {
    document.documentElement.style.setProperty("--test-color", "rgb(1 2 3)");
    document.documentElement.style.setProperty("--test-number", "12");

    expect(readThemeToken("--test-color")).toBe("rgb(1 2 3)");
    expect(readThemeNumber("--test-number")).toBe(12);
  });

  it("keeps raw visual values and primitive tokens out of consumers", () => {
    const violations: string[] = [];
    const rawColor = /#[\da-f]{3,8}\b|rgba?\s*\(/i;
    const literalTypography =
      /(?:font-size|font-weight|line-height|letter-spacing)\s*:\s*-?\d|font-family\s*:\s*['"]/;
    const literalChartFont = /font\s*:\s*\{[^}]*\b(?:size|weight)\s*:\s*\d/;
    const primitiveToken = /var\(--palette-/;
    const legacyToken =
      /var\(--(?:brand-(?:50|100|200|300|400|500|primary|primary-hover|accent|gradient)|bg-|text-(?:primary|secondary|tertiary|muted)|status-|card-(?:bg|border|shadow)|chart-(?:grid|track))/;

    for (const [path, source] of Object.entries(sourceFiles)) {
      if (path.endsWith(".spec.ts") || path.endsWith("_theme.css")) continue;
      if (
        rawColor.test(source) ||
        literalTypography.test(source) ||
        literalChartFont.test(source) ||
        primitiveToken.test(source) ||
        legacyToken.test(source)
      ) {
        violations.push(path);
      }
    }

    expect(violations).toEqual([]);
  });

  it("defines every statically referenced token", () => {
    expect(themeCss).toContain(":root");
    const definitions = new Set(
      Array.from(themeCss.matchAll(/(--[\w-]+)\s*:/g), (match) => match[1])
    );
    const missing = new Set<string>();

    for (const source of Object.values(sourceFiles)) {
      for (const match of source.matchAll(
        /(?:var|readThemeToken|readThemeNumber)\(\s*['"`]?(--[\w-]+)/g
      )) {
        if (!definitions.has(match[1]) && !match[1].startsWith("--test-")) {
          missing.add(match[1]);
        }
      }
    }

    expect([...missing].sort()).toEqual([]);
  });
});
