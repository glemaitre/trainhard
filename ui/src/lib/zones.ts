import type {
  AthleteDetail,
  EffectiveThresholds,
  HrZoneReference,
  PowerZoneReference,
  ZoneGroup,
  ZoneRow,
} from "./api";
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

export type ZoneSystem = "coggan" | "esie" | "grappe";
export type ZoneDisplay = "none" | ZoneSystem;
export type PowerZoneDisplay = ZoneDisplay | PowerZoneReference;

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

/** ESIE heart-rate zones, as fractions of HRmax. */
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

/** Theme tokens for Coggan/ESIE bands, ordered Z1–Z7 / I1–I7. */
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
  const bounds = zoneWattBounds(spec, anchor);
  return formatPowerBounds(bounds.min, bounds.max, perKg, weightKg);
}

/** Absolute ESIE power zones for a date-effective MAP value. */
export function powerZoneRowsFromMap(map: number | null): ZoneRow[] {
  if (map == null || !Number.isFinite(map) || map <= 0) return [];
  return POWER_ZONE_ROWS.map((row) => ({
    minimum: Math.round((row.grappe.lower ?? 0) * map),
    maximum: row.grappe.upper == null ? 0 : Math.round(row.grappe.upper * map),
    label: row.grappe.englishName,
  }));
}

/** Absolute significant ESIE heart-rate zones for a date-effective HRmax. */
export function heartRateZoneRowsFromMax(hrMax: number | null): ZoneRow[] {
  if (hrMax == null || !Number.isFinite(hrMax) || hrMax <= 0) return [];
  return HR_ZONE_ROWS.filter((row) => row.significant).map((row) => ({
    minimum: Math.round((row.lower ?? 0) * hrMax),
    maximum: row.upper == null ? 0 : Math.round(row.upper * hrMax),
    label: row.englishName,
  }));
}

export const POWER_ZONE_REFERENCE_LABELS: Record<PowerZoneReference, string> = {
  coggan: "Coggan (FTP)",
  esie: "ESIE (MAP)",
  lactate: "Lactate (LT1/LT2)",
  ventilatory: "Ventilatory (VT1/VT2)",
};

export const HR_ZONE_REFERENCE_LABELS: Record<HrZoneReference, string> = {
  esie: "ESIE (%HRmax)",
  coggan: "Coggan (%LTHR)",
  lactate: "Lactate (LT1/LT2)",
  ventilatory: "Ventilatory (VT1/VT2)",
};

export function normalizePowerZoneReference(ref: string | null | undefined): PowerZoneReference {
  switch (ref) {
    case "coggan":
    case "lactate":
    case "ventilatory":
      return ref;
    case "esie":
    case "grappe":
    default:
      return "esie";
  }
}

export function normalizeHrZoneReference(ref: string | null | undefined): HrZoneReference {
  switch (ref) {
    case "coggan":
    case "lactate":
    case "ventilatory":
      return ref;
    case "esie":
    case "grappe":
    default:
      return "esie";
  }
}

export interface PowerZoneAnchors {
  ftp?: number | null;
  map?: number | null;
  lt1?: number | null;
  lt2?: number | null;
  vt1?: number | null;
  vt2?: number | null;
}

export interface HrZoneAnchors {
  hrMax?: number | null;
  lthr?: number | null;
  lt1Hr?: number | null;
  lt2Hr?: number | null;
  vt1Hr?: number | null;
  vt2Hr?: number | null;
}

export function powerAnchorsFromAthlete(
  athlete: AthleteDetail | null | undefined
): PowerZoneAnchors {
  return {
    ftp: athlete?.ftp_watts ?? null,
    map: athlete?.map_watts ?? null,
    lt1: athlete?.lt1_watts ?? null,
    lt2: athlete?.lt2_watts ?? null,
    vt1: athlete?.vt1_watts ?? null,
    vt2: athlete?.vt2_watts ?? null,
  };
}

