import { describe, expect, it } from "vitest";
import { router } from "./router";

describe("workspace routes", () => {
  it("uses the fixed workspace shell for athlete, workout, and the components library", () => {
    expect(router.resolve("/athletes/athlete-1").meta.workspace).toBe(true);
    expect(router.resolve("/workouts/42").meta.workspace).toBe(true);
    expect(router.resolve("/athletes/athlete-1/planned-workouts/9").name).toBe("planned-session");
    expect(router.resolve("/athletes/athlete-1/planned-workouts/9").meta.workspace).toBe(true);
    expect(router.resolve("/components").name).toBe("components");
    expect(router.resolve("/components").meta.workspace).toBe(true);
    expect(router.resolve("/athletes").meta.workspace).toBeUndefined();
    expect(router.resolve("/").meta.workspace).toBeUndefined();
  });
});
