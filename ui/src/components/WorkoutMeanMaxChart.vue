<script setup lang="ts">
import { computed } from "vue";
import type { AthletePowerCurvePoint, RidePowerCurve } from "../lib/api";
import { hasPositiveWeight, scalePower } from "../lib/format";
import { cssVar, type PowerCurveWindow } from "../lib/powerCurveWindows";
import type { ThemeToken } from "../lib/theme";
import { timeWindowLabel, timeWindowRangeLabels } from "../lib/timeWindow";
import ChartLegendSelect from "./ChartLegendSelect.vue";
import PowerCurveCompare from "./PowerCurveCompare.vue";
import PowerCurveWindows from "./PowerCurveWindows.vue";

const props = withDefaults(
  defineProps<{
    title: string;
    unit?: "W" | "W/kg" | "bpm" | "rpm";
    perKg?: boolean;
    weightKg?: number | null;
    ride: RidePowerCurve;
    rideRange: { start: string; end: string };
    windows: PowerCurveWindow[];
    series: {
      id: string;
      color: ThemeToken;
      points: AthletePowerCurvePoint[];
      rideCount: number | null;
    }[];
    allowComparisons?: boolean;
  }>(),
  { unit: "W", perKg: false, weightKg: null }
);

const emit = defineEmits<{
  "update:windows": [value: PowerCurveWindow[]];
}>();

const RIDE_COLOR: ThemeToken = "--data-brand";

const chartUnit = computed(() =>
  props.perKg && hasPositiveWeight(props.weightKg) ? "W/kg" : props.unit
);

const chartRide = computed(() => ({
  ...props.ride,
  points: props.ride.points.map((point) => ({
    ...point,
    max_power: scalePower(point.max_power, props.perKg ?? false, props.weightKg),
  })),
}));

const windowsModel = computed({
  get: () => props.windows,
  set: (next: PowerCurveWindow[]) => emit("update:windows", next),
});

const legendSeries = computed(() => [
  { color: cssVar(RIDE_COLOR), range: props.rideRange },
  ...props.windows.map((item) => ({
    color: cssVar(item.color),
    range: timeWindowRangeLabels(item.window),
  })),
]);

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
  >
    <template #selectors>
      <ChartLegendSelect :title="title" :series="legendSeries" scrollable>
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
          />
        </template>
      </ChartLegendSelect>
    </template>
  </PowerCurveCompare>
</template>
