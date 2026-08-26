<script setup lang="ts">
import { RouterLink } from "vue-router";
import Simplebar from "simplebar-vue";

interface Feature {
  icon: string;
  title: string;
  body: string;
}

// Each card reflects something the app actually does today — no aspirational
// features. Icons match the in-app card headers so the visual language is
// continuous from landing to deep-dive.
const features: Feature[] = [
  {
    icon: "fa-cloud-arrow-down",
    title: "Sync from TrainingPeaks",
    body: "Cookie-based auth, no API key needed. Every athlete you coach, every workout, every FIT file lands in a local Postgres next to the app.",
  },
  {
    icon: "fa-chart-line",
    title: "Performance Manager",
    body: "Coggan’s fitness–fatigue model — CTL, ATL, TSB — with τ exposed and a forecast window that shows where you’re peaking, plateauing, or buried.",
  },
  {
    icon: "fa-bolt",
    title: "Power curve & MAP",
    body: "Best mean-maximal power per duration with sensor-spike filtering, plus MAP estimation from the Pinot & Grappe 2014 log-linear regression.",
  },
  {
    icon: "fa-stopwatch",
    title: "FTP, four ways",
    body: "P₂₀ × 0.95, P₆₀ direct, 2-parameter critical-power, 3-parameter Morton. Pick the method that fits your data, or override manually.",
  },
  {
    icon: "fa-layer-group",
    title: "Training zones",
    body: "Coggan and Grappe ESIE, power and heart rate, side by side. TP-synced FTP, manual overrides, or MAP-derived — whatever you anchor on.",
  },
  {
    icon: "fa-calendar-plus",
    title: "Planning",
    body: "Schedule workouts from twelve curated Grappe + Coggan templates. The forecast curve folds the plan into your PMC.",
  },
];
</script>

<template>
  <div class="landing">
    <section class="hero">
      <div class="hero-inner">
        <h1 class="hero-title"><span class="hash">#</span>TRAINHARD</h1>
        <p class="hero-tagline">Self-hosted cycling analytics built on your TrainingPeaks data.</p>
        <p class="hero-lede">
          trainhard pulls every workout, FIT file, and athlete setting from a coach’s TrainingPeaks
          account into a Postgres database that lives next to the app — then layers a coach-grade
          analysis surface on top: fitness–fatigue, power-duration curves, MAP and FTP estimation,
          training zones, and a calendar to plan ahead.
        </p>
        <div class="hero-cta">
          <RouterLink to="/athletes" class="btn btn-primary">
            Open the app
            <i class="fa-solid fa-arrow-right" aria-hidden="true" />
          </RouterLink>
          <a href="#features" class="btn btn-secondary">What’s inside</a>
        </div>
      </div>
    </section>

    <section id="features" class="features">
      <div class="features-inner">
        <h2 class="section-title">What’s inside</h2>
        <div class="feature-grid">
          <article v-for="f in features" :key="f.title" class="feature-card">
            <i :class="['fa-solid', f.icon, 'feature-icon']" aria-hidden="true" />
            <h3 class="feature-title">{{ f.title }}</h3>
            <p class="feature-body">{{ f.body }}</p>
          </article>
        </div>
      </div>
    </section>

    <section class="quickstart">
      <div class="quickstart-inner">
        <h2 class="section-title">Quick start</h2>
        <p class="quickstart-lede">
          The whole stack is wired through <code>pixi</code> — no system Postgres or Node required.
        </p>
        <Simplebar class="code-scroll">
          <pre
            class="code-block"
          ><code>pixi install                       <span class="comment"># env from pixi.lock</span>
pixi run db-setup                  <span class="comment"># init local Postgres + schema</span>
pixi run trainhard sync --cookie "&lt;Production_tpAuth&gt;" --all \
  --start 2026-01-01 --end 2026-12-31   <span class="comment"># pull every coached athlete</span>
pixi run api &amp;                    <span class="comment"># FastAPI on :8000</span>
pixi run frontend                  <span class="comment"># web UI on :5173</span></code></pre>
        </Simplebar>
        <p class="hint">
          Connect TrainingPeaks at
          <RouterLink to="/coach/profile">/coach/profile</RouterLink>
          after signing in. See <code>.env.example</code> for JWT and encryption keys.
        </p>
      </div>
    </section>

    <footer class="landing-foot">
      <p>
        <i class="fa-solid fa-shield-halved" aria-hidden="true" />
        Local data only — your athletes’ files never leave the machine.
      </p>
    </footer>
  </div>
</template>

<style scoped>
.landing {
  display: flex;
  flex-direction: column;
  background: var(--background-primary);
  color: var(--content-primary);
}

.hero {
  padding: var(--numbers-60) var(--numbers-24) var(--numbers-72);
  background: var(--background-brand-gradient);
  color: var(--content-inverse);
}

