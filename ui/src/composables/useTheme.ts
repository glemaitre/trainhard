// Theme switcher — mirrors gravly's data-theme approach.
//
// Three modes: light / dark / system. In `system` we read the OS preference
// via `prefers-color-scheme` and listen for changes. The selected mode is
// persisted in localStorage; the *resolved* mode (light or dark) is written
// to <html data-theme="...">, which is what theme.css selectors target.

import { ref, watch } from "vue";

export type ThemeMode = "light" | "dark" | "system";
type ResolvedTheme = "light" | "dark";

const STORAGE_KEY = "trainhard-theme";

function readStoredMode(): ThemeMode {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === "light" || raw === "dark" || raw === "system") return raw;
  } catch {
    /* storage may be disabled */
  }
  return "system";
}

function systemPrefersDark(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-color-scheme: dark)").matches === true
  );
}

function resolve(mode: ThemeMode): ResolvedTheme {
  if (mode === "system") return systemPrefersDark() ? "dark" : "light";
  return mode;
}

function apply(resolved: ResolvedTheme) {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-theme", resolved);
}

// Module-level singleton: any component calling useTheme() shares the
// same ref, so the menu's selection updates everywhere instantly.
const mode = ref<ThemeMode>(readStoredMode());
const resolved = ref<ResolvedTheme>(resolve(mode.value));

apply(resolved.value);

watch(mode, (m) => {
  try {
    localStorage.setItem(STORAGE_KEY, m);
  } catch {
    /* ignore */
  }
  resolved.value = resolve(m);
  apply(resolved.value);
});

// Track OS pref changes so `system` mode follows them live.
if (typeof window !== "undefined" && window.matchMedia) {
  const mql = window.matchMedia("(prefers-color-scheme: dark)");
  const handler = () => {
    if (mode.value === "system") {
      resolved.value = resolve("system");
      apply(resolved.value);
    }
  };
  // addEventListener is the modern signature; addListener is the deprecated
  // fallback for older Safari. Both compile under lib-dom.
  if (mql.addEventListener) mql.addEventListener("change", handler);
  else mql.addListener(handler);
}

export function useTheme() {
  return { mode, resolved };
}
