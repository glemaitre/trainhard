<script setup lang="ts">
import { ref } from "vue";

withDefaults(
  defineProps<{
    label?: string;
  }>(),
  { label: "How to get your cookie" }
);

const open = ref(false);
</script>

<template>
  <div class="tp-cookie-help">
    <button type="button" class="help-toggle" :aria-expanded="open" @click="open = !open">
      <i class="fa-solid fa-circle-question" aria-hidden="true" />
      {{ label }}
      <i class="fa-solid fa-chevron-down" :class="{ expanded: open }" aria-hidden="true" />
    </button>
    <div v-if="open" class="help-box">
      <p class="help-intro">
        The cookie is <code>HttpOnly</code>, so <code>document.cookie</code> in the JS console won't
        show it — you must use the browser's DevTools UI.
      </p>
      <p class="help-section-title">Easiest path (works in any browser)</p>
      <ol>
        <li>
          Open
          <a href="https://app.trainingpeaks.com/" target="_blank" rel="noopener"
            >app.trainingpeaks.com</a
          >
          and confirm you are logged in (you should see your TrainingPeaks home page, not the login
          screen). Use a regular browser window, not Incognito/Private.
        </li>
        <li>
          Open DevTools (<code>Cmd+Opt+I</code> on macOS, <code>F12</code> on Windows/Linux) and
          switch to the <strong>Network</strong> tab.
        </li>
        <li>Reload the page (<code>Cmd+R</code> / <code>F5</code>).</li>
        <li>
          Click any request whose <strong>Domain</strong> column is
          <code>tpapi.trainingpeaks.com</code> (you can type <code>tpapi</code> in the filter box to
          narrow the list).
        </li>
        <li>
          In the right-hand panel, expand <strong>Request Headers</strong> and locate the
          <code>Cookie:</code> line. It contains many <code>key=value;</code> pairs.
        </li>
        <li>
          Find <code>Production_tpAuth=&lt;value&gt;;</code> — copy
          <strong>only the value</strong> (everything between <code>=</code> and the next
          <code>;</code>) and paste it below.
        </li>
      </ol>
      <p class="help-section-title">Alternative (Application tab)</p>
      <ol>
        <li>
          DevTools → <strong>Application</strong> tab → left sidebar <strong>Storage</strong> →
          <strong>Cookies</strong>.
        </li>
        <li>
          There are usually several entries (<code>.trainingpeaks.com</code>,
          <code>app.trainingpeaks.com</code>, <code>home.trainingpeaks.com</code>). Click each — the
          cookie is typically under <code>.trainingpeaks.com</code> (note the leading dot, which
          means it's shared across all subdomains). You can type <code>tpAuth</code> into the filter
          row above the cookie table to narrow it down.
        </li>
        <li>Copy the <strong>Value</strong> column for the <code>Production_tpAuth</code> row.</li>
      </ol>
      <p class="tp-hint">
        The cookie typically lasts about a week. Re-paste when sync starts failing with an auth
        error.
      </p>
    </div>
  </div>
</template>

<style scoped>
.tp-cookie-help {
  display: flex;
  flex-direction: column;
  gap: var(--numbers-10);

  .help-toggle {
    display: inline-flex;
    align-items: center;
    align-self: flex-start;
    padding: var(--numbers-6) var(--numbers-12);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    color: var(--content-secondary);
    cursor: pointer;
    font: inherit;
    font-size: var(--text-size-supporting);
    font-weight: var(--font-weight-semibold);
    gap: var(--numbers-6);
  }

  .help-toggle:hover {
    border-color: var(--color-brand);
    color: var(--color-brand);
  }

  .help-toggle .fa-chevron-down {
    font-size: var(--text-size-overline-sm);
    transition: transform 0.2s ease;
  }

  .help-toggle .fa-chevron-down.expanded {
    transform: rotate(180deg);
  }

  .help-box {
    padding: var(--numbers-10) var(--numbers-14);
    border: var(--stroke-width-md) solid var(--border-primary);
    border-radius: var(--radius-sm);
    background: var(--background-tertiary);
    color: var(--content-secondary);
    font-size: var(--text-size-supporting);
  }

  .help-box ol {
    padding-left: var(--numbers-20);
    margin: 0 0 var(--numbers-10);
  }

  .help-box li {
    margin-bottom: var(--numbers-6);
  }

  .help-box code {
    padding: var(--numbers-1) var(--numbers-4);
    border: var(--stroke-width-md) solid var(--border-muted);
    border-radius: var(--radius-sm);
    background: var(--background-primary);
    font-family: var(--font-family-mono);
    font-size: var(--text-size-caption);
  }

  .help-box a {
    color: var(--color-brand);
    text-decoration: underline;
  }

  .help-intro {
    margin: 0 0 var(--numbers-10);
    font-size: var(--text-size-compact);
  }

  .help-section-title {
    margin: var(--numbers-8) 0 var(--numbers-6);
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
    font-weight: var(--font-weight-bold);
    letter-spacing: var(--tracking-overline);
    text-transform: uppercase;
  }

  .tp-hint {
    margin: 0;
    color: var(--content-tertiary);
    font-size: var(--text-size-caption);
  }
}
</style>