export function powerAnchorsFromEffective(
  eff: EffectiveThresholds | null | undefined
): PowerZoneAnchors {
  return {
    ftp: eff?.ftp?.value ?? null,
    map: eff?.map?.value ?? null,
    lt1: eff?.lt1_watts?.value ?? null,
    lt2: eff?.lt2_watts?.value ?? null,
    vt1: eff?.vt1_watts?.value ?? null,
    vt2: eff?.vt2_watts?.value ?? null,
  };
}

export function hrAnchorsFromAthlete(athlete: AthleteDetail | null | undefined): HrZoneAnchors {
  return {
    hrMax: athlete?.hr_max_bpm ?? null,
    lthr: athlete?.lthr_bpm ?? null,
    lt1Hr: athlete?.lt1_hr_bpm ?? null,
    lt2Hr: athlete?.lt2_hr_bpm ?? null,
    vt1Hr: athlete?.vt1_hr_bpm ?? null,
    vt2Hr: athlete?.vt2_hr_bpm ?? null,
  };
}

export function hrAnchorsFromEffective(eff: EffectiveThresholds | null | undefined): HrZoneAnchors {
  return {
    hrMax: eff?.hr_max?.value ?? null,
    lthr: eff?.lthr?.value ?? null,
    lt1Hr: eff?.lt1_hr?.value ?? null,
    lt2Hr: eff?.lt2_hr?.value ?? null,
    vt1Hr: eff?.vt1_hr?.value ?? null,
    vt2Hr: eff?.vt2_hr?.value ?? null,
  };
}

export function powerAnchorDatesFromEffective(
  eff: EffectiveThresholds | null | undefined
): Partial<Record<keyof PowerZoneAnchors, string | null>> {
  return {
    ftp: eff?.ftp?.effective_on ?? null,
    map: eff?.map?.effective_on ?? null,
    lt1: eff?.lt1_watts?.effective_on ?? null,
    lt2: eff?.lt2_watts?.effective_on ?? null,
    vt1: eff?.vt1_watts?.effective_on ?? null,
    vt2: eff?.vt2_watts?.effective_on ?? null,
  };
}

export function hrAnchorDatesFromEffective(
  eff: EffectiveThresholds | null | undefined
): Partial<Record<keyof HrZoneAnchors, string | null>> {
  return {
    hrMax: eff?.hr_max?.effective_on ?? null,
    lthr: eff?.lthr?.effective_on ?? null,
    lt1Hr: eff?.lt1_hr?.effective_on ?? null,
    lt2Hr: eff?.lt2_hr?.effective_on ?? null,
    vt1Hr: eff?.vt1_hr?.effective_on ?? null,
    vt2Hr: eff?.vt2_hr?.effective_on ?? null,
  };
}

