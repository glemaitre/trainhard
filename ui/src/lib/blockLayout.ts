import { toRaw } from "vue";
import { fmtPowerWithWeight } from "./format";
import type {
  ExpandedBlockLayoutStep,
  PowerBasis,
  PowerTarget,
  BlockLayoutNode,
  BlockLayoutStep,
  TrackPoint,
  BlockLayout,
} from "./api";

type LegacyPowerTarget = PowerTarget & { min?: number | null; max?: number | null };
import { POWER_ZONE_ROWS } from "./zones";

export const FTP_OVER_MAP = 0.79;
export const ASSUMED_SPEED_MPS = 7.5;
/** Longest ride a distance field accepts, in kilometres. */
export const MAX_DISTANCE_KM = 9999.9;

export function timeEnd(durationS: number): BlockLayoutStep["end"] {
  return { kind: "time", duration_s: Math.max(1, durationS) };
}

/** Stored layouts may still use `remaining_target`; expand always reads `default_power`. */
export type LegacyBlockLayout = Omit<BlockLayout, "default_power" | "duration_behavior"> & {
  duration_behavior?: "fill" | "repeat";
  default_power?: PowerTarget | null;
  remaining_target?: PowerTarget | null;
};

export function normalizePowerTarget(target: LegacyPowerTarget): PowerTarget {
  if (target.basis === "free") return { basis: "free", value: null };
  if (target.value != null) return { basis: target.basis, value: target.value };
  if (target.min != null && target.max != null) {
    return { basis: target.basis, value: (target.min + target.max) / 2 };
  }
  if (target.min != null) return { basis: target.basis, value: target.min };
  if (target.max != null) return { basis: target.basis, value: target.max };
  return { basis: target.basis, value: null };
}

function normalizeLayoutNode(node: BlockLayoutNode): BlockLayoutNode | null {
  if (node.type === "repeat") {
    const nodes = node.nodes
      .map(normalizeLayoutNode)
      .filter((child): child is BlockLayoutNode => child != null);
    return nodes.length ? { ...node, nodes } : null;
  }
  if (node.power.basis === "free") return null;
  return {
    ...node,
    power: normalizePowerTarget(node.power as LegacyPowerTarget),
    ...(node.power_end
      ? { power_end: normalizePowerTarget(node.power_end as LegacyPowerTarget) }
      : {}),
  };
}

export function normalizeBlockLayout(layout: LegacyBlockLayout): BlockLayout {
  const cloned = JSON.parse(JSON.stringify(toRaw(layout))) as LegacyBlockLayout;
  const { remaining_target: remainingTarget, default_power: defaultPower, ...rest } = cloned;
  const power = defaultPower ?? remainingTarget;
  return {
    ...rest,
    nodes: rest.nodes
      .map(normalizeLayoutNode)
      .filter((node): node is BlockLayoutNode => node != null),
    duration_behavior: "fill",
    default_power:
      power == null || power.basis === "free"
        ? { basis: "map", value: 0.575 }
        : normalizePowerTarget(power as LegacyPowerTarget),
  };
}

export function fallbackBlockLayout(): BlockLayout {
  return {
    nodes: [],
    duration_behavior: "fill",
    default_power: { basis: "map", value: 0.575 },
  };
}

export function timeStep(
  durationS: number,
  basis: PowerBasis,
  value: number | null,
  extra: Partial<BlockLayoutStep> = {}
): BlockLayoutStep {
  return {
    type: "step",
    end: timeEnd(durationS),
    power: extra.power ? normalizePowerTarget(extra.power) : { basis, value },
    power_end: extra.power_end ?? null,
    cadence: extra.cadence ?? null,
    hr: extra.hr ?? null,
    measurement_interval: extra.measurement_interval ?? null,
  };
}

/** Move `from` so it lands at insertion index `to` in the pre-move list. */
export function moveLayoutNode<T>(nodes: T[], from: number, to: number): T[] {
  if (!Number.isInteger(from) || from < 0 || from >= nodes.length) return nodes;
  const clampedTo = Math.max(0, Math.min(nodes.length, Math.round(to)));
  if (from === clampedTo || from === clampedTo - 1) return nodes;
  const next = nodes.slice();
  const [item] = next.splice(from, 1);
  next.splice(from < clampedTo ? clampedTo - 1 : clampedTo, 0, item);
  return next;
}

