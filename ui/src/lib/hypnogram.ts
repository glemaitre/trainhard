/** Polar sleep stage codes, as returned in the nightly hypnogram. */
export const SLEEP_STAGES = {
  awake: 1,
  rem: 2,
  light: 3,
  deep: 4,
  unknown: 5,
} as const;

export const SLEEP_STAGE_LABEL: Record<number, string> = {
  [SLEEP_STAGES.awake]: "Awake",
  [SLEEP_STAGES.rem]: "REM",
  [SLEEP_STAGES.light]: "Light",
  [SLEEP_STAGES.deep]: "Deep",
  [SLEEP_STAGES.unknown]: "Unrecognised",
};

export interface SleepSegment {
  stage: number;
  label: string;
  /** Seconds after sleep onset. */
  startS: number;
  durationS: number;
  startLabel: string;
}

export interface HypnogramTick {
  atS: number;
  label: string;
}

export interface Hypnogram {
  segments: SleepSegment[];
  /** Whole hours between onset and wake, for the time axis. */
  ticks: HypnogramTick[];
  totalS: number;
  startLabel: string;
  endLabel: string;
}

const HOUR_S = 3600;
const DAY_S = 86400;

/** Wall-clock seconds from "HH:MM", "HH:MM:SS", or an ISO timestamp. */
function wallClockSeconds(value: string): number | null {
  const match = /(?:^|T)(\d{2}):(\d{2})(?::(\d{2}))?/.exec(value);
  if (!match) return null;
  const [, h, m, s] = match;
  const seconds = Number(h) * HOUR_S + Number(m) * 60 + Number(s ?? 0);
  return seconds < DAY_S ? seconds : null;
}

function clockLabel(secondsOfDay: number): string {
  const wrapped = ((secondsOfDay % DAY_S) + DAY_S) % DAY_S;
  const h = Math.floor(wrapped / HOUR_S);
  const m = Math.floor((wrapped % HOUR_S) / 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

/**
 * A night as a timeline: each stage keeps the share of the bar its duration
 * earns, rather than every entry taking an equal slice. Polar reports wall
 * clock times, so anything before onset belongs to the next morning.
 */
export function buildHypnogram(
  entries: Record<string, number> | null | undefined,
  sleepStart: string | null | undefined,
  sleepEnd: string | null | undefined
): Hypnogram | null {
  const raw = Object.entries(entries ?? {});
  if (raw.length === 0) return null;

  const anchor = (sleepStart ? wallClockSeconds(sleepStart) : null) ?? wallClockSeconds(raw[0][0]);
  if (anchor == null) return null;

  /** Unwraps a wall clock time onto the night's continuous timeline. */
  const unwrap = (seconds: number) => (seconds < anchor ? seconds + DAY_S : seconds);

  const points = raw
    .flatMap(([time, stage]) => {
      const seconds = wallClockSeconds(time);
      return seconds == null ? [] : [{ at: unwrap(seconds), stage }];
    })
    .sort((a, b) => a.at - b.at);
  if (points.length === 0) return null;

  const start = Math.min(anchor, points[0].at);
  const endWall = sleepEnd ? wallClockSeconds(sleepEnd) : null;
  const lastGap =
    points.length > 1 ? points[points.length - 1].at - points[points.length - 2].at : HOUR_S / 2;
  const end = Math.max(
    endWall == null ? points[points.length - 1].at + lastGap : unwrap(endWall),
    points[points.length - 1].at + 60
  );

  const segments = points.map((point, index) => ({
    stage: point.stage,
    label: SLEEP_STAGE_LABEL[point.stage] ?? String(point.stage),
    startS: point.at - start,
    durationS: (index + 1 < points.length ? points[index + 1].at : end) - point.at,
    startLabel: clockLabel(point.at),
  }));

  const ticks: HypnogramTick[] = [];
  for (let at = Math.ceil(start / HOUR_S) * HOUR_S; at < end; at += HOUR_S) {
    ticks.push({ atS: at - start, label: clockLabel(at) });
  }

  return {
    segments,
    ticks,
    totalS: end - start,
    startLabel: clockLabel(start),
    endLabel: clockLabel(end),
  };
}

/** Total time spent in one Polar stage; null when the night cannot be built. */
export function stageDurationS(night: Hypnogram | null, stage: number): number | null {
  if (night == null) return null;
  return night.segments
    .filter((segment) => segment.stage === stage)
    .reduce((sum, segment) => sum + segment.durationS, 0);
}
