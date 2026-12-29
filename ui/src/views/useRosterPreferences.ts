import { ref, watch } from "vue";

export type RosterGroupBy = "team" | "none";
export type RosterSortBy = "name" | "lastRide" | "form" | "fitness" | "ftp";
export type RosterSortDirection = "asc" | "desc";

const STORAGE_KEY = "trainhard-athletes-roster";
const GROUP_VALUES: RosterGroupBy[] = ["team", "none"];
const SORT_VALUES: RosterSortBy[] = ["name", "lastRide", "form", "fitness", "ftp"];

function savedPreferences(): Partial<{
  groupBy: RosterGroupBy;
  sortBy: RosterSortBy;
  direction: RosterSortDirection;
}> {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") as Record<string, unknown>;
    return {
      groupBy: GROUP_VALUES.includes(value.groupBy as RosterGroupBy)
        ? (value.groupBy as RosterGroupBy)
        : undefined,
      sortBy: SORT_VALUES.includes(value.sortBy as RosterSortBy)
        ? (value.sortBy as RosterSortBy)
        : undefined,
      direction:
        value.direction === "asc" || value.direction === "desc" ? value.direction : undefined,
    };
  } catch {
    return {};
  }
}

export function useRosterPreferences() {
  const saved = savedPreferences();
  const groupBy = ref<RosterGroupBy>(saved.groupBy ?? "team");
  const sortBy = ref<RosterSortBy>(saved.sortBy ?? "name");
  const direction = ref<RosterSortDirection>(saved.direction ?? "asc");

  watch(
    [groupBy, sortBy, direction],
    () => {
      try {
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({
            groupBy: groupBy.value,
            sortBy: sortBy.value,
            direction: direction.value,
          })
        );
      } catch {
        // The roster still works when storage is unavailable.
      }
    },
    { flush: "sync" }
  );

  return { groupBy, sortBy, direction };
}
