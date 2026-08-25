import type { TemplateGroup } from "./api";

export const TEMPLATE_GROUPS: Array<{ value: TemplateGroup; label: string }> = [
  { value: "endurance", label: "Endurance" },
  { value: "sprint", label: "Sprint" },
  { value: "power_interval", label: "Power interval" },
  { value: "cadence_force", label: "Cadence / Force" },
];

export function templateGroupLabel(group: TemplateGroup | null | undefined): string | null {
  return TEMPLATE_GROUPS.find((item) => item.value === group)?.label ?? null;
}

export function templateGroupColor(group: TemplateGroup | null | undefined): string | null {
  return group ? ["var(", "--workout-group-", group.replace("_", "-"), ")"].join("") : null;
}
