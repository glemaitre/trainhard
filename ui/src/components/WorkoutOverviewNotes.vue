<script setup lang="ts">
import type { TemplateGroup, WorkoutTemplate } from "../lib/api";
import { templateGroupColor, templateGroupLabel } from "../lib/templateGroups";
import MarkdownNote from "./MarkdownNote.vue";
import TemplateSessionSelect from "./TemplateSessionSelect.vue";

withDefaults(
  defineProps<{
    description: string | null;
    coachComments: string | null;
    templateId: string | null;
    templateName: string | null;
    templateGroup: TemplateGroup | null;
    templates: WorkoutTemplate[];
    editing: boolean;
    showType?: boolean;
    typeEditable?: boolean;
  }>(),
  { showType: true, typeEditable: true }
);
const emit = defineEmits<{
  "update:description": [value: string | null];
  "update:templateId": [value: string | null];
}>();
</script>

<template>
  <div class="notes">
    <div v-if="showType" class="ride-type">
      <h3>Ride type</h3>
      <TemplateSessionSelect
        v-if="editing && typeEditable"
        :templates="templates"
        :selected-id="templateId"
        option-detail="profile"
        @update:selected-id="emit('update:templateId', $event)"
      />
      <p v-else-if="templateName" class="type-value">
        <span
          class="swatch"
          :style="{ background: templateGroupColor(templateGroup) ?? undefined }"
          aria-hidden="true"
        />
        <span>{{ templateName }}</span>
        <span v-if="templateGroupLabel(templateGroup)" class="group">
          {{ templateGroupLabel(templateGroup) }}
        </span>
      </p>
      <p v-else class="notes-empty">No template tagged</p>
    </div>

    <div v-if="editing || description" class="prose">
      <h3>Description</h3>
      <MarkdownNote
        :model-value="description ?? ''"
        :editing="editing"
        placeholder="What happened on this ride?"
        aria-label="Description"
        @update:model-value="emit('update:description', $event.trim() ? $event : null)"
      />
    </div>
    <div v-else-if="showType && !coachComments" class="prose">
      <h3>Description</h3>
      <p class="notes-empty">No description for this workout.</p>
    </div>

    <div v-if="coachComments" class="prose">
      <h3>Coach comments</h3>
      <MarkdownNote :model-value="coachComments" />
    </div>
  </div>
</template>

<style scoped>
.notes {
  display: flex;
  min-height: 100%;
  flex-direction: column;
  gap: var(--numbers-11);
}

.ride-type,
.prose {
  display: flex;
  min-height: 0;
  flex-direction: column;
  padding: var(--numbers-12) var(--numbers-16);
  border: var(--stroke-width-md) solid var(--border-muted);
  border-radius: var(--radius-md);
  background: var(--background-secondary);
  gap: var(--numbers-8);
}

.prose {
  flex: 1 1 auto;
}

h3 {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-tiny-lg);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-badge);
  text-transform: uppercase;
}

.type-value {
  display: flex;
  min-width: 0;
  align-items: center;
  margin: 0;
  color: var(--content-primary);
  font-size: var(--text-size-body-compact);
  gap: var(--numbers-8);
}

.swatch {
  display: inline-block;
  width: var(--numbers-8);
  height: var(--numbers-8);
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--content-muted);
}

.group {
  color: var(--content-tertiary);
  font-size: var(--text-size-caption);
}

.notes-empty {
  margin: 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-body-compact);
  line-height: var(--line-height-copy);
}
</style>
