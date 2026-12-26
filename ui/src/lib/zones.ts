import type { ZoneGroup, ZoneRow } from "./api";
import { hasPositiveWeight, scalePower } from "./format";

/** Pick the default group (`workoutTypeId 0`) or the first entry — mirrors TrainingPeaks UI. */
export function defaultGroup(groups: ZoneGroup[] | null | undefined): ZoneGroup | null {
  if (!groups || groups.length === 0) return null;
  const def = groups.find((g) => (g.workoutTypeId ?? 0) === 0);
  return def ?? groups[0];
}

export function sortedZoneRows(zones: ZoneRow[] | null | undefined): ZoneRow[] {
  if (!zones?.length) return [];
  return [...zones].sort((a, b) => a.minimum - b.minimum);
}

/** Bounds are fractions of the anchor power. Lower=null → "<upper", upper=null → ">lower". */
export interface ZoneSpec {
  key: string;
  pctLabel: string;
  lower: number | null;
  upper: number | null;
}

export interface PowerZoneRow {
  label: string;
  coggan: ZoneSpec;
  grappe: ZoneSpec & { frenchName: string; englishName: string };
}

export type ZoneSystem = "coggan" | "grappe";
export type ZoneDisplay = "none" | ZoneSystem;

export const MAP_FROM_FTP_RATIO = 0.79;

export const POWER_ZONE_ROWS: PowerZoneRow[] = [
  {
    label: "Recovery",
    coggan: { key: "Z1", pctLabel: "<55%", lower: null, upper: 0.55 },
    grappe: {
      key: "I1",
      pctLabel: "<50%",
      lower: null,
      upper: 0.5,
      frenchName: "Récupération",
      englishName: "Recovery",
    },
  },
  {
    label: "Endurance",
    coggan: { key: "Z2", pctLabel: "56–75%", lower: 0.56, upper: 0.75 },
    grappe: {
      key: "I2",
      pctLabel: "50–65%",
      lower: 0.5,
      upper: 0.65,
      frenchName: "Endurance fondamentale",
      englishName: "Fundamental Endurance",
    },
  },
  {
    label: "Tempo",
    coggan: { key: "Z3", pctLabel: "76–90%", lower: 0.76, upper: 0.9 },
    grappe: {
      key: "I3",
      pctLabel: "65–75%",
      lower: 0.65,
      upper: 0.75,
      frenchName: "Intensité soutenue",
      englishName: "Tempo",
    },
  },
  {
    label: "Threshold",
    coggan: { key: "Z4", pctLabel: "91–105%", lower: 0.91, upper: 1.05 },
    grappe: {
      key: "I4",
      pctLabel: "75–85%",
      lower: 0.75,
      upper: 0.85,
      frenchName: "Intensité critique",
      englishName: "Threshold",
    },
  },
  {
    label: "VO₂max",
    coggan: { key: "Z5", pctLabel: "106–120%", lower: 1.06, upper: 1.2 },
    grappe: {
      key: "I5",
      pctLabel: "85–100%",
      lower: 0.85,
      upper: 1.0,
      frenchName: "Intensité sure-critique",
      englishName: "PMA / VO₂max",
    },
  },
  {
    label: "Anaerobic",
    coggan: { key: "Z6", pctLabel: "121–150%", lower: 1.21, upper: 1.5 },
    grappe: {
      key: "I6",
      pctLabel: "100–180%",
      lower: 1.0,
      upper: 1.8,
      frenchName: "Capacité anaérobie",
      englishName: "Anaerobic Lactic",
    },
  },
  {
    label: "Sprint",
    coggan: { key: "Z7", pctLabel: "Max", lower: 1.5, upper: null },
    grappe: {
      key: "I7",
      pctLabel: ">180%",
      lower: 1.8,
      upper: null,
      frenchName: "Puissance maximale",
      englishName: "Sprint",
    },
  },
];

export interface HrZoneRow {
  key: string;
  label: string;
  frenchName: string;
  englishName: string;
  // null for either bound means open-ended (<upper or >lower). Both null
  // means "not significant" — HR can't track these efforts (I6, I7).
  lower: number | null;
  upper: number | null;
  significant: boolean;
  sensation: string;
}

