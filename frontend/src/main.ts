import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import 'leaflet/dist/leaflet.css'
import './styles/theme.css'
// Side-effect import — applies the persisted theme before first paint.
import './composables/useTheme'

createApp(App).use(router).mount('#app')
