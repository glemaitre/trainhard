import { createApp } from "vue";
import App from "./App.vue";
import { router } from "./router";
import { loadCurrentUser } from "./lib/auth";
import "leaflet/dist/leaflet.css";
import "simplebar-vue/dist/simplebar.min.css";
import "./styles/_theme.css";
import "./composables/useTheme";

loadCurrentUser().finally(() => {
  createApp(App).use(router).mount("#app");
});
