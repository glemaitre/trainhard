import { effectScope } from "vue";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useRosterPreferences } from "./useRosterPreferences";

const KEY = "trainhard-athletes-roster";

beforeEach(() => localStorage.clear());
afterEach(() => localStorage.clear());

describe("useRosterPreferences", () => {
  it("persists grouping, sorting, and direction", () => {
    const scope = effectScope();
    const preferences = scope.run(() => useRosterPreferences())!;

    preferences.groupBy.value = "none";
    preferences.sortBy.value = "fitness";
    preferences.direction.value = "desc";

    expect(JSON.parse(localStorage.getItem(KEY)!)).toEqual({
      groupBy: "none",
      sortBy: "fitness",
      direction: "desc",
    });
    scope.stop();
  });

  it("restores valid values and falls back when storage is invalid", () => {
    localStorage.setItem(
      KEY,
      JSON.stringify({ groupBy: "none", sortBy: "ftp", direction: "desc" })
    );
    const scope = effectScope();
    const restored = scope.run(() => useRosterPreferences())!;
    expect(restored.groupBy.value).toBe("none");
    expect(restored.sortBy.value).toBe("ftp");
    expect(restored.direction.value).toBe("desc");
    scope.stop();

    localStorage.setItem(KEY, "not-json");
    const fallbackScope = effectScope();
    const fallback = fallbackScope.run(() => useRosterPreferences())!;
    expect(fallback.groupBy.value).toBe("team");
    expect(fallback.sortBy.value).toBe("name");
    expect(fallback.direction.value).toBe("asc");
    fallbackScope.stop();
  });
});
