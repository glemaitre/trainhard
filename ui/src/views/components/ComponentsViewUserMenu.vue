<script setup lang="ts">
import { ref } from "vue";
import UserMenu from "../../components/UserMenu.vue";
import type { UserSummary, ViewMode } from "../../lib/auth";

const fixtureUser: UserSummary = {
  id: "user-1",
  email: "coach.athlete@example.com",
  first_name: null,
  last_name: null,
  email_verified: false,
  is_coach: true,
  is_athlete: true,
  owned_athlete_id: "athlete-1",
  coach_athlete_ids: ["athlete-1"],
};

const viewMode = ref<ViewMode>("coach");
const lastEvent = ref("none");

function onLogout() {
  lastEvent.value = "logout";
}

function onViewMode(mode: ViewMode) {
  viewMode.value = mode;
  lastEvent.value = `view-mode:${mode}`;
}
</script>

<template>
  <section class="playground">
    <h2>Coach who can toggle athlete view</h2>
    <div class="bar">
      <UserMenu
        :user="fixtureUser"
        :view-mode="viewMode"
        @logout="onLogout"
        @view-mode="onViewMode"
      />
    </div>
    <p class="note">Last emit: {{ lastEvent }}</p>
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

.bar {
  display: flex;
  width: 100%;
  justify-content: flex-end;
  padding: var(--numbers-8) var(--numbers-12);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
}

.note {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
}
</style>
