import { createApp, watch } from "vue";
import App from "./App.vue";
import { router } from "./router";
import { loadCurrentUser } from "./lib/auth";
import { applyChartDefaults } from "./lib/chartDefaults";
import { useTheme } from "./composables/useTheme";
import "leaflet/dist/leaflet.css";
import "simplebar-vue/dist/simplebar.min.css";
import "./styles/_theme.css";

const { resolved } = useTheme();
watch(resolved, applyChartDefaults, { immediate: true });

loadCurrentUser().finally(() => {
  createApp(App).use(router).mount("#app");
});
