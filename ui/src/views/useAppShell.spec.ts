import { mount } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authReady, currentUser } from "../lib/auth";
import { router } from "../router";
import { useAppShell } from "./useAppShell";

describe("useAppShell", () => {
  beforeEach(async () => {
    sessionStorage.clear();
    authReady.value = true;
    currentUser.value = {
      id: "user-1",
      email: "dev@trainhard.local",
      first_name: null,
      last_name: null,
      email_verified: false,
      is_coach: true,
      is_athlete: false,
      owned_athlete_id: null,
      coach_athlete_ids: [],
    };
    await router.push("/athletes");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    currentUser.value = null;
    authReady.value = false;
  });

  it("sends a user who signs out to the identity provider, not the fallback card", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { origin: "http://localhost:5173", assign });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ status: 204, ok: true }));
    sessionStorage.setItem("trainhard.lastLoginAttempt", String(Date.now()));
    let shell!: ReturnType<typeof useAppShell>;
    const Host = defineComponent({
      setup() {
        shell = useAppShell();
        return () => h("div");
      },
    });
    const wrapper = mount(Host, { global: { plugins: [router] } });

    shell.onLogout();

    await vi.waitFor(() => expect(assign).toHaveBeenCalledTimes(1));
    expect(String(assign.mock.calls[0][0])).toContain("/api/auth/login?");
    expect(String(assign.mock.calls[0][0])).toContain(encodeURIComponent("http://localhost:5173/"));
    wrapper.unmount();
  });
});
