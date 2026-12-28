<script setup lang="ts">
import { computed, ref } from "vue";
import ChartLegendSelect from "../../components/ChartLegendSelect.vue";
import ChartSelectorBar from "../../components/ChartSelectorBar.vue";
import DropdownMenu from "../../components/DropdownMenu.vue";
import PowerCurveWindows from "../../components/PowerCurveWindows.vue";
import { afterWorkToLevel, effortChip } from "../../lib/effort";
import { cssVar, defaultPowerCurveWindows } from "../../lib/powerCurveWindows";
import { timeWindowRangeLabels } from "../../lib/timeWindow";

const shortItems = ["Overview", "Analysis", "Laps"];
const longItems = ["Overview", "Analysis", "Laps", "Power curve", "Heart rate", "Elevation", "Map"];

const windows = ref(defaultPowerCurveWindows());
const legendSeries = computed(() =>
  windows.value.map((item) => {
    const level = afterWorkToLevel(item.afterWork, false, null);
    return {
      color: cssVar(item.color),
      range: timeWindowRangeLabels(item.window),
      ...(level > 0 ? { chip: effortChip(level, false) } : {}),
    };
  })
);
</script>

<template>
  <section class="playground">
    <h2>Short menu (left align)</h2>
    <DropdownMenu>
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="trigger"
          :class="{ open }"
          @click="toggle"
        >
          Open menu
          <i class="fa-solid fa-chevron-down" aria-hidden="true" />
        </button>
      </template>
      <template #default="{ close }">
        <button
          v-for="item in shortItems"
          :key="item"
          type="button"
          class="option"
          role="menuitem"
          @click="close()"
        >
          {{ item }}
        </button>
      </template>
    </DropdownMenu>

    <h2>Six-plus items (scroll after five)</h2>
    <DropdownMenu>
      <template #trigger="{ open, toggle, triggerAttrs }">
        <button
          v-bind="triggerAttrs"
          type="button"
          class="trigger"
          :class="{ open }"
          @click="toggle"
        >
          Scrollable menu
          <i class="fa-solid fa-chevron-down" aria-hidden="true" />
        </button>
      </template>
      <template #default="{ close }">
        <button
          v-for="item in longItems"
          :key="item"
          type="button"
          class="option"
          role="menuitem"
          @click="close()"
        >
          {{ item }}
        </button>
      </template>
    </DropdownMenu>

    <h2>Legend panel (in place)</h2>
    <p class="note">
      A chart legend opens over the plot at its own position and stays open while curves are edited.
    </p>
    <div class="legend-demo">
      <ChartSelectorBar>
        <ChartLegendSelect title="Mean Max Power" :series="legendSeries">
          <PowerCurveWindows
            v-model="windows"
            :ride-counts="{ 'pcw-1': 18 }"
            :effort-max-work="2300"
          />
        </ChartLegendSelect>
      </ChartSelectorBar>
    </div>

    <h2>Right align</h2>
    <div class="right-row">
      <DropdownMenu align="right">
        <template #trigger="{ open, toggle, triggerAttrs }">
          <button
            v-bind="triggerAttrs"
            type="button"
            class="trigger"
            :class="{ open }"
            @click="toggle"
          >
            Aligned right
            <i class="fa-solid fa-chevron-down" aria-hidden="true" />
          </button>
        </template>
        <template #default="{ close }">
          <button
            v-for="item in shortItems"
            :key="item"
            type="button"
            class="option"
            role="menuitem"
            @click="close()"
          >
            {{ item }}
          </button>
        </template>
      </DropdownMenu>
    </div>
  </section>
</template>

<style scoped>
.playground {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-16);
}

h2 {
  margin: var(--numbers-12) 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.trigger {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-6) var(--numbers-8);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  gap: var(--numbers-6);
}

.trigger:hover,
.trigger.open {
  color: var(--content-brand);
}

.option {
  display: flex;
  width: 100%;
  min-height: var(--numbers-44);
  align-items: center;
  padding: var(--numbers-9) var(--numbers-11);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
  text-align: left;
  white-space: nowrap;
}

.option:hover {
  background: var(--background-hover);
  color: var(--content-brand);
}

.right-row {
  display: flex;
  width: 16rem;
  justify-content: flex-end;
}

.note {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.legend-demo {
  position: relative;
  width: 100%;
  max-width: 40rem;
  height: 18rem;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-md);
  background: var(--background-card);
}
</style>
