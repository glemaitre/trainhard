<script setup lang="ts">
import { ref } from "vue";
import DurationInput from "../../components/DurationInput.vue";
import NumericInput from "../../components/NumericInput.vue";
import TimeWindowSelect from "../../components/TimeWindowSelect.vue";
import type { TimeWindow } from "../../lib/timeWindow";

const name = ref("Tuesday VO2");
const email = ref("athlete@example.com");
const notes = ref("Keep the last interval if legs feel good.");
const age = ref<number | null>(34);
const watts = ref<number | null>(280);
const distanceKm = ref<number | null>(42.5);
const requiredId = ref<number | null>(1234567);
const duration = ref<number | null>(3723);
const emptyDuration = ref<number | null>(null);
const requiredDuration = ref<number | null>(90);
const effectiveOn = ref("2026-08-01");
const timeWindow = ref<TimeWindow>({ preset: "3m" });
</script>

<template>
  <section class="playground">
    <h2>Text</h2>
    <p>Native text fields as used in settings and forms.</p>
    <div class="grid">
      <label>
        Title
        <input v-model="name" type="text" aria-label="Title" />
      </label>
      <label>
        Email
        <input v-model="email" type="email" autocomplete="email" aria-label="Email" />
      </label>
      <label>
        Placeholder
        <input type="text" placeholder="e.g. Europe/Paris" aria-label="Placeholder" />
      </label>
      <label>
        Disabled
        <input type="text" value="Read only" disabled aria-label="Disabled text" />
      </label>
      <label class="wide">
        Notes
        <textarea v-model="notes" rows="3" aria-label="Notes" />
      </label>
    </div>
    <p class="live">Title: {{ name }} · Email: {{ email }} · Notes: {{ notes }}</p>

    <h2>Numeric</h2>
    <p>
      Shared <code>NumericInput</code>: letters are blocked with a short warning, and a field with a
      range names it when a value falls outside. Values commit when complete and in range, then
      clamp or revert on blur.
    </p>
    <div class="grid">
      <label>
        Age (integer, min 0)
        <NumericInput v-model="age" integer :min="0" aria-label="Age" />
      </label>
      <label>
        FTP (integer, 50–600)
        <NumericInput v-model="watts" integer :min="50" :max="600" aria-label="FTP" />
      </label>
      <label>
        Distance km (decimal, max 9999.9)
        <NumericInput v-model="distanceKm" :min="0" :max="9999.9" size="7" aria-label="Distance" />
      </label>
      <label>
        Required id
        <NumericInput v-model="requiredId" integer :min="1" required aria-label="Required id" />
      </label>
      <label>
        Disabled
        <NumericInput :model-value="12" integer disabled aria-label="Disabled number" />
      </label>
    </div>
    <p class="live">
      Age: {{ age ?? "null" }} · FTP: {{ watts ?? "null" }} · Distance: {{ distanceKm ?? "null" }} ·
      Id: {{ requiredId ?? "null" }}
    </p>

    <h2>Time</h2>
    <p>Segmented durations, date fields, and the time-of-interest window used on charts.</p>
    <div class="grid">
      <label>
        Duration
        <DurationInput v-model="duration" aria-label="Duration" />
      </label>
      <label>
        Empty duration
        <DurationInput v-model="emptyDuration" aria-label="Empty duration" />
      </label>
      <label>
        Required duration
        <DurationInput
          v-model="requiredDuration"
          :min="1"
          required
          aria-label="Required duration"
        />
      </label>
      <label>
        Disabled duration
        <DurationInput :model-value="3600" disabled aria-label="Disabled duration" />
      </label>
      <label>
        Effective from
        <input v-model="effectiveOn" type="date" aria-label="Effective from" />
      </label>
    </div>
    <TimeWindowSelect v-model="timeWindow" />
    <p class="live">
      Duration: {{ duration ?? "null" }} s · Empty: {{ emptyDuration ?? "null" }} · Required:
      {{ requiredDuration ?? "null" }} s · Effective from: {{ effectiveOn }} · Window:
      {{ JSON.stringify(timeWindow) }}
    </p>
  </section>
</template>

<style scoped>
.playground {
  display: grid;
  padding: var(--numbers-24) 0 var(--numbers-40);
  color: var(--content-primary);
  gap: var(--numbers-12);
}

h2 {
  margin: var(--numbers-12) 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

p {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}

.live {
  color: var(--content-secondary);
}

.grid {
  display: grid;
  gap: var(--numbers-12);
  grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
}

.wide {
  grid-column: 1 / -1;
}

label {
  display: grid;
  color: var(--content-secondary);
  font-size: var(--text-size-supporting);
  gap: var(--numbers-4);
}

input,
textarea,
:deep(input) {
  padding: var(--input-padding-y) var(--input-padding-x);
  border: var(--stroke-width-md) solid var(--border-secondary);
  border-radius: var(--radius-sm);
  background: var(--background-primary);
  color: var(--content-primary);
  font: inherit;
}

input:disabled,
:deep(input:disabled) {
  color: var(--content-muted);
  cursor: not-allowed;
}
</style>
