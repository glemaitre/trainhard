import type { ZoneGroup, ZoneRow } from "./api";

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
      englishName: "Threshold (SV2)",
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

export function fmtZoneWatts(spec: ZoneSpec, anchor: number): string {
  if (spec.lower === null && spec.upper !== null) {
    return `<${Math.round(spec.upper * anchor)} W`;
  }
  if (spec.upper === null && spec.lower !== null) {
    return `>${Math.round(spec.lower * anchor)} W`;
  }
  if (spec.lower !== null && spec.upper !== null) {
    return `${Math.round(spec.lower * anchor)}–${Math.round(spec.upper * anchor)} W`;
  }
  return "";
}
