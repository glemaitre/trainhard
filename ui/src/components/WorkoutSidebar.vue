<script setup lang="ts">
export type ItemStyle = 'item' | 'header' | 'sub-item'

export interface SidebarItem {
  key: string
  label: string
  style: ItemStyle
  disabled?: boolean
  /** When set, this sub-item belongs to a top-level section (scroll anchor). */
  parentKey?: string
  /** Optional Font Awesome class (e.g. 'fa-solid fa-user'). */
  icon?: string
}

const props = defineProps<{
  active: string
  items: SidebarItem[]
  activeBlock?: string | null
}>()

const emit = defineEmits<{ select: [key: string] }>()

function isActive(item: SidebarItem): boolean {
  if (item.key === props.active) return true
  if (
    item.parentKey != null &&
    item.parentKey === props.active &&
    item.key === props.activeBlock
  ) {
    return true
  }
  return false
}

function activate(item: SidebarItem) {
  if (item.disabled) return
  emit('select', item.key)
}
</script>

<template>
  <aside class="ws">
    <nav class="items">
      <button
        v-for="item in items"
        :key="item.key"
        type="button"
        class="item"
        :class="[
          'style-' + item.style,
          { active: isActive(item), disabled: item.disabled },
        ]"
        :disabled="item.disabled"
        @click="activate(item)"
      >
        <i
          v-if="item.icon"
          :class="['item-icon', item.icon]"
          aria-hidden="true"
        />
        <span>{{ item.label }}</span>
      </button>
    </nav>
  </aside>
</template>

<style scoped>
.ws {
  position: sticky;
  top: var(--navbar-height);
  align-self: start;
  height: calc(100vh - var(--navbar-height));
  background: var(--bg-primary);
  border-right: 1px solid var(--border-primary);
  padding: 1.2rem 0;
  overflow-y: auto;
  font-family: 'Plus Jakarta Sans', Inter, system-ui, sans-serif;
}
.items {
  display: flex;
  flex-direction: column;
}
.item {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  width: 100%;
  text-align: left;
  background: transparent;
  border: none;
  border-left: 3px solid transparent;
  padding: 0.4rem 1.4rem 0.4rem calc(1.4rem - 3px);
  font: inherit;
  font-size: 0.86rem;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: color 0.12s ease, background 0.12s ease, border-color 0.12s ease;
  white-space: nowrap;
}
.item-icon {
  display: inline-flex;
  justify-content: center;
  width: 1.05em;
  font-size: 0.95em;
  color: var(--text-tertiary);
  transition: color 0.12s ease;
}
.item.active .item-icon {
  color: var(--brand-primary);
}
.item:hover:not(.disabled) .item-icon {
  color: var(--text-primary);
}
.item:hover:not(.disabled) {
  color: var(--text-primary);
  background: var(--bg-hover);
}
.item.active {
  color: var(--text-primary);
  font-weight: 600;
  border-left-color: var(--brand-primary);
  background: linear-gradient(
    to right,
    color-mix(in srgb, var(--brand-primary) 6%, transparent),
    transparent 40%
  );
}
.item.disabled {
  color: var(--text-muted);
  cursor: default;
}

/* Style variants */
.item.style-header {
  font-weight: 700;
  color: var(--text-primary);
  padding-top: 0.95rem;
  padding-bottom: 0.4rem;
}
.item.style-header.disabled {
  color: var(--text-secondary);
}
.item.style-sub-item {
  padding-left: calc(2rem - 3px);
  font-size: 0.85rem;
}

/* Mobile: horizontal tab bar with top-level sections only; sub-items
 * are reachable by scrolling the page (and via URL hash). */
@media (max-width: 768px) {
  .ws {
    position: sticky;
    top: var(--navbar-height);
    height: auto;
    width: 100%;
    border-right: none;
    border-bottom: 1px solid var(--border-primary);
    padding: 0;
    overflow-x: auto;
    overflow-y: hidden;
    z-index: 5;
  }
  .items {
    flex-direction: row;
    width: max-content;
    min-width: 100%;
  }
  .item {
    width: auto;
    border-left: none;
    border-bottom: 3px solid transparent;
    padding: 0.7rem 0.95rem;
    font-size: 0.85rem;
  }
  .item.active {
    border-left-color: transparent;
    border-bottom-color: var(--brand-primary);
    background: var(--bg-hover);
  }
  .item.style-sub-item {
    display: none;
  }
  .item.style-header {
    padding-top: 0.7rem;
    padding-bottom: 0.7rem;
  }
}
</style>
