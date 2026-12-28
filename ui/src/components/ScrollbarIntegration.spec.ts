import { mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import CalendarPanel from "./CalendarPanel.vue";
import LapTable from "./LapTable.vue";
import TemplatePickerModal from "./TemplatePickerModal.vue";
import dropdownSource from "./DropdownMenu.vue?raw";
import forecastingCalendarSource from "./ForecastingCalendar.vue?raw";
import themeSource from "../styles/_theme.css?raw";

const wrappers: VueWrapper[] = [];

function remember(wrapper: VueWrapper): VueWrapper {
  wrappers.push(wrapper);
  return wrapper;
}

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
});

describe("scrollbar integrations", () => {
  it("uses brand tokens and inherits native scrollbar colors from the root", () => {
    expect(themeSource).toContain("--scrollbar-thumb: var(--color-brand);");
    expect(themeSource).toContain("--scrollbar-thumb-hover: var(--color-brand-hover);");
    expect(themeSource).toMatch(
      /:root\s*\{[^}]*scrollbar-color:\s*var\(--scrollbar-thumb\)\s+var\(--scrollbar-track\);[^}]*\}/
    );
  });

  it("uses SimpleBar for the drawer and horizontal content regions", () => {
    remember(
      mount(TemplatePickerModal, {
        props: {
          open: true,
          day: "2026-08-22",
          loadTemplates: vi.fn().mockResolvedValue([]),
          createPlanned: vi.fn().mockResolvedValue(undefined),
        },
        attachTo: document.body,
      })
    );
    const laps = remember(mount(LapTable, { props: { laps: [] } }));

    expect(document.body.querySelector(".scroller")?.getAttribute("data-simplebar")).toBeDefined();
    expect(laps.get(".table-wrap").attributes("data-simplebar")).toBeDefined();
  });

  it("uses SimpleBar for the weekly calendar table", () => {
    const calendar = remember(
      mount(CalendarPanel, {
        props: {
          athleteId: "athlete-1",
          mode: "weeks",
          loadWorkouts: vi.fn().mockResolvedValue([]),
          loadPmc: vi.fn().mockResolvedValue({
            athlete_id: "athlete-1",
            start: null,
            end: null,
            period: null,
            tau_ctl: 42,
            tau_atl: 7,
            ride_count: 0,
            forecast_start: null,
            forecast_days: 0,
            points: [],
          }),
        },
        global: { stubs: { RouterLink: true } },
      })
    );

    expect(calendar.get(".weeks-table-wrap").attributes("data-simplebar")).toBeDefined();
  });

  it("keeps intrinsic-width dropdowns native and brand styled", () => {
    expect(dropdownSource).not.toContain("from 'simplebar-vue'");
    expect(dropdownSource).toContain(
      "scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track)"
    );
    expect(dropdownSource).toContain(".dropdown-body::-webkit-scrollbar-thumb");
  });

  it("brand styles the native scrollers of the forecasting calendar", () => {
    expect(forecastingCalendarSource).toContain(
      "scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track)"
    );
    expect(forecastingCalendarSource).toContain(".grid-scroll::-webkit-scrollbar-thumb");
    expect(forecastingCalendarSource).toContain(".chips::-webkit-scrollbar-thumb");
  });
});
