<script setup lang="ts">
import { RouterLink } from 'vue-router'
import Simplebar from 'simplebar-vue'

interface Feature {
  icon: string
  title: string
  body: string
}

// Each card reflects something the app actually does today — no aspirational
// features. Icons match the in-app card headers so the visual language is
// continuous from landing to deep-dive.
const features: Feature[] = [
  {
    icon: 'fa-cloud-arrow-down',
    title: 'Sync from TrainingPeaks',
    body:
      'Cookie-based auth, no API key needed. Every athlete you coach, every workout, every FIT file lands in a local Postgres next to the app.',
  },
  {
    icon: 'fa-chart-line',
    title: 'Performance Manager',
    body:
      'Coggan’s fitness–fatigue model — CTL, ATL, TSB — with τ exposed and a forecast window that shows where you’re peaking, plateauing, or buried.',
  },
  {
    icon: 'fa-bolt',
    title: 'Power curve & MAP',
    body:
      'Best mean-maximal power per duration with sensor-spike filtering, plus MAP estimation from the Pinot & Grappe 2014 log-linear regression.',
  },
  {
    icon: 'fa-stopwatch',
    title: 'FTP, four ways',
    body:
      'P₂₀ × 0.95, P₆₀ direct, 2-parameter critical-power, 3-parameter Morton. Pick the method that fits your data, or override manually.',
  },
  {
    icon: 'fa-layer-group',
    title: 'Training zones',
    body:
      'Coggan and Grappe ESIE, power and heart rate, side by side. TP-synced FTP, manual overrides, or MAP-derived — whatever you anchor on.',
  },
  {
    icon: 'fa-calendar-plus',
    title: 'Planning',
    body:
      'Schedule workouts from twelve curated Grappe + Coggan templates. The forecast curve folds the plan into your PMC.',
  },
]
</script>

<template>
  <div class="landing">
    <section class="hero">
      <div class="hero-inner">
        <h1 class="hero-title">
          <span class="hash">#</span>TRAINHARD
        </h1>
        <p class="hero-tagline">
          Self-hosted cycling analytics built on your TrainingPeaks data.
        </p>
        <p class="hero-lede">
          trainhard pulls every workout, FIT file, and athlete setting from a
          coach’s TrainingPeaks account into a Postgres database that lives
          next to the app — then layers a coach-grade analysis surface on
          top: fitness–fatigue, power-duration curves, MAP and FTP
          estimation, training zones, and a calendar to plan ahead.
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
          <article
            v-for="f in features"
            :key="f.title"
            class="feature-card"
          >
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
          The whole stack is wired through <code>pixi</code> — no system
          Postgres or Node required.
        </p>
        <Simplebar class="code-scroll">
          <pre class="code-block"><code>pixi install                       <span class="comment"># env from pixi.lock</span>
pixi run db-setup                  <span class="comment"># init local Postgres + schema</span>
pixi run trainhard sync --cookie "&lt;Production_tpAuth&gt;" --all \
  --start 2026-01-01 --end 2026-12-31   <span class="comment"># pull every coached athlete</span>