/** Where `index` sits after `moveLayoutNode(..., from, to)`. */
export function movedLayoutIndex(index: number, from: number, to: number, length: number): number {
  if (index < 0 || index >= length) return index;
  return moveLayoutNode(
    Array.from({ length }, (_, i) => i),
    from,
    to
  ).indexOf(index);
}

export function powerMidpoint(target: PowerTarget): number | null {
  if (target.basis === "free") return null;
  return target.value;
}

/** Resolved intensity of one step, or `null` when it has no measurable target. */
export function stepPctFtp(
  step: BlockLayoutStep,
  ftpWatts?: number | null,
  mapWatts?: number | null
): number | null {
  if (step.power.basis === "free") return null;
  const { pctFtp } = resolvePower(step.power, ftpWatts ?? null, mapWatts ?? null);
  return pctFtp > 0 ? pctFtp : null;
}

/** Intensity window the profile shades span, in % FTP. */
const SHADE_FLOOR_PCT_FTP = 0.4;
const SHADE_CEILING_PCT_FTP = 1.2;
/** Lightest shade, so a recovery step stays visible against the track. */
const SHADE_FLOOR_OPACITY = 0.25;

/**
 * Shade of one profile block. The window is deliberately narrow: steps of a
 * session often sit within a few percent of FTP of each other, and a scale
 * running from zero to sprint power renders those near-identical. Clamping at
 * both ends keeps shades absolute, so they still compare across sessions.
 */
export function blockLayoutShade(pctFtp: number): number {
  const span = (pctFtp - SHADE_FLOOR_PCT_FTP) / (SHADE_CEILING_PCT_FTP - SHADE_FLOOR_PCT_FTP);
  const clamped = Math.min(1, Math.max(0, span));
  return SHADE_FLOOR_OPACITY + (1 - SHADE_FLOOR_OPACITY) * clamped;
}

function zoneLabel(system: "coggan" | "grappe", fraction: number): string | null {
  const zone = POWER_ZONE_ROWS.find((row) => {
    const spec = row[system];
    return (
      (spec.lower == null || fraction >= spec.lower) &&
      (spec.upper == null || fraction <= spec.upper)
    );
  });
  if (!zone) return null;
  const name = system === "grappe" ? zone.grappe.englishName : zone.label;
  return `${zone[system].key} · ${name}`;
}

export function powerTargetLabel(
  target: PowerTarget,
  ftpWatts?: number | null,
  mapWatts?: number | null,
  perKg = false,
  weightKg: number | null = null
): string {
  if (target.basis === "free") return "Free";
  const midpoint = powerMidpoint(target);
  if (midpoint == null) {
    return target.basis === "watts"
      ? fmtPowerWithWeight(0, weightKg, perKg)
      : target.basis.toUpperCase();
  }
  if (target.basis === "watts") {
    const fraction =
      mapWatts != null && mapWatts > 0
        ? midpoint / mapWatts
        : ftpWatts != null && ftpWatts > 0
          ? (midpoint * FTP_OVER_MAP) / ftpWatts
          : null;
    if (fraction == null) return fmtPowerWithWeight(midpoint, weightKg, perKg);
    return zoneLabel("grappe", fraction) ?? fmtPowerWithWeight(midpoint, weightKg, perKg);
  }
  const system = target.basis === "ftp" ? "coggan" : "grappe";
  return zoneLabel(system, midpoint) ?? target.basis.toUpperCase();
}

export function stepDurationS(step: BlockLayoutStep): number {
  if (step.end.kind === "time") return step.end.duration_s;
  if (step.end.kind === "distance") {
    if (step.end.expected_duration_s) return step.end.expected_duration_s;
    return Math.max(1, Math.round(step.end.distance_m / ASSUMED_SPEED_MPS));
  }
  return 0;
}

/** Every step in playback order, with repeats unrolled. */
export function flattenBlockLayout(nodes: BlockLayoutNode[]): BlockLayoutStep[] {
  const out: BlockLayoutStep[] = [];
  for (const node of nodes) {
    if (node.type === "step") out.push(toRaw(node));
    else {
      const children = flattenBlockLayout(node.nodes);
      for (let i = 0; i < node.count; i++)
        out.push(...children.map((child) => structuredClone(child)));
    }
  }
  return out;
}