/** Grappe ESIE heart-rate zones, as fractions of HRmax. */
export const HR_ZONE_ROWS: HrZoneRow[] = [
  {
    key: "I1",
    label: "Recovery",
    frenchName: "Intensité légère",
    englishName: "Light / Recovery",
    lower: null,
    upper: 0.75,
    significant: true,
    sensation: "Relaxed, easy conversation",
  },
  {
    key: "I2",
    label: "Endurance",
    frenchName: "Intensité moyenne",
    englishName: "Fundamental Endurance",
    lower: 0.75,
    upper: 0.85,
    significant: true,
    sensation: "Exhaustion after 3–4 h, easy conversation",
  },
  {
    key: "I3",
    label: "Tempo",
    frenchName: "Intensité soutenue",
    englishName: "Tempo",
    lower: 0.85,
    upper: 0.92,
    significant: true,
    sensation: "Progressive muscle pain, difficult conversation",
  },
  {
    key: "I4",
    label: "Threshold",
    frenchName: "Intensité seuil",
    englishName: "Threshold",
    lower: 0.92,
    upper: 0.96,
    significant: true,
    sensation: "Difficult conversation, exhaustion after 20 min",
  },
  {
    key: "I5",
    label: "VO₂max",
    frenchName: "Intensité sure-critique",
    englishName: "VO₂max",
    lower: 0.96,
    upper: 1.0,
    significant: true,
    sensation: "Conversation impossible, exhaustion after 5 min",
  },
  {
    key: "I6",
    label: "Anaerobic",
    frenchName: "Intensité sous-maximale",
    englishName: "Anaerobic",
    lower: null,
    upper: null,
    significant: false,
    sensation: "Extreme suffering, maximal muscle pain",
  },
  {
    key: "I7",
    label: "Sprint",
    frenchName: "Intensité maximale",
    englishName: "Sprint",
    lower: null,
    upper: null,
    significant: false,
    sensation: "Feeling of apnea",
  },
];

/** Theme tokens for Coggan/Grappe bands, ordered Z1–Z7 / I1–I7. */
export const ZONE_COLOR_TOKENS = [
  "--data-slate",
  "--data-endurance",
  "--data-sky",
  "--data-brand",
  "--data-vo2max",
  "--data-negative",
  "--data-sprint",
] as const;

export function zoneSpec(row: PowerZoneRow, system: ZoneSystem): ZoneSpec {
  return system === "coggan" ? row.coggan : row.grappe;
}

export function zoneWattBounds(
  spec: ZoneSpec,
  anchor: number
): { min: number | null; max: number | null } {
  return {
    min: spec.lower == null ? null : spec.lower * anchor,
    max: spec.upper == null ? null : spec.upper * anchor,
  };
}

export function fmtZonePower(
  spec: ZoneSpec,
  anchor: number,
  perKg = false,
  weightKg: number | null = null
): string {
  const scaledPerKg = perKg && hasPositiveWeight(weightKg);
  const bounds = zoneWattBounds(spec, anchor);
  const min = bounds.min == null ? null : scalePower(bounds.min, perKg, weightKg);
  const max = bounds.max == null ? null : scalePower(bounds.max, perKg, weightKg);
  const unit = scaledPerKg ? "W/kg" : "W";
  const format = (value: number) => (scaledPerKg ? value.toFixed(2) : String(Math.round(value)));

  if (min === null && max !== null) return `<${format(max)} ${unit}`;
  if (max === null && min !== null) return `>${format(min)} ${unit}`;
  if (min !== null && max !== null) return `${format(min)}–${format(max)} ${unit}`;
  return "";
}

/** Absolute Grappe ESIE power zones for a date-effective MAP value. */
export function powerZoneRowsFromMap(map: number | null): ZoneRow[] {
  if (map == null || !Number.isFinite(map) || map <= 0) return [];
  return POWER_ZONE_ROWS.map((row) => ({
    minimum: Math.round((row.grappe.lower ?? 0) * map),
    maximum: row.grappe.upper == null ? 0 : Math.round(row.grappe.upper * map),
    label: row.grappe.englishName,
  }));
}

/** Absolute significant Grappe ESIE heart-rate zones for a date-effective HRmax. */
export function heartRateZoneRowsFromMax(hrMax: number | null): ZoneRow[] {
  if (hrMax == null || !Number.isFinite(hrMax) || hrMax <= 0) return [];
  return HR_ZONE_ROWS.filter((row) => row.significant).map((row) => ({
    minimum: Math.round((row.lower ?? 0) * hrMax),
    maximum: row.upper == null ? 0 : Math.round(row.upper * hrMax),
    label: row.englishName,
  }));
}
