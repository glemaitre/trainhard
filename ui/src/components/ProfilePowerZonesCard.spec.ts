import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ProfilePowerZonesCard from "./ProfilePowerZonesCard.vue";
import type { AthleteFtp } from "../lib/api";

const ftpData: AthleteFtp = {
  athlete_id: "a",
  start: null,
  end: null,
  period: "3m",
  ride_count: 3,
  fit_points: [],
  ftp_20min: 270,
  ftp_60min: 255,
  cp2: null,
  ftp_cp2: null,
  cp3: null,
  ftp_cp3: null,
  fit_min_s: 180,
  fit_max_s: 1200,
  cp_to_ftp_ratio: 0.96,
};

describe("ProfilePowerZonesCard", () => {
  it("renders stored FTP and MAP on the collapsed table", () => {
    const wrapper = mount(ProfilePowerZonesCard, {
      props: {
        storedFtp: 250,
        storedMap: 320,
        storedFtpSource: "manual",
        storedMapSource: "manual",
        ftpData: null,
        mapData: null,
        ftpLoading: false,
        mapLoading: false,
        ftpError: null,
        mapError: null,
        tpFtp: null,
        estimatePeriod: "3m",
      },
    });
    expect(wrapper.text()).toContain("FTP 250 W");
    expect(wrapper.text()).toContain("MAP 320 W");
    expect(wrapper.text()).toContain("Coggan");
    expect(wrapper.text()).toContain("Grappe");
  });

  it("emits save with the chosen estimators", async () => {
    const wrapper = mount(ProfilePowerZonesCard, {
      props: {
        storedFtp: null,
        storedMap: null,
        storedFtpSource: null,
        storedMapSource: null,
        ftpData,
        mapData: null,
        ftpLoading: false,
        mapLoading: false,
        ftpError: null,
        mapError: null,
        tpFtp: null,
        estimatePeriod: "3m",
      },
    });
    await wrapper.get(".more").trigger("click");
    await wrapper.get('[aria-label="Estimate window: Last 3 months"]').trigger("click");
    const periodItems = wrapper.findAll('[role="menuitem"]');
    await periodItems.find((item) => item.text() === "Last 6 months")!.trigger("click");
    expect(wrapper.emitted("update:estimatePeriod")?.[0]).toEqual(["6m"]);

    await wrapper.get('[aria-label^="FTP from"]').trigger("click");
    const ftpItems = wrapper.findAll('[role="menuitem"]');
    await ftpItems.find((item) => item.text().includes("20-min"))!.trigger("click");
    await wrapper.get(".save").trigger("click");
    expect(wrapper.emitted("save")?.[0]).toEqual([
      {
        ftp_watts: 270,
        map_watts: null,
        ftp_source: "ftp_20min",
        map_source: "estimate",
      },
    ]);
  });
});