function resolvePower(
  target: PowerTarget,
  ftpWatts: number | null,
  mapWatts: number | null
): { watts: number | null; pctFtp: number; minWatts: number | null; maxWatts: number | null } {
  if (target.basis === "free") {
    return { watts: null, pctFtp: 0, minWatts: null, maxWatts: null };
  }
  const asWattsPct = (raw: number) => {
    if (target.basis === "ftp") {
      return { watts: ftpWatts != null ? ftpWatts * raw : null, pctFtp: raw };
    }
    if (target.basis === "map") {
      const watts = mapWatts != null ? mapWatts * raw : null;
      const pctFtp = watts != null && ftpWatts != null ? watts / ftpWatts : raw / FTP_OVER_MAP;
      return { watts, pctFtp };
    }
    return { watts: raw, pctFtp: ftpWatts != null ? raw / ftpWatts : 0 };
  };
  const mid = powerMidpoint(target);
  if (mid == null) return { watts: null, pctFtp: 0, minWatts: null, maxWatts: null };
  const resolved = asWattsPct(mid);
  return {
    watts: resolved.watts,
    pctFtp: resolved.pctFtp,
    minWatts: resolved.watts,
    maxWatts: resolved.watts,
  };
}

function timedCopy(step: BlockLayoutStep, durationS: number): BlockLayoutStep {
  const next = structuredClone(step);
  if (next.end.kind === "distance") next.end.expected_duration_s = durationS;
  else next.end = timeEnd(durationS);
  return next;
}

function prepareSource(steps: BlockLayoutStep[], totalDurationS: number | null) {
  const known = steps.reduce(
    (sum, step) => sum + (step.end.kind === "open" ? 0 : stepDurationS(step)),
    0
  );
  const openIndexes = steps
    .map((step, index) => (step.end.kind === "open" ? index : -1))
    .filter((index) => index >= 0);
  if (totalDurationS == null && openIndexes.length === 0) return { source: steps, target: known };
  if (totalDurationS == null && known === 0) {
    throw new Error("open steps require an explicit total duration");
  }
  const target = totalDurationS ?? known;
  const leftover = Math.max(0, target - known);
  const openDurations = new Map<number, number>();
  if (openIndexes.length && leftover > 0) {
    const base = Math.floor(leftover / openIndexes.length);
    const extra = leftover % openIndexes.length;
    openIndexes.forEach((index, rank) => openDurations.set(index, base + (rank < extra ? 1 : 0)));
  }
  const source = steps.flatMap((step, index) => {
    if (step.end.kind !== "open") return [step];
    const duration = openDurations.get(index) ?? 0;
    return duration > 0 ? [timedCopy(step, duration)] : [];
  });
  return { source, target };
}

export function expandBlockLayout(
  block_layout: LegacyBlockLayout,
  options: {
    ftpWatts?: number | null;
    mapWatts?: number | null;
    totalDurationS?: number | null;
  } = {}
): ExpandedBlockLayoutStep[] {
  const layout = normalizeBlockLayout(block_layout);
  const flattened = flattenBlockLayout(layout.nodes);
  const { source, target } = prepareSource(flattened, options.totalDurationS ?? null);
  if (target <= 0) {
    if (!source.length) return [];
    throw new Error("total duration must be positive");
  }
  const selected: BlockLayoutStep[] = [];
  let remaining = target;
  let index = 0;
  while (remaining > 0) {
    if (index >= source.length) {
      if (layout.default_power) {
        selected.push(
          timeStep(remaining, layout.default_power.basis, layout.default_power.value, {
            power: layout.default_power,
          })
        );
        break;
      }
    }
    const step = source[index];
    const duration = Math.min(stepDurationS(step), remaining);
    selected.push(timedCopy(step, duration));
    remaining -= duration;
    index += 1;
  }
  return selected.map((step) => {
    const start = resolvePower(step.power, options.ftpWatts ?? null, options.mapWatts ?? null);
    let pctFtp = start.pctFtp;
    let minWatts = start.minWatts;
    let maxWatts = start.maxWatts;
    let endWatts: number | null = null;
    if (step.power_end) {
      const end = resolvePower(step.power_end, options.ftpWatts ?? null, options.mapWatts ?? null);
      endWatts = end.watts;
      pctFtp = (pctFtp + end.pctFtp) / 2;
      const mins = [minWatts, end.minWatts].filter((value): value is number => value != null);
      const maxes = [maxWatts, end.maxWatts].filter((value): value is number => value != null);
      minWatts = mins.length ? Math.min(...mins) : null;
      maxWatts = maxes.length ? Math.max(...maxes) : null;
    }
    return {
      ...step,
      duration_s: stepDurationS(step),
      resolved_watts: start.watts,
      resolved_watts_end: endWatts,
      resolved_watts_min: minWatts,
      resolved_watts_max: maxWatts,
      pct_ftp: pctFtp,
    };
  });
}

