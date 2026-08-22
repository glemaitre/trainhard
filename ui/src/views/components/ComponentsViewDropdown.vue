<script setup lang="ts">
import DropdownMenu from '../../components/DropdownMenu.vue'

const shortItems = ['Overview', 'Analysis', 'Laps']
const longItems = [
  'Overview',
  'Analysis',
  'Laps',
  'Power curve',
  'Heart rate',
  'Elevation',
  'Map',
]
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
  gap: 1rem;
  padding: 1.5rem 0 2.5rem;
  color: var(--content-primary);
}

h2 {
  margin: 0.75rem 0 0;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.trigger {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.4rem 0.5rem;
  border: 1px solid var(--border-primary);
  border-radius: var(--radius-sm);
  background: var(--background-card);
  color: var(--content-secondary);
  cursor: pointer;
  font: inherit;
}

.trigger:hover,
.trigger.open {
  color: var(--color-brand);
}

.option {
  display: flex;
  width: 100%;
  min-height: 2.75rem;
  align-items: center;
  padding: 0.55rem 0.7rem;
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
  color: var(--color-brand);
}

.right-row {
  display: flex;
  width: 16rem;
  justify-content: flex-end;
}
</style>