.hero-inner {
  display: flex;
  max-width: 880px;
  flex-direction: column;
  align-items: center;
  margin: 0 auto;
  gap: var(--numbers-16);
  text-align: center;
}

.hero-title {
  margin: 0;
  font-family: var(--font-family-display);
  font-size: var(--text-size-hero-title);
  letter-spacing: var(--tracking-brand);
  line-height: var(--line-height-none);
  text-transform: uppercase;
}

.hash {
  margin-right: 0.04em;
}

.hero-tagline {
  margin: 0;
  font-size: var(--text-size-hero-subtitle);
  font-weight: var(--font-weight-medium);
  opacity: 0.95;
}

.hero-lede {
  max-width: 720px;
  margin: 0;
  color: var(--content-inverse-subtle);
  font-size: var(--text-size-base);
  line-height: var(--line-height-relaxed);
}

.hero-cta {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: var(--numbers-8);
  gap: var(--numbers-10);
}

.btn {
  display: inline-flex;
  align-items: center;
  padding: var(--numbers-10) var(--numbers-18);
  border: var(--stroke-width-md) solid transparent;
  border-radius: var(--radius-md);
  cursor: pointer;
  font: inherit;
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
  gap: var(--numbers-8);
  text-decoration: none;
  transition:
    filter 0.12s ease,
    background 0.12s ease;
}

.btn-primary {
  background: var(--background-inverse);
  color: var(--color-brand);
}

.btn-primary:hover {
  filter: brightness(0.95);
  text-decoration: none;
}

.btn-secondary {
  border-color: var(--border-inverse-muted);
  background: var(--background-inverse-subtle);
  color: var(--content-inverse);
}

.btn-secondary:hover {
  background: var(--background-inverse-hover);
  text-decoration: none;
}

.features {
  padding: var(--numbers-56) var(--numbers-24);
  background: var(--background-primary);
}

.features-inner {
  max-width: 1100px;
  margin: 0 auto;
}

.section-title {
  margin: 0 0 var(--numbers-24);
  color: var(--content-primary);
  font-size: var(--text-size-responsive-title);
  font-weight: var(--font-weight-bold);
  text-align: center;
}

.feature-grid {
  display: grid;
  gap: var(--numbers-16);
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}

.feature-card {
  display: flex;
  flex-direction: column;
  padding: var(--numbers-20) var(--numbers-18);
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--numbers-12);
  background: var(--background-card);
  box-shadow: var(--shadow-card);
  gap: var(--numbers-9);
}

.feature-icon {
  display: inline-flex;
  width: var(--numbers-36);
  height: var(--numbers-36);
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--background-brand-muted);
  color: var(--color-brand);
  font-size: var(--text-size-display-sm);
}

.feature-title {
  margin: 0;
  font-size: var(--text-size-feature);
  font-weight: var(--font-weight-semibold);
}

.feature-body {
  margin: 0;
  color: var(--content-secondary);
  font-size: var(--text-size-body);
  line-height: var(--line-height-body);
}

.quickstart {
  padding: var(--numbers-48) var(--numbers-24) var(--numbers-56);
  border-top: var(--stroke-width-md) solid var(--border-muted);
  border-bottom: var(--stroke-width-md) solid var(--border-muted);
  background: var(--background-secondary);
}

.quickstart-inner {
  max-width: 880px;
  margin: 0 auto;
}

.quickstart-lede {
  margin: 0 0 var(--numbers-20);
  color: var(--content-secondary);
  font-size: var(--text-size-card-title);
  text-align: center;
}

.code-scroll {
  max-width: 100%;
  border: var(--stroke-width-md) solid var(--border-primary);
  border-radius: var(--numbers-10);
  background: var(--background-primary);
}

.code-block {
  width: max-content;
  min-width: 100%;
  padding: var(--numbers-16) var(--numbers-18);
  margin: 0;
  color: var(--content-primary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-control);
  line-height: var(--line-height-code);
}

.code-block .comment {
  color: var(--content-tertiary);
}

.hint {
  margin: var(--numbers-14) 0 0;
  color: var(--content-tertiary);
  font-size: var(--text-size-supporting);
  text-align: center;
}

.hint code,
.quickstart-lede code {
  padding: var(--numbers-1) var(--numbers-4);
  border-radius: var(--numbers-4);
  background: var(--background-tertiary);
  color: var(--content-primary);
  font-family: var(--font-family-mono);
  font-size: var(--text-size-code-relative);
}

.landing-foot {
  padding: var(--numbers-24) var(--numbers-24) var(--numbers-32);
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
  text-align: center;
}

.landing-foot p {
  display: inline-flex;
  align-items: center;
  margin: 0;
  gap: var(--numbers-8);
}

@media (width <= 640px) {
  .hero {
    padding: var(--numbers-40) var(--numbers-16) var(--numbers-48);
  }

  .features,
  .quickstart {
    padding-right: var(--numbers-16);
    padding-left: var(--numbers-16);
  }
}
</style>