export function estimateBlockLayout(steps: ExpandedBlockLayoutStep[]) {
  const durationS = steps.reduce((sum, step) => sum + step.duration_s, 0);
  if (!durationS) return { duration_s: 0, intensity_factor: 0, tss: 0 };
  const fourth = steps.reduce((sum, step) => sum + step.duration_s * step.pct_ftp ** 4, 0);
  const intensityFactor = (fourth / durationS) ** 0.25;
  return {
    duration_s: durationS,
    intensity_factor: intensityFactor,
    tss: (durationS / 3600) * intensityFactor ** 2 * 100,
  };
}

export function blockLayoutOverlay(
  steps: ExpandedBlockLayoutStep[],
  offsetS = 0
): {
  xs: number[];
  ys: (number | null)[];
} {
  const xs: number[] = [];
  const ys: (number | null)[] = [];
  let t = offsetS;
  for (const step of steps) {
    xs.push(t);
    ys.push(step.resolved_watts);
    t += step.duration_s;
    xs.push(t);
    ys.push(step.resolved_watts_end ?? step.resolved_watts);
  }
  return { xs, ys };
}

export function extendBlockLayoutPowerOverlay(
  overlay: { xs: number[]; ys: (number | null)[] },
  defaultWatts: number | null,
  totalDurationS: number
): { xs: number[]; ys: (number | null)[] } {
  if (defaultWatts == null || !overlay.xs.length || totalDurationS <= 0) return overlay;
  const xs = [...overlay.xs];
  const ys = [...overlay.ys];
  const start = xs[0];
  const end = xs.at(-1)!;
  if (start > 0) {
    xs.unshift(0, start);
    ys.unshift(defaultWatts, defaultWatts);
  }
  if (end < totalDurationS) {
    xs.push(end, totalDurationS);
    ys.push(defaultWatts, defaultWatts);
  }
  return { xs, ys };
}

function cadenceTargetRpm(step: ExpandedBlockLayoutStep): number | null {
  const cadence = step.cadence;
  if (!cadence) return null;
  if (cadence.target != null) return cadence.target;
  if (cadence.min != null && cadence.max != null) return (cadence.min + cadence.max) / 2;
  return cadence.min ?? cadence.max ?? null;
}

export function blockLayoutCadenceOverlay(
  steps: ExpandedBlockLayoutStep[],
  offsetS = 0
): {
  xs: number[];
  ys: (number | null)[];
} {
  const xs: number[] = [];
  const ys: (number | null)[] = [];
  let t = offsetS;
  for (const step of steps) {
    const cadence = cadenceTargetRpm(step);
    xs.push(t);
    ys.push(cadence);
    t += step.duration_s;
    xs.push(t);
    ys.push(cadence);
  }
  return { xs, ys };
}

type OverlayLap = {
  start_t?: number | null;
  end_t?: number | null;
  step_group?: number | null;
};

function prescribedOverlayLaps(laps: OverlayLap[]): OverlayLap[] {
  return laps
    .filter(
      (lap) =>
        lap.step_group != null &&
        lap.start_t != null &&
        lap.end_t != null &&
        lap.end_t > lap.start_t
    )
    .sort((a, b) => a.start_t! - b.start_t!);
}

export function blockLayoutOverlayFromLaps(
  laps: OverlayLap[],
  steps: ExpandedBlockLayoutStep[]
): {
  xs: number[];
  ys: (number | null)[];
} {
  const xs: number[] = [];
  const ys: (number | null)[] = [];
  const prescribed = prescribedOverlayLaps(laps);
  for (let i = 0; i < prescribed.length; i++) {
    const step = steps[i];
    if (!step) break;
    const start = prescribed[i].start_t!;
    const end = prescribed[i].end_t!;
    xs.push(start, end);
    ys.push(step.resolved_watts, step.resolved_watts_end ?? step.resolved_watts);
  }
  return { xs, ys };
}

