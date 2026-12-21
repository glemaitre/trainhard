export type MetricWindowRange = { start: number; end: number } | null;

export type MetricWindowStats = {
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  durationS: number;
};

export function metricWindowStats(
  xs: number[],
  ys: (number | null)[],
  range: MetricWindowRange
): MetricWindowStats {
  const start = range?.start ?? xs[0] ?? 0;
  const end = range?.end ?? xs[xs.length - 1] ?? 0;
  const durationS = Math.max(0, end - start);
  const values: number[] = [];
  for (let i = 0; i < xs.length; i++) {
    const y = ys[i];
    if (y == null || !Number.isFinite(y)) continue;
    if (xs[i] < start || xs[i] > end) continue;
    values.push(y);
  }
  if (values.length === 0) {
    return { min: null, max: null, mean: null, median: null, std: null, durationS };
  }
  const sorted = [...values].sort((a, b) => a - b);
  const n = values.length;
  const mean = values.reduce((sum, value) => sum + value, 0) / n;
  const variance = values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / n;
  const mid = Math.floor(n / 2);
  const median = n % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  return {
    min: sorted[0],
    max: sorted[n - 1],
    mean,
    median,
    std: Math.sqrt(variance),
    durationS,
  };
}
