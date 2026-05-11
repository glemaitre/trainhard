<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, RouterLink } from 'vue-router'

const route = useRoute()

const athletesActive = computed(() => {
  const p = route.path
  return p === '/' || p.startsWith('/athletes') || p.startsWith('/workouts')
})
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
</style>