function isPositive(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

export function isPowerConventionConfigured(
  ref: PowerZoneReference,
  anchors: PowerZoneAnchors
): boolean {
  switch (ref) {
    case "coggan":
      return isPositive(anchors.ftp);
    case "esie":
      return isPositive(anchors.map);
    case "lactate":
      return isPositive(anchors.lt1) && isPositive(anchors.lt2) && anchors.lt1 < anchors.lt2;
    case "ventilatory":
      return isPositive(anchors.vt1) && isPositive(anchors.vt2) && anchors.vt1 < anchors.vt2;
  }
}

export function isHrConventionConfigured(ref: HrZoneReference, anchors: HrZoneAnchors): boolean {
  switch (ref) {
    case "esie":
      return isPositive(anchors.hrMax);
    case "coggan":
      return isPositive(anchors.lthr);
    case "lactate":
      return (
        isPositive(anchors.lt1Hr) && isPositive(anchors.lt2Hr) && anchors.lt1Hr < anchors.lt2Hr
      );
    case "ventilatory":
      return (
        isPositive(anchors.vt1Hr) && isPositive(anchors.vt2Hr) && anchors.vt1Hr < anchors.vt2Hr
      );
  }
}

const POWER_FALLBACK_ORDER: PowerZoneReference[] = ["esie", "coggan", "lactate", "ventilatory"];
const HR_FALLBACK_ORDER: HrZoneReference[] = ["esie", "coggan", "lactate", "ventilatory"];

export function resolveEffectivePowerReference(
  preferred: PowerZoneReference | "grappe" | null | undefined,
  anchors: PowerZoneAnchors
): PowerZoneReference | null {
  const normalized = normalizePowerZoneReference(preferred);
  if (isPowerConventionConfigured(normalized, anchors)) return normalized;
  return POWER_FALLBACK_ORDER.find((ref) => isPowerConventionConfigured(ref, anchors)) ?? null;
}

export function resolveEffectiveHrReference(
  preferred: HrZoneReference | "grappe" | null | undefined,
  anchors: HrZoneAnchors
): HrZoneReference | null {
  const normalized = normalizeHrZoneReference(preferred);
  if (isHrConventionConfigured(normalized, anchors)) return normalized;
  return HR_FALLBACK_ORDER.find((ref) => isHrConventionConfigured(ref, anchors)) ?? null;
}

export type IntensityDomain = "Moderate" | "Heavy" | "Severe" | "Extreme";

export interface ComputedPowerZone {
  key: string;
  label: string;
  domain?: IntensityDomain;
  pctLabel: string;
  minWatts: number | null;
  maxWatts: number | null;
  colorToken: string;
  frenchName?: string;
  englishName?: string;
}

export function buildPowerZones(
  ref: PowerZoneReference,
  anchors: PowerZoneAnchors
): ComputedPowerZone[] {
  const reference = normalizePowerZoneReference(ref);
  if (!isPowerConventionConfigured(reference, anchors)) return [];

  if (reference === "coggan" || reference === "esie") {
    const anchor = reference === "coggan" ? (anchors.ftp ?? 0) : (anchors.map ?? 0);
    const anchorName = reference === "coggan" ? "FTP" : "MAP";
    return POWER_ZONE_ROWS.map((row, index) => {
      const spec = reference === "coggan" ? row.coggan : row.grappe;
      const bounds = zoneWattBounds(spec, anchor);
      return {
        key: spec.key,
        label: reference === "esie" ? row.grappe.englishName : row.label,
        pctLabel: spec.pctLabel.includes("%") ? `${spec.pctLabel} ${anchorName}` : spec.pctLabel,
        minWatts: bounds.min,
        maxWatts: bounds.max,
        colorToken: ZONE_COLOR_TOKENS[index],
        ...(reference === "esie"
          ? { frenchName: row.grappe.frenchName, englishName: row.grappe.englishName }
          : {}),
      };
    });
  }

  const t1 = (reference === "lactate" ? anchors.lt1 : anchors.vt1) ?? 0;
  const t2 = (reference === "lactate" ? anchors.lt2 : anchors.vt2) ?? 0;
  const t1Name = reference === "lactate" ? "LT1" : "VT1";
  const t2Name = reference === "lactate" ? "LT2" : "VT2";
  const map = anchors.map;
  const mapCap = isPositive(map) && map > 1.02 * t2 ? map : null;
  const tempoMax = Math.max(t1, 0.93 * t2);
  const thresholdMin = tempoMax;
  const severeMin = 1.02 * t2;
  const zones: ComputedPowerZone[] = [
    {
      key: "Z1",
      label: "Recovery",
      domain: "Moderate",
      pctLabel: `<80% ${t1Name}`,
      minWatts: null,
      maxWatts: 0.8 * t1,
      colorToken: ZONE_COLOR_TOKENS[0],
    },
    {
      key: "Z2",
      label: `Aerobic (≤${t1Name})`,
      domain: "Moderate",
      pctLabel: `80–100% ${t1Name}`,
      minWatts: 0.8 * t1,
      maxWatts: t1,
      colorToken: ZONE_COLOR_TOKENS[1],
    },
    {
      key: "Z3",
      label: "Tempo",
      domain: "Heavy",
      pctLabel: `${t1Name}–93% ${t2Name}`,
      minWatts: t1,
      maxWatts: tempoMax,
      colorToken: ZONE_COLOR_TOKENS[2],
    },
    {
      key: "Z4",
      label: `Threshold (${t2Name})`,
      domain: "Heavy",
      pctLabel: `93–102% ${t2Name}`,
      minWatts: thresholdMin,
      maxWatts: severeMin,
      colorToken: ZONE_COLOR_TOKENS[3],
    },
    {
      key: "Z5",
      label: "VO₂max",
      domain: "Severe",
      pctLabel: mapCap === null ? `>102% ${t2Name}` : `102% ${t2Name}–MAP`,
      minWatts: severeMin,
      maxWatts: mapCap,
      colorToken: ZONE_COLOR_TOKENS[4],
    },
  ];
  if (mapCap !== null) {
    zones.push({
      key: "Z6",
      label: "Anaerobic",
      domain: "Extreme",
      pctLabel: ">MAP",
      minWatts: mapCap,
      maxWatts: null,
      colorToken: ZONE_COLOR_TOKENS[5],
    });
  }
  return zones;
}

export function buildPhysiologicalDomains(
  ref: "lactate" | "ventilatory",
  anchors: PowerZoneAnchors
): ComputedPowerZone[] {
  const zones = buildPowerZones(ref, anchors);
  if (zones.length === 0) return [];
  const t1 = (ref === "lactate" ? anchors.lt1 : anchors.vt1) ?? 0;
  const t2 = (ref === "lactate" ? anchors.lt2 : anchors.vt2) ?? 0;
  const t1Name = ref === "lactate" ? "LT1" : "VT1";
  const t2Name = ref === "lactate" ? "LT2" : "VT2";
  const mapCap = zones[4].maxWatts;
  const domains: ComputedPowerZone[] = [
    {
      key: "moderate",
      label: "Moderate",
      domain: "Moderate",
      pctLabel: `<${t1Name}`,
      minWatts: null,
      maxWatts: t1,
      colorToken: ZONE_COLOR_TOKENS[0],
    },
    {
      key: "heavy",
      label: "Heavy",
      domain: "Heavy",
      pctLabel: `${t1Name}–${t2Name}`,
      minWatts: t1,
      maxWatts: t2,
      colorToken: ZONE_COLOR_TOKENS[2],
    },
    {
      key: "severe",
      label: "Severe",
      domain: "Severe",
      pctLabel: mapCap === null ? `>${t2Name}` : `${t2Name}–MAP`,
      minWatts: t2,
      maxWatts: mapCap,
      colorToken: ZONE_COLOR_TOKENS[4],
    },
  ];
  if (mapCap !== null) {
    domains.push({
      key: "extreme",
      label: "Extreme",
      domain: "Extreme",
      pctLabel: ">MAP",
      minWatts: mapCap,
      maxWatts: null,
      colorToken: ZONE_COLOR_TOKENS[5],
    });
  }
  return domains;
}

export interface ComputedHrZone {
  key: string;
  label: string;
  domain?: Exclude<IntensityDomain, "Extreme">;
  pctLabel: string;
  minBpm: number | null;
  maxBpm: number | null;
  significant: boolean;
  colorToken: string;
  frenchName?: string;
  englishName?: string;
  sensation?: string;
}

function hrPctLabel(lower: number | null, upper: number | null, anchor: string): string {
  const pct = (value: number) => String(Math.round(value * 100));
  if (lower == null && upper != null) return `<${pct(upper)}% ${anchor}`;
  if (upper == null && lower != null) return `>${pct(lower)}% ${anchor}`;
  if (lower != null && upper != null) return `${pct(lower)}–${pct(upper)}% ${anchor}`;
  return "N/S";
}

export function buildHrZones(ref: HrZoneReference, anchors: HrZoneAnchors): ComputedHrZone[] {
  const reference = normalizeHrZoneReference(ref);
  if (!isHrConventionConfigured(reference, anchors)) return [];

  if (reference === "esie") {
    const hrMax = anchors.hrMax ?? 0;
    return HR_ZONE_ROWS.map((row, index) => ({
      key: row.key,
      label: row.label,
      pctLabel: hrPctLabel(row.lower, row.upper, "HRmax"),
      minBpm: row.significant && row.lower != null ? row.lower * hrMax : null,
      maxBpm: row.significant && row.upper != null ? row.upper * hrMax : null,
      significant: row.significant,
      colorToken: ZONE_COLOR_TOKENS[index],
      frenchName: row.frenchName,
      englishName: row.englishName,
      sensation: row.sensation,
    }));
  }

  if (reference === "coggan") {
    const lthr = anchors.lthr ?? 0;
    const hrMax = anchors.hrMax;
    const hrMaxCap = isPositive(hrMax) && hrMax > lthr ? hrMax : null;
    return [
      {
        key: "Z1",
        label: "Recovery",
        pctLabel: "<81% LTHR",
        minBpm: null,
        maxBpm: 0.81 * lthr,
        significant: true,
        colorToken: ZONE_COLOR_TOKENS[0],
      },
      {
        key: "Z2",
        label: "Endurance",
        pctLabel: "81–89% LTHR",
        minBpm: 0.81 * lthr,
        maxBpm: 0.89 * lthr,
        significant: true,
        colorToken: ZONE_COLOR_TOKENS[1],
      },
      {
        key: "Z3",
        label: "Tempo",
        pctLabel: "90–93% LTHR",
        minBpm: 0.9 * lthr,
        maxBpm: 0.93 * lthr,
        significant: true,
        colorToken: ZONE_COLOR_TOKENS[2],
      },
      {
        key: "Z4",
        label: "Threshold",
        pctLabel: "94–99% LTHR",
        minBpm: 0.94 * lthr,
        maxBpm: 0.99 * lthr,
        significant: true,
        colorToken: ZONE_COLOR_TOKENS[3],
      },
      {
        key: "Z5",
        label: "VO₂max",
        pctLabel: "≥100% LTHR",
        minBpm: lthr,
        maxBpm: hrMaxCap,
        significant: true,
        colorToken: ZONE_COLOR_TOKENS[4],
      },
    ];
  }

  const t1 = (reference === "lactate" ? anchors.lt1Hr : anchors.vt1Hr) ?? 0;
  const t2 = (reference === "lactate" ? anchors.lt2Hr : anchors.vt2Hr) ?? 0;
  const t1Name = reference === "lactate" ? "LT1" : "VT1";
  const t2Name = reference === "lactate" ? "LT2" : "VT2";
  const hrMax = anchors.hrMax;
  const hrMaxCap = isPositive(hrMax) && hrMax > 1.01 * t2 ? hrMax : null;
  const tempoMax = Math.max(t1, 0.96 * t2);
  const severeMin = 1.01 * t2;
  return [
    {
      key: "Z1",
      label: "Recovery",
      domain: "Moderate",
      pctLabel: `<90% ${t1Name}`,
      minBpm: null,
      maxBpm: 0.9 * t1,
      significant: true,
      colorToken: ZONE_COLOR_TOKENS[0],
    },
    {
      key: "Z2",
      label: `Aerobic (≤${t1Name})`,
      domain: "Moderate",
      pctLabel: `90–100% ${t1Name}`,
      minBpm: 0.9 * t1,
      maxBpm: t1,
      significant: true,
      colorToken: ZONE_COLOR_TOKENS[1],
    },
    {
      key: "Z3",
      label: "Tempo",
      domain: "Heavy",
      pctLabel: `${t1Name}–96% ${t2Name}`,
      minBpm: t1,
      maxBpm: tempoMax,
      significant: true,
      colorToken: ZONE_COLOR_TOKENS[2],
    },
    {
      key: "Z4",
      label: `Threshold (${t2Name})`,
      domain: "Heavy",
      pctLabel: `96–101% ${t2Name}`,
      minBpm: tempoMax,
      maxBpm: severeMin,
      significant: true,
      colorToken: ZONE_COLOR_TOKENS[3],
    },
    {
      key: "Z5",
      label: "VO₂max",
      domain: "Severe",
      pctLabel: `>101% ${t2Name}`,
      minBpm: severeMin,
      maxBpm: hrMaxCap,
      significant: true,
      colorToken: ZONE_COLOR_TOKENS[4],
    },
  ];
}

function formatPowerBounds(
  minWatts: number | null,
  maxWatts: number | null,
  perKg = false,
  weightKg: number | null = null
): string {
  const scaledPerKg = perKg && hasPositiveWeight(weightKg);
  const min = minWatts == null ? null : scalePower(minWatts, perKg, weightKg);
  const max = maxWatts == null ? null : scalePower(maxWatts, perKg, weightKg);
  const unit = scaledPerKg ? "W/kg" : "W";
  const format = (value: number) => (scaledPerKg ? value.toFixed(2) : String(Math.round(value)));
  if (min === null && max !== null) return `<${format(max)} ${unit}`;
  if (max === null && min !== null) return `>${format(min)} ${unit}`;
  if (min !== null && max !== null) return `${format(min)}–${format(max)} ${unit}`;
  return "";
}

export function fmtComputedZonePower(
  zone: Pick<ComputedPowerZone, "minWatts" | "maxWatts">,
  perKg = false,
  weightKg: number | null = null
): string {
  return formatPowerBounds(zone.minWatts, zone.maxWatts, perKg, weightKg);
}

export function fmtComputedZoneHr(
  zone: Pick<ComputedHrZone, "minBpm" | "maxBpm" | "significant">
): string {
  if (!zone.significant) return "N/S";
  const min = zone.minBpm == null ? null : Math.round(zone.minBpm);
  const max = zone.maxBpm == null ? null : Math.round(zone.maxBpm);
  if (min === null && max !== null) return `<${max} bpm`;
  if (max === null && min !== null) return `>${min} bpm`;
  if (min !== null && max !== null) return `${min}–${max} bpm`;
  return "";
}

export function powerZonesToRows(zones: ComputedPowerZone[]): ZoneRow[] {
  return zones.map((zone) => ({
    key: zone.key,
    minimum: Math.round(zone.minWatts ?? 0),
    maximum: zone.maxWatts == null ? 0 : Math.round(zone.maxWatts),
    label: zone.label,
  }));
}

export function hrZonesToRows(zones: ComputedHrZone[]): ZoneRow[] {
  return zones
    .filter((zone) => zone.significant)
    .map((zone) => ({
      key: zone.key,
      minimum: Math.round(zone.minBpm ?? 0),
      maximum: zone.maxBpm == null ? 0 : Math.round(zone.maxBpm),
      label: zone.label,
    }));
}

export function resolvePowerZones(
  preferred: PowerZoneReference | "grappe" | null | undefined,
  anchors: PowerZoneAnchors
): {
  reference: PowerZoneReference;
  zones: ComputedPowerZone[];
  rows: ZoneRow[];
  isFallback: boolean;
} | null {
  const reference = resolveEffectivePowerReference(preferred, anchors);
  if (reference === null) return null;
  const zones = buildPowerZones(reference, anchors);
  return {
    reference,
    zones,
    rows: powerZonesToRows(zones),
    isFallback: reference !== normalizePowerZoneReference(preferred),
  };
}

export function resolveHrZones(
  preferred: HrZoneReference | "grappe" | null | undefined,
  anchors: HrZoneAnchors
): {
  reference: HrZoneReference;
  zones: ComputedHrZone[];
  rows: ZoneRow[];
  isFallback: boolean;
} | null {
  const reference = resolveEffectiveHrReference(preferred, anchors);
  if (reference === null) return null;
  const zones = buildHrZones(reference, anchors);
  return {
    reference,
    zones,
    rows: hrZonesToRows(zones),
    isFallback: reference !== normalizeHrZoneReference(preferred),
  };
}
