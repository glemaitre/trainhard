import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { api, type Athlete } from "../lib/api";
import {
  currentUser,
  defaultRouteForUser,
  logout,
  resolveViewMode,
  setViewMode,
  startLogin,
  type ViewMode,
} from "../lib/auth";

/** Shell state for App.vue — API and auth live here, not in components. */
export function useAppShell() {
  const router = useRouter();
  const athletes = ref<Athlete[] | null>(null);
  const athletesLoading = ref(false);
  const athletesError = ref<string | null>(null);

  const shellViewMode = computed(() =>
    currentUser.value ? resolveViewMode(currentUser.value) : "athlete"
  );

  async function ensureRoster() {
    if (athletes.value !== null || athletesLoading.value) return;
    athletesLoading.value = true;
    athletesError.value = null;
    try {
      athletes.value = await api.athletes();
    } catch (e) {
      athletesError.value = (e as Error).message;
    } finally {
      athletesLoading.value = false;
    }
  }

  function onLogout() {
    void (async () => {
      await logout();
      athletes.value = null;
      // Not the login route: it bounces straight back to the IDP, which reads as
      // "nothing happened" right after signing out.
      await router.push({ name: "landing" });
    })();
  }

  function onSignIn() {
    startLogin(`${window.location.origin}${router.currentRoute.value.fullPath}`);
  }

  async function onViewMode(next: ViewMode) {
    setViewMode(next);
    const user = currentUser.value;
    if (user) await router.replace(defaultRouteForUser(user));
  }

  watch(
    () => currentUser.value?.is_coach,
    (isCoach) => {
      if (isCoach) void ensureRoster();
      else athletes.value = null;
    }
  );

  return {
    currentUser,
    shellViewMode,
    athletes,
    athletesLoading,
    athletesError,
    ensureRoster,
    onLogout,
    onSignIn,
    onViewMode,
  };
}
