import type { TemplateGroup } from "./api";

export const TEMPLATE_GROUPS: Array<{ value: TemplateGroup; label: string }> = [
  { value: "endurance", label: "Endurance" },
  { value: "power_interval", label: "Power interval" },
  { value: "cadence_force", label: "Cadence / Force" },
  { value: "sprint", label: "Sprint" },
];

export function templateGroupLabel(group: TemplateGroup | null | undefined): string | null {
  return TEMPLATE_GROUPS.find((item) => item.value === group)?.label ?? null;
}

export function templateGroupColor(group: TemplateGroup | null | undefined): string | null {
  return group ? ["var(", "--workout-group-", group.replace("_", "-"), ")"].join("") : null;
}

const CATALOG_FAMILY_PREFIXES = [
  "recovery",
  "base",
  "critical",
  "supra",
  "rhythm",
  "anaerobic",
  "maximal",
  "lactate",
] as const;

export function catalogFamilyRank(name: string): number {
  const lowered = name.toLowerCase();
  const index = CATALOG_FAMILY_PREFIXES.findIndex((prefix) => lowered.startsWith(prefix));
  return index === -1 ? CATALOG_FAMILY_PREFIXES.length : index;
}

export function compareCatalogTemplates(
  left: { name: string; group: TemplateGroup; default_duration_s: number | null; tss: number },
  right: { name: string; group: TemplateGroup; default_duration_s: number | null; tss: number }
): number {
  const groupOrder = new Map(TEMPLATE_GROUPS.map((group, index) => [group.value, index]));
  return (
    (groupOrder.get(left.group) ?? TEMPLATE_GROUPS.length) -
      (groupOrder.get(right.group) ?? TEMPLATE_GROUPS.length) ||
    catalogFamilyRank(left.name) - catalogFamilyRank(right.name) ||
    (left.default_duration_s ?? 0) - (right.default_duration_s ?? 0) ||
    left.tss - right.tss ||
    left.name.localeCompare(right.name)
  );
}