export function blockLayoutCadenceOverlayFromLaps(
  laps: OverlayLap[],
  steps: ExpandedBlockLayoutStep[]
): {
  xs: number[];
  ys: (number | null)[];
} {
  const xs: number[] = [];
  const ys: (number | null)[] = [];
  const prescribed = prescribedOverlayLaps(laps);
  for (let i = 0; i < prescribed.length; i++) {
    const step = steps[i];
    if (!step) break;
    const cadence = cadenceTargetRpm(step);
    xs.push(prescribed[i].start_t!, prescribed[i].end_t!);
    ys.push(cadence, cadence);
  }
  return { xs, ys };
}

export function blockLayoutCompliance(
  steps: ExpandedBlockLayoutStep[],
  points: TrackPoint[],
  offsetS = 0
): number | null {
  const scored = points.filter((point) => point.t != null && point.power != null);
  if (!scored.length) return null;
  let hits = 0;
  let counted = 0;
  const end = offsetS + steps.reduce((sum, step) => sum + step.duration_s, 0);
  for (const point of scored) {
    const t = point.t!;
    if (t < offsetS || t >= end) continue;
    let cursor = offsetS;
    const step = steps.find((item) => {
      const next = cursor + item.duration_s;
      const inside = t >= cursor && t < next;
      cursor = next;
      return inside;
    });
    if (!step || step.power.basis === "free") continue;
    const lo = step.resolved_watts_min ?? step.resolved_watts;
    const hi = step.resolved_watts_max ?? step.resolved_watts;
    if (lo == null || hi == null) continue;
    counted += 1;
    const power = point.power!;
    const pad = lo === hi ? lo * 0.05 : 0;
    if (power >= lo - pad && power <= hi + pad) hits += 1;
  }
  return counted ? hits / counted : null;
}

export function nodeDurationS(node: BlockLayoutNode): number {
  if (node.type === "step") return stepDurationS(node);
  return node.count * node.nodes.reduce((sum, child) => sum + nodeDurationS(child), 0);
}

export function blockLayoutDuration(layout: { nodes: BlockLayoutNode[] }): number {
  return layout.nodes.reduce((total, node) => total + nodeDurationS(node), 0);
}

export function formatPowerTarget(
  target: PowerTarget,
  ftpWatts?: number | null,
  mapWatts?: number | null,
  perKg = false,
  weightKg: number | null = null
): string {
  if (target.basis === "free") return "Free";
  if (target.value == null) return "—";
  if (target.basis === "watts") return fmtPowerWithWeight(target.value, weightKg, perKg);
  const display = (raw: number) => {
    const rounded = Math.round(raw * 1000) / 10;
    return Number.isInteger(rounded) ? String(Math.round(rounded)) : rounded.toFixed(1);
  };
  let text = `${display(target.value)}% ${target.basis.toUpperCase()}`;
  const resolved = resolvePower(target, ftpWatts ?? null, mapWatts ?? null).watts;
  if (resolved != null) {
    text += ` · ${perKg ? fmtPowerWithWeight(resolved, weightKg, true) : `${Math.round(resolved)} W`}`;
  }
  return text;
}

export interface BlockLayoutDescription {
  summary: string;
  markdown: string;
}

function formatDuration(durationS: number): string {
  if (durationS < 60) return `${durationS}s`;
  const minutes = Math.floor(durationS / 60);
  const seconds = durationS % 60;
  return `${minutes}m${seconds ? `${seconds}s` : ""}`;
}

function formatDistance(distanceM: number): string {
  const kilometres = Math.round((distanceM / 1000) * 10) / 10;
  return `${kilometres} km`;
}

function formatEnd(step: BlockLayoutStep): string {
  if (step.end.kind === "time") return formatDuration(step.end.duration_s);
  if (step.end.kind === "distance") return formatDistance(step.end.distance_m);
  return "Open";
}

function formatRange(
  target: { target: number | null; min: number | null; max: number | null },
  unit: string
): string | null {
  if (target.target != null) return `${target.target} ${unit}`;
  if (target.min != null || target.max != null) {
    return `${target.min ?? "–"}–${target.max ?? "–"} ${unit}`;
  }
  return null;
}

export type BlockLayoutThresholds = {
  ftpWatts?: number | null;
  mapWatts?: number | null;
  perKg?: boolean;
  weightKg?: number | null;
};

