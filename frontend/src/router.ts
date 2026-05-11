import { createRouter, createWebHistory } from 'vue-router'
import AthletesView from './views/AthletesView.vue'
import AthleteView from './views/AthleteView.vue'
import WorkoutView from './views/WorkoutView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'athletes', component: AthletesView },
    { path: '/athletes/:athleteId', name: 'athlete', component: AthleteView, props: true },
    {
      path: '/workouts/:workoutId',
      name: 'workout',
      component: WorkoutView,
      props: true,
      meta: { sidebar: true },
    },
  ],
})