pixi run api &amp;                    <span class="comment"># FastAPI on :8000</span>
pixi run frontend                  <span class="comment"># web UI on :5173</span></code></pre>
        </Simplebar>
        <p class="hint">
          Connect TrainingPeaks at
          <RouterLink to="/coach/profile">/coach/profile</RouterLink>
          after signing in. See <code>.env.example</code> for JWT and encryption
          keys.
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
  background: var(--background-brand-gradient);
  color: var(--content-inverse);
  padding: 4rem 1.5rem 4.5rem;
}
.hero-inner {
  max-width: 880px;
  margin: 0 auto;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1rem;
}
.hero-title {
  font-family: var(--font-family-display);
  font-size: var(--text-size-hero-title);
  letter-spacing: var(--tracking-brand);
  text-transform: uppercase;
  margin: 0;
  line-height: var(--line-height-none);
}
.hash {
  margin-right: 0.04em;
}
.hero-tagline {
  font-size: var(--text-size-hero-subtitle);
  font-weight: var(--font-weight-medium);
  margin: 0;
  opacity: 0.95;
}
.hero-lede {
  font-size: var(--text-size-base);
  line-height: var(--line-height-relaxed);
  margin: 0;
  max-width: 720px;
  color: var(--content-inverse-subtle);
}
.hero-cta {
  display: flex;
  gap: 0.65rem;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 0.5rem;
}
.btn {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font: inherit;
  font-size: var(--text-size-card-title);
  font-weight: var(--font-weight-semibold);
  padding: 0.65rem 1.1rem;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  cursor: pointer;
  text-decoration: none;
  transition: filter 0.12s ease, background 0.12s ease;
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
  background: var(--background-inverse-subtle);
  color: var(--content-inverse);
  border-color: var(--border-inverse-muted);
}
.btn-secondary:hover {
  background: var(--background-inverse-hover);
  text-decoration: none;
}

.features {
  padding: 3.5rem 1.5rem;
  background: var(--background-primary);
}
.features-inner {
  max-width: 1100px;
  margin: 0 auto;
}
.section-title {
  margin: 0 0 1.5rem;
  font-size: var(--text-size-responsive-title);
  font-weight: var(--font-weight-bold);
  color: var(--content-primary);
  text-align: center;
}
.feature-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 1rem;
}
.feature-card {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  background: var(--background-card);
  border: 1px solid var(--border-primary);
  border-radius: 12px;
  padding: 1.2rem 1.1rem;
  box-shadow: var(--shadow-card);
}
.feature-icon {
  font-size: var(--text-size-display-sm);
  color: var(--color-brand);
  width: 2.2rem;
  height: 2.2rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--background-brand-muted);
}
.feature-title {
  margin: 0;
  font-size: var(--text-size-feature);
  font-weight: var(--font-weight-semibold);
}
.feature-body {
  margin: 0;
  font-size: var(--text-size-body);
  line-height: var(--line-height-body);
  color: var(--content-secondary);
}

.quickstart {
  padding: 3rem 1.5rem 3.5rem;
  background: var(--background-secondary);
  border-top: 1px solid var(--border-muted);
  border-bottom: 1px solid var(--border-muted);
}
.quickstart-inner {
  max-width: 880px;
  margin: 0 auto;
}
.quickstart-lede {
  text-align: center;
  margin: 0 0 1.25rem;
  color: var(--content-secondary);
  font-size: var(--text-size-card-title);
}
.code-scroll {
  max-width: 100%;
  background: var(--background-primary);
  border: 1px solid var(--border-primary);
  border-radius: 10px;
}
.code-block {
  width: max-content;
  min-width: 100%;
  margin: 0;
  padding: 1rem 1.15rem;
  font-family: var(--font-family-mono);
  font-size: var(--text-size-control);
  line-height: var(--line-height-code);
  color: var(--content-primary);
}
.code-block .comment {
  color: var(--content-tertiary);
}
.hint {
  margin: 0.9rem 0 0;
  text-align: center;
  font-size: var(--text-size-supporting);
  color: var(--content-tertiary);
}
.hint code,
.quickstart-lede code {
  font-family: var(--font-family-mono);
  font-size: var(--text-size-code-relative);
  padding: 0.05rem 0.3rem;
  border-radius: 4px;
  background: var(--background-tertiary);
  color: var(--content-primary);
}

.landing-foot {
  padding: 1.5rem 1.5rem 2rem;
  text-align: center;
  color: var(--content-tertiary);
  font-size: var(--text-size-control);
}
.landing-foot p {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

@media (max-width: 640px) {
  .hero {
    padding: 2.5rem 1rem 3rem;
  }
  .features,
  .quickstart {
    padding-left: 1rem;
    padding-right: 1rem;
  }
}
</style>