function formatStepPower(step: BlockLayoutStep, thresholds?: BlockLayoutThresholds): string {
  const start = formatPowerTarget(
    step.power,
    thresholds?.ftpWatts,
    thresholds?.mapWatts,
    thresholds?.perKg,
    thresholds?.weightKg
  );
  return step.power_end
    ? `${start} → ${formatPowerTarget(step.power_end, thresholds?.ftpWatts, thresholds?.mapWatts, thresholds?.perKg, thresholds?.weightKg)}`
    : start;
}

function stepDetails(
  step: BlockLayoutStep,
  zone: string,
  thresholds?: BlockLayoutThresholds
): string[] {
  const power = formatStepPower(step, thresholds);
  const details = [formatEnd(step)];
  // A watts target reads identically as a zone name, so it is not repeated.
  if (power !== zone) details.push(`power ${power}`);
  if (step.end.kind === "distance" && step.end.expected_duration_s) {
    details.push(`expected ${formatDuration(step.end.expected_duration_s)}`);
  }
  const cadence = step.cadence ? formatRange(step.cadence, "rpm") : null;
  if (cadence) details.push(`cadence ${cadence}`);
  const heartRate = step.hr ? formatRange(step.hr, "bpm") : null;
  if (heartRate) details.push(`heart rate ${heartRate}`);
  return details;
}

function nodeSummary(node: BlockLayoutNode, thresholds?: BlockLayoutThresholds): string {
  if (node.type === "repeat") {
    return `${node.count}× (${node.nodes.map((child) => nodeSummary(child, thresholds)).join(", ")})`;
  }
  const zone = powerTargetLabel(
    node.power,
    thresholds?.ftpWatts,
    thresholds?.mapWatts,
    thresholds?.perKg,
    thresholds?.weightKg
  );
  const power = formatStepPower(node, thresholds);
  const cadence = node.cadence ? formatRange(node.cadence, "rpm") : null;
  const heartRate = node.hr ? formatRange(node.hr, "bpm") : null;
  return [
    `${formatEnd(node)} ${zone}`,
    power === zone ? null : power,
    cadence ? `@ ${cadence}` : null,
    heartRate ? `HR ${heartRate}` : null,
  ]
    .filter((part): part is string => part != null)
    .join(" · ");
}

function markdownNodes(
  nodes: BlockLayoutNode[],
  depth = 0,
  thresholds?: BlockLayoutThresholds
): string[] {
  const indent = "  ".repeat(depth);
  return nodes.flatMap((node) => {
    if (node.type === "repeat") {
      return [
        `${indent}- **Repeat ${node.count}×**`,
        ...markdownNodes(node.nodes, depth + 1, thresholds),
      ];
    }
    const zone = powerTargetLabel(
      node.power,
      thresholds?.ftpWatts,
      thresholds?.mapWatts,
      thresholds?.perKg,
      thresholds?.weightKg
    );
    return [`${indent}- **${zone}** — ${stepDetails(node, zone, thresholds).join("; ")}`];
  });
}

/**
 * A compact one-liner for the ellipsized table cell, plus the Markdown bullet
 * list shown in full. Every name comes from the power zone, since layouts carry
 * no stored step text.
 */
export function describeBlockLayout(
  blockLayout: BlockLayout,
  thresholds: BlockLayoutThresholds = {}
): BlockLayoutDescription {
  const bullets = markdownNodes(blockLayout.nodes, 0, thresholds);
  if (blockLayout.default_power) {
    bullets.push(
      `- **Default power** — ${formatPowerTarget(
        blockLayout.default_power,
        thresholds.ftpWatts,
        thresholds.mapWatts,
        thresholds.perKg,
        thresholds.weightKg
      )}`
    );
  }
  return {
    summary:
      blockLayout.nodes.map((node) => nodeSummary(node, thresholds)).join(" → ") ||
      "No structured blocks",
    markdown: bullets.join("\n"),
  };
}

export function notesFromLayoutIfGenerated(
  layout: BlockLayout | undefined,
  notesAreGenerated: boolean,
  notesChanged: boolean,
  notes: string | null,
  thresholds: BlockLayoutThresholds = {}
): string | null {
  if (notesAreGenerated && !notesChanged && layout)
    return describeBlockLayout(layout, thresholds).markdown;
  return notes;
}
