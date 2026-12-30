<script setup lang="ts">
import { computed } from "vue";
import type { AthletePowerCurvePoint, PowerZoneReference, RidePowerCurve } from "../lib/api";
import { afterWorkToLevel, effortChip } from "../lib/effort";
import { hasPositiveWeight, scalePower } from "../lib/format";
import { cssVar, type PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { timeWindowLabel, timeWindowRangeLabels } from "../lib/timeWindow";
import type { PowerZoneAnchors, PowerZoneDisplay } from "../lib/zones";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";

const props = withDefaults(
  defineProps<{
    title: string;
    anchors?: PowerZoneAnchors;
    defaultZoneReference?: PowerZoneReference | null;
    zoneDisplay?: PowerZoneDisplay;
    unit?: "W" | "W/kg" | "bpm" | "rpm";
    perKg?: boolean;
    weightKg?: number | null;
    ride?: RidePowerCurve | null;
    rideRange: { start: string; end: string };
    rideAfterWork?: number;
    rideTotalWork?: number | null;
    effortMaxWork?: number | null;
    rideEffortDisabled?: boolean;
    rideEffortHint?: string;
    windows: PowerCurveWindow[];
    series: {
      id: string;
      color: ThemeToken;
      points: AthletePowerCurvePoint[];
      rideCount: number | null;
      maxWork?: number | null;
    }[];
    allowComparisons?: boolean;
    /** Shown inside the chart frame while there is no curve to draw. */
    placeholder?: string | null;
    placeholderError?: boolean;
    loadingIds?: string[];
    fixedLoading?: boolean;
    /** Error for the drawn curves, shown inside the chart frame. */
    error?: string | null;
  }>(),
  {
    unit: "W",
    anchors: undefined,
    defaultZoneReference: null,
    zoneDisplay: "none",
    perKg: false,
    weightKg: null,
    ride: null,
    rideAfterWork: 0,
    rideTotalWork: null,
    rideEffortDisabled: false,
    rideEffortHint: "",
    loadingIds: () => [],
    fixedLoading: false,
    error: null,
  }
);

const emit = defineEmits<{
  "update:windows": [value: PowerCurveWindow[]];
  "update:rideAfterWork": [value: number];
}>();

const RIDE_COLOR: ThemeToken = "--data-brand";

const chartUnit = computed(() =>
  props.perKg && hasPositiveWeight(props.weightKg) ? "W/kg" : props.unit
);

const effortEnabled = computed(() => props.effortMaxWork !== undefined);

const fixedMaxWork = computed(() => props.rideTotalWork ?? props.ride?.total_work ?? null);

const chartRide = computed(() => {
  if (!props.ride) return null;
  return {
    ...props.ride,
    points: props.ride.points.map((point) => ({
      ...point,
      max_power: scalePower(point.max_power, props.perKg ?? false, props.weightKg),
    })),
  };
});

const windowsModel = computed({
  get: () => props.windows,
  set: (next: PowerCurveWindow[]) => emit("update:windows", next),
});

const legendSeries = computed(() => {
  const rideLevel = afterWorkToLevel(props.rideAfterWork, props.perKg, props.weightKg);
  const rideChip =
    effortEnabled.value && !props.rideEffortDisabled && rideLevel > 0
      ? effortChip(rideLevel, props.perKg)
      : undefined;
  return [
    {
      color: cssVar(RIDE_COLOR),
      label: "This ride",
      range: props.rideRange,
      ...(rideChip ? { chip: rideChip } : {}),
    },
    ...props.windows.map((item) => {
      const level = afterWorkToLevel(item.afterWork, props.perKg, props.weightKg);
      const chip = effortEnabled.value && level > 0 ? effortChip(level, props.perKg) : undefined;
      return {
        color: cssVar(item.color),
        range: timeWindowRangeLabels(item.window),
        ...(chip ? { chip } : {}),
      };
    }),
  ];
});

const maxWorks = computed(() =>
  Object.fromEntries(
    props.series.flatMap((item) => (item.maxWork == null ? [] : [[item.id, item.maxWork]]))
  )
);

const chartWindows = computed(() =>
  props.windows.map((item) => ({
    id: item.id,
    label: timeWindowLabel(item.window),
    colorToken: item.color,
    points: props.series.find((series) => series.id === item.id)?.points ?? [],
  }))
);

const rideCounts = computed(() =>
  Object.fromEntries(
    props.series.flatMap((item) => (item.rideCount == null ? [] : [[item.id, item.rideCount]]))
  )
);
</script>

<template>
  <PowerCurveCompare
    :ride="chartRide"
    :athlete="null"
    :windows="chartWindows"
    :heading="false"
    :unit="chartUnit"
    :anchors="anchors"
    :weight-kg="weightKg"
    :default-zone-reference="defaultZoneReference"
    :zone-display="zoneDisplay"
  >
    <template #selectors>
      <ChartLegendSelect :title="title" :series="legendSeries">
        <template #default>
          <PowerCurveWindows
            v-model="windowsModel"
            :ride-counts="rideCounts"
            :fixed-curve="{
              label: 'This ride',
              color: RIDE_COLOR,
              range: rideRange,
            }"
            :reserved-colors="[RIDE_COLOR]"
            :allow-add="allowComparisons"
            :effort-max-work="effortMaxWork"
            :max-works="maxWorks"
            :per-kg="perKg"
            :weight-kg="weightKg"
            :fixed-after-work="rideAfterWork"
            :fixed-max-work="fixedMaxWork"
            :fixed-effort-disabled="rideEffortDisabled"
            :fixed-effort-hint="rideEffortHint"
            :loading-ids="loadingIds"
            :fixed-loading="fixedLoading"
            @update:fixed-after-work="emit('update:rideAfterWork', $event)"
          />
        </template>
      </ChartLegendSelect>
    </template>
    <template v-if="placeholder" #placeholder>
      <p class="state-line chart-placeholder" :class="{ error: placeholderError }">
        {{ placeholder }}
      </p>
    </template>
    <template v-else-if="error" #notice>
      <p class="state-line chart-notice error" :title="error">{{ error }}</p>
    </template>
  </PowerCurveCompare>
</template>
