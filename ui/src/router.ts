import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import {
  authReady,
  currentUser,
  defaultRouteForUser,
  getToken,
  loadCurrentUser,
  resolveViewMode,
} from "./lib/auth";
import LandingView from "./views/LandingView.vue";
import AthletesView from "./views/AthletesView.vue";
import AthleteView from "./views/AthleteView.vue";
import WorkoutView from "./views/WorkoutView.vue";
import LoginView from "./views/LoginView.vue";
import RegisterView from "./views/RegisterView.vue";
import AcceptInviteView from "./views/AcceptInviteView.vue";
import CoachProfileView from "./views/CoachProfileView.vue";
import PlannedSessionView from "./views/PlannedSessionView.vue";

const publicRouteNames = new Set(["landing", "login", "register", "invite", "components"]);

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
    { path: "/login", name: "login", component: LoginView },
    { path: "/register", name: "register", component: RegisterView },
    { path: "/invite/:token", name: "invite", component: AcceptInviteView, props: true },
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
  ],
});

router.beforeEach(async (to) => {
  if (!authReady.value && getToken()) {
    await loadCurrentUser();
  }
  if (publicRouteNames.has(String(to.name))) {
    return true;
  }
  if (!getToken()) {
    return { name: "login", query: { redirect: to.fullPath } };
  }
  if (!authReady.value) {
    await loadCurrentUser();
  }
  if (!getToken()) {
    return { name: "login", query: { redirect: to.fullPath } };
  }

  const user = currentUser.value;
  if (user) {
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
