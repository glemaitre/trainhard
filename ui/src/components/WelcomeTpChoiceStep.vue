<script setup lang="ts">
import { ref } from "vue";
import type { CoachTpAthlete } from "../lib/api";
import TpRosterPicker from "./TpRosterPicker.vue";

defineProps<{
  athletes: CoachTpAthlete[];
  saving?: boolean;
  error?: string | null;
}>();

const emit = defineEmits<{
  choose: [tpAthleteId: number];
  back: [];
}>();

const selected = ref<number | null>(null);

function choose() {
  if (selected.value !== null) emit("choose", selected.value);
}
</script>

<template>
  <section class="welcome-tp-choice-step">
    <h1>Which of these is you?</h1>
    <TpRosterPicker v-model="selected" :athletes="athletes" />
    <p v-if="error" class="form-error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="button" class="btn-ghost btn-lg" @click="emit('back')">Back</button>
      <button
        type="button"
        class="btn-brand"
        :disabled="selected === null || saving"
        @click="choose"
      >
        {{ saving ? "Connecting…" : "Connect" }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.welcome-tp-choice-step {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-16);

  h1 {
    margin: 0;
    font-size: var(--text-size-page-title);
    letter-spacing: var(--tracking-tight);
  }

  .form-error {
    margin: 0;
    color: var(--content-negative);
    font-size: var(--text-size-supporting);
  }

  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--numbers-12);
  }
}
</style>
