export interface RecoverySampleSeries {
  xs: number[];
  ys: number[];
}

const DAY_S = 24 * 60 * 60;

/** Seconds since midnight from a Polar wall-clock key or ISO timestamp. */
function wallClockSeconds(value: string): number | null {
  const match = /(?:^|T)(\d{2}):(\d{2})(?::(\d{2}))?/.exec(value);
  if (!match) return null;
  const seconds = Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3] ?? 0);
  return seconds < DAY_S ? seconds : null;
}

/** Convert Polar's wall-clock sample map to elapsed seconds since sleep onset. */
export function recoverySampleSeries(
  samples: Record<string, number> | null | undefined,
  sleepStart: string | null | undefined
): RecoverySampleSeries {
  const entries = Object.entries(samples ?? {});
  const anchor =
    (sleepStart ? wallClockSeconds(sleepStart) : null) ??
    (entries.length ? wallClockSeconds(entries[0][0]) : null);
  if (anchor == null) return { xs: [], ys: [] };

  const points = entries
    .flatMap(([time, value]) => {
      const wallClock = wallClockSeconds(time);
      if (wallClock == null || !Number.isFinite(value)) return [];
      const unwrapped = wallClock < anchor ? wallClock + DAY_S : wallClock;
      return [{ x: unwrapped - anchor, y: value }];
    })
    .filter((point) => point.x >= 0)
    .sort((a, b) => a.x - b.x);

  return {
    xs: points.map((point) => point.x),
    ys: points.map((point) => point.y),
  };
}
