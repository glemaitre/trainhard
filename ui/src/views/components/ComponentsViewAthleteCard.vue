<script setup lang="ts">
import { ref } from "vue";
import AthleteCard from "../../components/AthleteCard.vue";
import type { Athlete, CoachTeam } from "../../lib/api";

const teams: CoachTeam[] = [
  { id: "road", name: "Road Squad", color: "var(--team-color-sky)", created_at: "2026-01-01" },
  {
    id: "gravel",
    name: "Gravel & Ultra",
    color: "var(--team-color-emerald)",
    created_at: "2026-01-01",
  },
];
const athlete = ref<Athlete>({
  athlete_id: "demo-athlete",
  tp_athlete_id: 42,
  first_name: "Léa",
  last_name: "Martin",
  email: "lea@example.com",
  workout_count: 12,
  has_owner: true,
  can_sync: true,
  team_id: "road",
  last_ride_day: "2026-08-23",
  ftp_watts: 285,
  ctl: 52.4,
  tsb: 14.3,
});
const claimUrl = ref<string | null>(null);

function setTeam(_athleteId: string, teamId: string | null) {
  athlete.value = { ...athlete.value, team_id: teamId };
}
</script>

<template>
  <section class="athlete-card-playground">
    <h2>Athlete card</h2>
    <p class="text-muted">Fixture-only actions; this playground never calls the API.</p>
    <AthleteCard
      :athlete="athlete"
      :teams="teams"
      :claim-url="claimUrl"
      @set-team="setTeam"
      @claim="claimUrl = '/invite/demo'"
    />
  </section>
</template>

<style scoped>
.athlete-card-playground {
  display: flex;
  max-width: calc(var(--numbers-16) * 24);
  flex-direction: column;
  gap: var(--numbers-12);

  h2,
  p {
    margin: 0;
  }
}
</style>
