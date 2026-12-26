import { describe, expect, it } from "vitest";
import { rampColors } from "./durability";

describe("durability helpers", () => {
  it("ramps colors from the brand color to dark", () => {
    expect(rampColors("#ff6600", "#0f172a", 3)).toEqual(["#ff6600", "#873f15", "#0f172a"]);
    expect(rampColors("#f60", "#cc5200", 2)).toEqual(["#ff6600", "#cc5200"]);
  });
});
