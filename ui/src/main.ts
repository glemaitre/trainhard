import { createApp, watch } from "vue";
import App from "./App.vue";
import { router } from "./router";
import { loadCurrentUser } from "./lib/auth";
import { applyChartDefaults } from "./lib/chartDefaults";
import { useTheme } from "./composables/useTheme";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/plus-jakarta-sans/400.css";
import "@fontsource/plus-jakarta-sans/500.css";
import "@fontsource/plus-jakarta-sans/600.css";
import "@fontsource/plus-jakarta-sans/700.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "@fontsource/jetbrains-mono/600.css";
import "@fontsource/saira-stencil-one/400.css";
import "@fortawesome/fontawesome-free/css/fontawesome.min.css";
import "@fortawesome/fontawesome-free/css/solid.min.css";
import "leaflet/dist/leaflet.css";
import "simplebar-vue/dist/simplebar.min.css";
import "./styles/_theme.css";

const { resolved } = useTheme();
watch(resolved, applyChartDefaults, { immediate: true });

loadCurrentUser().finally(() => {
  createApp(App).use(router).mount("#app");
});
