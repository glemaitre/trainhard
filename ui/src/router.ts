import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import {
  authReady,
  currentUser,
  defaultRouteForUser,
  loadCurrentUser,
  loginJustAttempted,
  requestLogin,
  resolveViewMode,
} from "./lib/auth";
import LandingView from "./views/LandingView.vue";
import AthletesView from "./views/AthletesView.vue";
import AthleteView from "./views/AthleteView.vue";
import WorkoutView from "./views/WorkoutView.vue";
import RegisterView from "./views/RegisterView.vue";
import AcceptInviteView from "./views/AcceptInviteView.vue";
import CoachProfileView from "./views/CoachProfileView.vue";
import WelcomeView from "./views/WelcomeView.vue";
import AccountView from "./views/AccountView.vue";
import PlannedSessionView from "./views/PlannedSessionView.vue";

const publicRouteNames = new Set(["register", "invite", "components"]);

const devOnlyRoutes: RouteRecordRaw[] = import.meta.env.DEV
  ? [
      {
        path: "/components",
        name: "components",
        component: () => import("./views/components/ComponentsView.vue"),
        meta: { workspace: true },
      },
    ]
  : [];

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    ...devOnlyRoutes,
    { path: "/", name: "landing", component: LandingView },
    { path: "/register", name: "register", component: RegisterView },
    { path: "/invite/:token", name: "invite", component: AcceptInviteView, props: true },
    { path: "/welcome", name: "welcome", component: WelcomeView },
    { path: "/account", name: "account", component: AccountView },
    { path: "/coach/profile", name: "coach-profile", component: CoachProfileView },
    { path: "/athletes", name: "athletes", component: AthletesView },
    {
      path: "/athletes/:athleteId",
      name: "athlete",
      component: AthleteView,
      props: true,
      meta: { workspace: true },
    },
    {
      path: "/workouts/:workoutId",
      name: "workout",
      component: WorkoutView,
      props: true,
      meta: { workspace: true },
    },
    {
      path: "/athletes/:athleteId/planned-workouts/:plannedId",
      name: "planned-session",
      component: PlannedSessionView,
      props: true,
      meta: { workspace: true },
    },
    {
      path: "/athletes/:athleteId/recovery/:date",
      name: "recovery-day",
      component: () => import("./views/RecoveryView.vue"),
      props: true,
      meta: { workspace: true },
    },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

router.beforeEach(async (to) => {
  if (!authReady.value) {
    await loadCurrentUser();
  }
  if (publicRouteNames.has(String(to.name))) {
    return true;
  }
  if (!currentUser.value) {
    // The landing route is only the fallback shown when the IDP was just tried, so
    // the guard does not bounce an anonymous visitor back to it in a loop.
    if (to.name === "landing" && loginJustAttempted()) {
      return true;
    }
    // No intermediate page: hand the browser straight to the identity provider.
    return requestLogin(`${window.location.origin}${to.fullPath}`) ? false : { name: "landing" };
  }

  const user = currentUser.value;
  if (user) {
    if (to.name === "landing") {
      return defaultRouteForUser(user);
    }
    if (!user.is_coach && !user.is_athlete) {
      return to.name === "welcome" ? true : { name: "welcome" };
    }
    if (to.name === "coach-profile" && !user.is_coach) {
      return defaultRouteForUser(user);
    }
    const mode = resolveViewMode(user);
    if (mode === "athlete") {
      if (to.name === "athletes") {
        if (user.owned_athlete_id) {
          return { name: "athlete", params: { athleteId: user.owned_athlete_id } };
        }
        return defaultRouteForUser(user);
      }
      if (to.name === "athlete") {
        const aid = String(to.params.athleteId ?? "");
        if (user.owned_athlete_id && aid !== user.owned_athlete_id) {
          return { name: "athlete", params: { athleteId: user.owned_athlete_id } };
        }
      }
    }
  }

  return true;
});
