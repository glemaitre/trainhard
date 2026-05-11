<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
import { useTheme, type ThemeMode } from '../composables/useTheme'

const route = useRoute()

const athletesActive = computed(() => {
  const p = route.path
  return p === '/' || p.startsWith('/athletes') || p.startsWith('/workouts')
})

const { mode, resolved } = useTheme()

const menuOpen = ref(false)
const menuRoot = ref<HTMLElement | null>(null)

function toggleMenu() {
  menuOpen.value = !menuOpen.value
}

function pickMode(m: ThemeMode) {
  mode.value = m
  menuOpen.value = false
}

// Close on outside click / Escape — mirrors the lightweight popover pattern
// used elsewhere in the app, without a focus trap (the menu is just three
// radio-like items).
function onDocClick(e: MouseEvent) {
  if (!menuOpen.value) return
  const root = menuRoot.value
  if (root && !root.contains(e.target as Node)) menuOpen.value = false
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuOpen.value = false
}
document.addEventListener('click', onDocClick)
document.addEventListener('keydown', onKey)
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKey)
})

interface ModeOption {
  value: ThemeMode
  label: string
  icon: string
}
const options: ModeOption[] = [
  { value: 'light', label: 'Light', icon: 'fa-sun' },
  { value: 'dark', label: 'Dark', icon: 'fa-moon' },
  { value: 'system', label: 'System', icon: 'fa-desktop' },
]

// Icon on the trigger reflects the resolved theme so users see the active
// look at a glance (sun on light, moon on dark) regardless of mode choice.
const triggerIcon = computed(() => (resolved.value === 'dark' ? 'fa-moon' : 'fa-sun'))
</script>

<template>
  <header class="topnav">
    <div class="topnav-inner">
      <RouterLink to="/" class="brand" aria-label="#TRAINHARD home">
        <span class="brand-name">
          <span class="hash">#</span>TRAINHARD
        </span>
      </RouterLink>
      <nav class="links">
        <RouterLink to="/" class="link" :class="{ active: athletesActive }">
          Athletes
        </RouterLink>

        <div ref="menuRoot" class="theme-menu-wrap">
          <button
            type="button"
            class="theme-trigger"
            :aria-expanded="menuOpen"
            aria-haspopup="menu"
            aria-label="Theme"
            @click="toggleMenu"
          >
            <i :class="['fa-solid', triggerIcon]" aria-hidden="true" />
          </button>
          <div v-if="menuOpen" class="theme-menu" role="menu">
            <button
              v-for="opt in options"
              :key="opt.value"
              type="button"
              role="menuitemradio"
              :aria-checked="mode === opt.value"
              class="theme-menu-item"
              :class="{ active: mode === opt.value }"
              @click="pickMode(opt.value)"
            >
              <i :class="['fa-solid', opt.icon, 'menu-icon']" aria-hidden="true" />
              <span>{{ opt.label }}</span>
              <i
                v-if="mode === opt.value"
                class="fa-solid fa-check check"
                aria-hidden="true"
              />
            </button>
          </div>
        </div>
      </nav>
    </div>
  </header>
</template>

<style scoped>
.topnav {
  position: sticky;
  top: 0;
  height: var(--navbar-height);
  background: var(--brand-gradient);
  color: #fff;
  box-shadow: var(--shadow-md);
  /* Above Leaflet panes/controls (~1000). */
  z-index: 1001;
}
.topnav-inner {
  height: 100%;
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 1.5rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1.5rem;
}
.brand {
  display: inline-flex;
  align-items: center;
  color: #fff;
  text-decoration: none;
  line-height: 1;
}
.brand:hover {
  text-decoration: none;
}
.brand-name {
  font-family: 'Saira Stencil One', 'Stardos Stencil', 'Black Ops One', Impact, sans-serif;
  font-size: 1.55rem;
  letter-spacing: 0.045em;
  text-transform: uppercase;
  display: inline-flex;
  align-items: flex-start;
}
.hash {
  margin-right: 0.04em;
}
.links {
  display: flex;
  align-items: center;
  gap: 0.25rem;
}
.link {
  color: rgba(255, 255, 255, 0.88);
  padding: 0.45rem 0.85rem;
  border-radius: var(--radius-sm);
  font-weight: 500;
  font-size: 0.95rem;
  text-decoration: none;
  transition: background 0.12s ease, color 0.12s ease;
}
.link:hover {
  background: rgba(255, 255, 255, 0.18);
  color: #fff;
  text-decoration: none;
}
.link.active {
  background: rgba(255, 255, 255, 0.25);
  color: #fff;
}

/* Theme switcher. The trigger sits on the gradient nav so it uses the same
 * translucent-on-white pattern as .link. The popover, however, drops into
 * the page surface and respects the active theme tokens. */
.theme-menu-wrap {
  position: relative;
  margin-left: 0.35rem;
}
.theme-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  border-radius: var(--radius-sm);
  font-size: 0.9rem;
  cursor: pointer;
  transition: background 0.12s ease, border-color 0.12s ease;
}
.theme-trigger:hover,
.theme-trigger[aria-expanded='true'] {
  background: rgba(255, 255, 255, 0.22);
  border-color: rgba(255, 255, 255, 0.55);
}
.theme-menu {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  min-width: 10rem;
  padding: 0.3rem;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  z-index: 1002;
}
.theme-menu-item {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.45rem 0.6rem;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.85rem;
  color: var(--text-primary);
  cursor: pointer;
  text-align: left;
  transition: background 0.1s ease;
}
.theme-menu-item:hover {
  background: var(--bg-hover);
}
.theme-menu-item.active {
  color: var(--brand-primary);
  font-weight: 600;
}
.menu-icon {
  width: 1rem;
  text-align: center;
  color: var(--text-tertiary);
}
.theme-menu-item.active .menu-icon {
  color: var(--brand-primary);
}
.check {
  margin-left: auto;
  font-size: 0.75rem;
  color: var(--brand-primary);
}

@media (max-width: 640px) {
  .topnav-inner {
    padding: 0 0.85rem;
    gap: 0.65rem;
  }
  .brand-name {
    font-size: 1.25rem;
  }
  .link {
    padding: 0.4rem 0.6rem;
    font-size: 0.88rem;
  }
}
</style>
