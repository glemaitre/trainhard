<script setup lang="ts">
const weights = [
  { token: '--font-weight-normal', fontWeight: 'var(--font-weight-normal)' },
  { token: '--font-weight-medium', fontWeight: 'var(--font-weight-medium)' },
  { token: '--font-weight-semibold', fontWeight: 'var(--font-weight-semibold)' },
  { token: '--font-weight-bold', fontWeight: 'var(--font-weight-bold)' },
]

const sizes = [
  { token: '--text-size-micro', fontSize: 'var(--text-size-micro)' },
  { token: '--text-size-tiny', fontSize: 'var(--text-size-tiny)' },
  { token: '--text-size-overline', fontSize: 'var(--text-size-overline)' },
  { token: '--text-size-badge', fontSize: 'var(--text-size-badge)' },
  { token: '--text-size-caption', fontSize: 'var(--text-size-caption)' },
  { token: '--text-size-compact', fontSize: 'var(--text-size-compact)' },
  { token: '--text-size-supporting', fontSize: 'var(--text-size-supporting)' },
  { token: '--text-size-table', fontSize: 'var(--text-size-table)' },
  { token: '--text-size-control', fontSize: 'var(--text-size-control)' },
  { token: '--text-size-nav', fontSize: 'var(--text-size-nav)' },
  { token: '--text-size-body', fontSize: 'var(--text-size-body)' },
  { token: '--text-size-chart-title', fontSize: 'var(--text-size-chart-title)' },
  { token: '--text-size-card-title', fontSize: 'var(--text-size-card-title)' },
  { token: '--text-size-base', fontSize: 'var(--text-size-base)' },
  { token: '--text-size-section-title', fontSize: 'var(--text-size-section-title)' },
  { token: '--text-size-workout-title', fontSize: 'var(--text-size-workout-title)' },
  { token: '--text-size-brand', fontSize: 'var(--text-size-brand)' },
  { token: '--text-size-stat', fontSize: 'var(--text-size-stat)' },
  { token: '--text-size-page-title', fontSize: 'var(--text-size-page-title)' },
]
</script>

<template>
  <section class="playground">
    <h2>Font weights</h2>
    <ul class="weights">
      <li
        v-for="weight in weights"
        :key="weight.token"
        :style="{ fontWeight: weight.fontWeight }"
      >
        {{ weight.token }}
      </li>
    </ul>

    <h2>Text sizes</h2>
    <ul class="sizes">
      <li
        v-for="size in sizes"
        :key="size.token"
        :style="{ fontSize: size.fontSize }"
      >
        {{ size.token }}
      </li>
    </ul>
  </section>
</template>

<style scoped>
.playground {
  padding: 1.5rem 0 2.5rem;
  color: var(--content-primary);
}

h2 {
  margin: 0 0 0.75rem;
  font-size: var(--text-size-section-title);
  font-weight: var(--font-weight-semibold);
}

.weights,
.sizes {
  margin: 0 0 1.5rem;
  padding: 0;
  list-style: none;
}

.weights li,
.sizes li {
  padding: 0.2rem 0;
}
</style>
