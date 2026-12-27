// Small formatters used across views.

export function fmtDuration(hours: number | null | undefined): string {
  if (hours == null) return "—";
  const totalSeconds = Math.round(hours * 3600);
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  if (h > 0) return `${h}h${String(m).padStart(2, "0")}`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function fmtSecondsAsHMS(seconds: number | null | undefined): string {
  if (seconds == null) return "—";
  return fmtDuration(seconds / 3600);
}

export function fmtDurationShort(secs: number): string {
  if (secs < 60) return `${Math.round(secs)}s`;
  if (secs < 3600) return `${Math.round(secs / 60)}m`;
  const h = secs / 3600;
  return h >= 10 ? `${h.toFixed(0)}h` : `${h.toFixed(1)}h`;
}

export function fmtKm(metres: number | null | undefined, digits = 1): string {
  if (metres == null) return "—";
  return `${(metres / 1000).toFixed(digits)} km`;
}

export function fmtSpeedKmh(mps: number | null | undefined, digits = 1): string {
  if (mps == null) return "—";
  return `${(mps * 3.6).toFixed(digits)} km/h`;
}

export function fmtNumber(value: number | null | undefined, digits = 0): string {
  if (value == null) return "—";
  return value.toFixed(digits);
}

/** Whole numbers stay whole; non-integers keep their fractional digits. */
export function fmtDecimal(value: number | null | undefined, maxDigits = 4): string {
  if (value == null) return "—";
  if (Number.isInteger(value)) return String(value);
  return value.toLocaleString("en-US", {
    maximumFractionDigits: maxDigits,
    minimumFractionDigits: 0,
    useGrouping: false,
  });
}

export function fmtWatts(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${Math.round(value)} W`;
}

export function hasPositiveWeight(weightKg: number | null | undefined): weightKg is number {
  return weightKg != null && weightKg > 0;
}

export function scalePower(
  value: number,
  perKg: boolean,
  weightKg: number | null | undefined
): number {
  return perKg && hasPositiveWeight(weightKg) ? value / weightKg : value;
}

/** Format a value already expressed in the selected unit, such as an API aggregate. */
export function fmtPower(value: number | null | undefined, perKg = false): string {
  if (value == null) return "—";
  return perKg ? `${value.toFixed(2)} W/kg` : fmtWatts(value);
}

/** Format raw watts, converting to W/kg only when a positive weight exists. */
export function fmtPowerWithWeight(
  value: number | null | undefined,
  weightKg: number | null | undefined,
  perKg = false
): string {
  if (value == null) return "—";
  if (!perKg || !hasPositiveWeight(weightKg)) return fmtWatts(value);
  return `${scalePower(value, true, weightKg).toFixed(2)} W/kg`;
}

export function fmtMeters(metres: number | null | undefined): string {
  if (metres == null) return "—";
  return `${Math.round(metres)} m`;
}

export function fmtBpm(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${Math.round(value)} bpm`;
}

/**
 * When an activity happened, e.g. "Wed, Aug 19, 2026, 5:26 AM". Falls back to
 * the calendar day alone when there is no recorded start time.
 */
export function fmtActivityWhen(
  startTime: string | null | undefined,
  day: string | null | undefined
): string {
  if (startTime) {
    const at = new Date(startTime);
    if (!Number.isNaN(at.getTime())) {
      return at.toLocaleString(undefined, {
        weekday: "short",
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    }
  }
  const parts = day ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(day) : null;
  if (!parts) return "";
  const at = new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]));
  return at.toLocaleDateString(undefined, {
    weekday: "short",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

// Maps a TrainingPeaks sport family to a FontAwesome 6 icon class.
const SPORT_ICON: Record<string, string> = {
  Bike: "fa-solid fa-bicycle",
  MtnBike: "fa-solid fa-bicycle",
  Run: "fa-solid fa-person-running",
  Swim: "fa-solid fa-person-swimming",
  Walk: "fa-solid fa-person-walking",
  Strength: "fa-solid fa-dumbbell",
  Rowing: "fa-solid fa-person-rowing",
  XCSki: "fa-solid fa-person-skiing-nordic",
  Brick: "fa-solid fa-arrows-rotate",
  Race: "fa-solid fa-flag-checkered",
  DayOff: "fa-solid fa-bed",
  Other: "fa-solid fa-circle-dot",
};

const SPORT_ICON_FALLBACK = "fa-solid fa-circle-dot";

/** Return a FontAwesome icon class string for a sport family. */
export function sportIcon(sport: string | null | undefined): string {
  if (!sport) return SPORT_ICON_FALLBACK;
  return SPORT_ICON[sport] ?? SPORT_ICON_FALLBACK;
}

/** Display name of a TrainingPeaks roster entry. */
export function tpAthleteName(entry: {
  tp_athlete_id: number;
  first_name: string | null;
  last_name: string | null;
}): string {
  const parts = [entry.first_name, entry.last_name].filter(Boolean);
  return parts.length ? parts.join(" ") : `Athlete #${entry.tp_athlete_id}`;
}
