import { describe, expect, it } from "vitest";
import type {
  AthleteDetail,
  EffectiveThreshold,
  EffectiveThresholds,
  HrZoneReference,
  PowerZoneReference,
  ZoneGroup,
} from "./api";
import {
  buildHrZones,
  buildPhysiologicalDomains,
  buildPowerZones,
  defaultGroup,
  fmtComputedZoneHr,
  fmtComputedZonePower,
  fmtZonePower,
  HR_ZONE_REFERENCE_LABELS,
  heartRateZoneRowsFromMax,
  hrAnchorsFromAthlete,
  hrAnchorsFromEffective,
  hrZonesToRows,
  isHrConventionConfigured,
  isPowerConventionConfigured,
  normalizeHrZoneReference,
  normalizePowerZoneReference,
  POWER_ZONE_REFERENCE_LABELS,
  POWER_ZONE_ROWS,
  powerAnchorsFromAthlete,
  powerAnchorsFromEffective,
  powerZoneRowsFromMap,
  powerZonesToRows,
  resolveEffectiveHrReference,
  resolveEffectivePowerReference,
  resolveHrZones,
  resolvePowerZones,
  sortedZoneRows,
  zoneSpec,
  zoneWattBounds,
  ZONE_COLOR_TOKENS,
} from "./zones";

function makeAthlete(overrides: Partial<AthleteDetail> = {}): AthleteDetail {
  return {
    athlete_id: "athlete-1",
    tp_athlete_id: null,
    tp_connected_by: null,
    polar_configured: false,
    polar_user_id: null,
    polar_connected_at: null,
    polar_last_synced_at: null,
    first_name: "Test",
    last_name: "Athlete",
    email: null,
    workout_count: 0,
    settings: null,
    settings_synced_at: null,
    last_workout_synced_at: null,
    ftp_watts: null,
    map_watts: null,
    ftp_source: null,
    map_source: null,
    hr_max_bpm: null,
    hr_source: null,
    weight_kg: null,
    weight_source: null,
    thresholds_updated_at: null,
    can_manage_integrations: false,
    integrations_requested_at: null,
    ...overrides,
  };
}

function makeEffective(overrides: Partial<EffectiveThresholds> = {}): EffectiveThresholds {
  return { ftp: null, map: null, hr_max: null, weight_kg: null, ...overrides };
}

function threshold(value: number | null): EffectiveThreshold {
  return { value, source: "manual", effective_on: "2026-01-01" };
}

const POWER_ANCHORS = {
  ftp: 250,
  map: 400,
  lt1: 200,
  lt2: 300,
  vt1: 180,
  vt2: 280,
};

const HR_ANCHORS = {
  hrMax: 200,
  lthr: 170,
  lt1Hr: 150,
  lt2Hr: 180,
  vt1Hr: 145,
  vt2Hr: 175,
};

describe("legacy zone helpers", () => {
  it("prefers the default TrainingPeaks group and handles empty groups", () => {
    const groups: ZoneGroup[] = [
      { workoutTypeId: 2, zones: [] },
      { workoutTypeId: 0, zones: [{ minimum: 0, maximum: 100, label: "Z1" }] },
    ];
    expect(defaultGroup(groups)?.workoutTypeId).toBe(0);
    expect(defaultGroup([])).toBeNull();
  });

  it("sorts rows without mutating the input", () => {
    const zones = [
      { minimum: 200, maximum: 250, label: "Z2" },
      { minimum: 100, maximum: 200, label: "Z1" },
    ];
    expect(sortedZoneRows(zones).map((zone) => zone.label)).toEqual(["Z1", "Z2"]);
    expect(zones[0].label).toBe("Z2");
  });

  it("builds legacy absolute ESIE power and HR rows", () => {
    const power = powerZoneRowsFromMap(400);
    expect(power).toHaveLength(7);
    expect(power[0]).toMatchObject({ minimum: 0, maximum: 200 });
    expect(power[6]).toMatchObject({ minimum: 720, maximum: 0 });

    const hr = heartRateZoneRowsFromMax(200);
    expect(hr).toHaveLength(5);
    expect(hr[0]).toMatchObject({ minimum: 0, maximum: 150 });
    expect(hr[4]).toMatchObject({ minimum: 192, maximum: 200 });
  });

  it("keeps Coggan bounds and W/W/kg formatting unchanged", () => {
    const tempo = POWER_ZONE_ROWS[2].coggan;
    expect(zoneWattBounds(tempo, 250).min).toBeCloseTo(190);
    expect(zoneWattBounds(tempo, 250).max).toBeCloseTo(225);
    expect(fmtZonePower(tempo, 250)).toBe("190–225 W");
    expect(fmtZonePower(POWER_ZONE_ROWS[0].coggan, 250)).toBe("<138 W");
    expect(fmtZonePower(tempo, 250, true, 50)).toBe("3.80–4.50 W/kg");
  });
});

describe("zone references", () => {
  it("normalizes legacy, unknown, and null references to ESIE", () => {
    expect(normalizePowerZoneReference("grappe")).toBe("esie");
    expect(normalizePowerZoneReference("unknown")).toBe("esie");
    expect(normalizePowerZoneReference(null)).toBe("esie");
    expect(normalizePowerZoneReference("lactate")).toBe("lactate");
    expect(normalizeHrZoneReference("grappe")).toBe("esie");
    expect(normalizeHrZoneReference(undefined)).toBe("esie");
    expect(normalizeHrZoneReference("unknown")).toBe("esie");
    expect(normalizeHrZoneReference("ventilatory")).toBe("ventilatory");
  });

  it("keeps row.grappe and accepts both legacy and ESIE zoneSpec aliases", () => {
    expect(POWER_ZONE_ROWS[0].grappe.key).toBe("I1");
    expect(zoneSpec(POWER_ZONE_ROWS[0], "grappe")).toBe(POWER_ZONE_ROWS[0].grappe);
    expect(zoneSpec(POWER_ZONE_ROWS[0], "esie")).toBe(POWER_ZONE_ROWS[0].grappe);
  });

  it("exports human-readable reference labels", () => {
    expect(POWER_ZONE_REFERENCE_LABELS).toEqual({
      coggan: "Coggan (FTP)",
      esie: "ESIE (MAP)",
      lactate: "Lactate (LT1/LT2)",
      ventilatory: "Ventilatory (VT1/VT2)",
    });
    expect(HR_ZONE_REFERENCE_LABELS).toEqual({
      esie: "ESIE (%HRmax)",
      coggan: "Coggan (%LTHR)",
      lactate: "Lactate (LT1/LT2)",
      ventilatory: "Ventilatory (VT1/VT2)",
    });
  });

  it("requires finite positive anchors and strictly ordered pairs", () => {
    const powerRefs: PowerZoneReference[] = ["coggan", "esie", "lactate", "ventilatory"];
    const hrRefs: HrZoneReference[] = ["esie", "coggan", "lactate", "ventilatory"];
    for (const ref of powerRefs) expect(isPowerConventionConfigured(ref, {})).toBe(false);
    for (const ref of hrRefs) expect(isHrConventionConfigured(ref, {})).toBe(false);

    expect(isPowerConventionConfigured("coggan", { ftp: Number.POSITIVE_INFINITY })).toBe(false);
    expect(isPowerConventionConfigured("lactate", { lt1: 200, lt2: 200 })).toBe(false);
    expect(isPowerConventionConfigured("lactate", { lt1: 200, lt2: 300 })).toBe(true);
    expect(isPowerConventionConfigured("ventilatory", { vt1: Number.NaN, vt2: 300 })).toBe(false);
    expect(isHrConventionConfigured("coggan", { lthr: 170 })).toBe(true);
    expect(isHrConventionConfigured("lactate", { lt1Hr: 180, lt2Hr: 170 })).toBe(false);
    expect(isHrConventionConfigured("ventilatory", { vt1Hr: 145, vt2Hr: 175 })).toBe(true);
  });
});

describe("computed power zones", () => {
  it("builds seven Coggan FTP zones with W and W/kg formatting", () => {
    const zones = buildPowerZones("coggan", POWER_ANCHORS);
    expect(zones.map((zone) => zone.key)).toEqual(["Z1", "Z2", "Z3", "Z4", "Z5", "Z6", "Z7"]);
    expect(zones[0]).toMatchObject({
      minWatts: null,
      maxWatts: 137.5,
      colorToken: ZONE_COLOR_TOKENS[0],
    });
    expect(zones[6]).toMatchObject({ minWatts: 375, maxWatts: null, pctLabel: "Max" });
    expect(zones[2].pctLabel).toContain("FTP");
    expect(fmtComputedZonePower(zones[2])).toBe("190–225 W");
    expect(fmtComputedZonePower(zones[2], true, 50)).toBe("3.80–4.50 W/kg");
    expect(fmtComputedZonePower(zones[2], true, null)).toBe("190–225 W");
  });

  it("builds seven ESIE MAP zones with English and French names", () => {
    const zones = buildPowerZones("esie", POWER_ANCHORS);
    expect(zones.map((zone) => zone.key)).toEqual(["I1", "I2", "I3", "I4", "I5", "I6", "I7"]);
    expect(zones[0]).toMatchObject({
      label: "Recovery",
      frenchName: "Récupération",
      englishName: "Recovery",
      maxWatts: 200,
    });
    expect(zones[1].label).toBe("Fundamental Endurance");
    expect(zones[2].pctLabel).toContain("MAP");
    expect(fmtComputedZonePower(zones[0])).toBe("<200 W");
    expect(fmtComputedZonePower(zones[0], true, 50)).toBe("<4.00 W/kg");
  });

  it.each([
    { ref: "lactate" as const, weight: 80, watts: "160–200 W", perKg: "2.00–2.50 W/kg" },
    { ref: "ventilatory" as const, weight: 60, watts: "144–180 W", perKg: "2.40–3.00 W/kg" },
  ])("builds $ref zones with W and W/kg formatting", ({ ref, weight, watts, perKg }) => {
    const zones = buildPowerZones(ref, POWER_ANCHORS);
    expect(zones).toHaveLength(6);
    expect(fmtComputedZonePower(zones[1])).toBe(watts);
    expect(fmtComputedZonePower(zones[1], true, weight)).toBe(perKg);
  });

  it("uses exact lactate bounds, labels, and four domain summaries when MAP is usable", () => {
    const zones = buildPowerZones("lactate", POWER_ANCHORS);
    expect(zones.map((zone) => zone.key)).toEqual(["Z1", "Z2", "Z3", "Z4", "Z5", "Z6"]);
    expect(zones[0].maxWatts).toBeCloseTo(160);
    expect(zones[1].minWatts).toBeCloseTo(160);
    expect(zones[1].maxWatts).toBeCloseTo(200);
    expect(zones[2].minWatts).toBeCloseTo(200);
    expect(zones[2].maxWatts).toBeCloseTo(279);
    expect(zones[3].minWatts).toBeCloseTo(279);
    expect(zones[3].maxWatts).toBeCloseTo(306);
    expect(zones[4].minWatts).toBeCloseTo(306);
    expect(zones[4].maxWatts).toBeCloseTo(400);
    expect(zones[5]).toMatchObject({ minWatts: 400, maxWatts: null, domain: "Extreme" });
    expect(zones.map((zone) => zone.pctLabel)).toEqual([
      "<80% LT1",
      "80–100% LT1",
      "LT1–93% LT2",
      "93–102% LT2",
      "102% LT2–MAP",
      ">MAP",
    ]);

    const domains = buildPhysiologicalDomains("lactate", POWER_ANCHORS);
    expect(domains.map((domain) => domain.domain)).toEqual([
      "Moderate",
      "Heavy",
      "Severe",
      "Extreme",
    ]);
    expect(domains.map((domain) => domain.pctLabel)).toEqual([
      "<LT1",
      "LT1–LT2",
      "LT2–MAP",
      ">MAP",
    ]);
    expect(domains[0].maxWatts).toBeCloseTo(200);
    expect(domains[1]).toMatchObject({ minWatts: 200, maxWatts: 300 });
    expect(domains[2]).toMatchObject({ minWatts: 300, maxWatts: 400 });
    expect(domains[3]).toMatchObject({ minWatts: 400, maxWatts: null });
  });

  it.each([
    { ref: "lactate" as const, map: null, t2: 300, t2Name: "LT2" },
    { ref: "lactate" as const, map: 1.02 * 300, t2: 300, t2Name: "LT2" },
    { ref: "lactate" as const, map: 300, t2: 300, t2Name: "LT2" },
    { ref: "ventilatory" as const, map: null, t2: 280, t2Name: "VT2" },
    { ref: "ventilatory" as const, map: 1.02 * 280, t2: 280, t2Name: "VT2" },
  ])("keeps $ref Z5 open-ended without a usable MAP", ({ ref, map, t2, t2Name }) => {
    const anchors = { ...POWER_ANCHORS, map };
    const zones = buildPowerZones(ref, anchors);
    expect(zones.map((zone) => zone.key)).toEqual(["Z1", "Z2", "Z3", "Z4", "Z5"]);
    expect(zones[4].minWatts).toBeCloseTo(1.02 * t2);
    expect(zones[4].maxWatts).toBeNull();
    expect(zones[4].pctLabel).toBe(`>102% ${t2Name}`);

    const domains = buildPhysiologicalDomains(ref, anchors);
    expect(domains.map((domain) => domain.domain)).toEqual(["Moderate", "Heavy", "Severe"]);
    expect(domains[2].maxWatts).toBeNull();
    expect(domains[2].pctLabel).toBe(`>${t2Name}`);
  });

  it("uses VT anchor names and keeps tight T1/T2 bounds monotonic", () => {
    const ventilatory = buildPowerZones("ventilatory", POWER_ANCHORS);
    expect(ventilatory[0].pctLabel).toBe("<80% VT1");
    expect(ventilatory[3].label).toBe("Threshold (VT2)");
    expect(buildPhysiologicalDomains("ventilatory", POWER_ANCHORS)[1].pctLabel).toBe("VT1–VT2");

    const tight = buildPowerZones("lactate", { lt1: 290, lt2: 300, map: 400 });
    expect(tight[2].minWatts).toBeCloseTo(290);
    expect(tight[2].maxWatts).toBeCloseTo(290);
    expect(tight[3].minWatts).toBeCloseTo(290);
    expect(tight[3].maxWatts).toBeCloseTo(306);
    for (let index = 1; index < tight.length; index += 1) {
      expect(tight[index].minWatts).toBeCloseTo(tight[index - 1].maxWatts ?? Number.NaN);
    }
  });

  it("returns no zones for an unconfigured convention", () => {
    expect(buildPowerZones("ventilatory", { ftp: 250 })).toEqual([]);
    expect(buildPhysiologicalDomains("lactate", { lt1: 200 })).toEqual([]);
  });
});

describe("computed heart-rate zones", () => {
  it("builds seven ESIE rows and formats I6/I7 as N/S", () => {
    const zones = buildHrZones("esie", HR_ANCHORS);
    expect(zones.map((zone) => zone.key)).toEqual(["I1", "I2", "I3", "I4", "I5", "I6", "I7"]);
    expect(zones[0]).toMatchObject({ maxBpm: 150, pctLabel: "<75% HRmax" });
    expect(zones[4]).toMatchObject({ minBpm: 192, maxBpm: 200 });
    expect(fmtComputedZoneHr(zones[0])).toBe("<150 bpm");
    expect(fmtComputedZoneHr(zones[4])).toBe("192–200 bpm");
    for (const zone of zones.slice(5)) {
      expect(zone).toMatchObject({ significant: false, minBpm: null, maxBpm: null });
      expect(fmtComputedZoneHr(zone)).toBe("N/S");
    }
  });

  it("builds Coggan LTHR zones with and without an HRmax cap", () => {
    const capped = buildHrZones("coggan", HR_ANCHORS);
    expect(capped).toHaveLength(5);
    expect(capped[0].maxBpm).toBeCloseTo(137.7);
    expect(capped[1].minBpm).toBeCloseTo(137.7);
    expect(capped[1].maxBpm).toBeCloseTo(151.3);
    expect(capped[2].minBpm).toBeCloseTo(153);
    expect(capped[2].maxBpm).toBeCloseTo(158.1);
    expect(capped[3].minBpm).toBeCloseTo(159.8);
    expect(capped[3].maxBpm).toBeCloseTo(168.3);
    expect(capped[4]).toMatchObject({ minBpm: 170, maxBpm: 200, pctLabel: "≥100% LTHR" });
    expect(fmtComputedZoneHr(capped[4])).toBe("170–200 bpm");

    for (const hrMax of [null, 170]) {
      const open = buildHrZones("coggan", { lthr: 170, hrMax });
      expect(open[4].maxBpm).toBeNull();
      expect(fmtComputedZoneHr(open[4])).toBe(">170 bpm");
    }
  });

  it("uses exact lactate HR bounds and domain labels", () => {
    const zones = buildHrZones("lactate", HR_ANCHORS);
    expect(zones.map((zone) => zone.domain)).toEqual([
      "Moderate",
      "Moderate",
      "Heavy",
      "Heavy",
      "Severe",
    ]);
    expect(zones[0].maxBpm).toBeCloseTo(135);
    expect(zones[1].minBpm).toBeCloseTo(135);
    expect(zones[1].maxBpm).toBeCloseTo(150);
    expect(zones[2].minBpm).toBeCloseTo(150);
    expect(zones[2].maxBpm).toBeCloseTo(172.8);
    expect(zones[3].minBpm).toBeCloseTo(172.8);
    expect(zones[3].maxBpm).toBeCloseTo(181.8);
    expect(zones[4].minBpm).toBeCloseTo(181.8);
    expect(zones[4].maxBpm).toBeCloseTo(200);
    expect(zones.map((zone) => zone.pctLabel)).toEqual([
      "<90% LT1",
      "90–100% LT1",
      "LT1–96% LT2",
      "96–101% LT2",
      ">101% LT2",
    ]);
  });

  it.each([
    { ref: "lactate" as const, t2: 180, t1Name: "LT1", t2Name: "LT2" },
    { ref: "ventilatory" as const, t2: 175, t1Name: "VT1", t2Name: "VT2" },
  ])("caps $ref Z5 only when HRmax is above 101% T2", ({ ref, t2, t1Name, t2Name }) => {
    const capped = buildHrZones(ref, HR_ANCHORS);
    expect(capped).toHaveLength(5);
    expect(capped[0].pctLabel).toBe(`<90% ${t1Name}`);
    expect(capped[3].label).toBe(`Threshold (${t2Name})`);
    expect(capped[4].maxBpm).toBeCloseTo(200);

    for (const hrMax of [null, 1.01 * t2]) {
      const open = buildHrZones(ref, { ...HR_ANCHORS, hrMax });
      expect(open[4].minBpm).toBeCloseTo(1.01 * t2);
      expect(open[4].maxBpm).toBeNull();
      expect(fmtComputedZoneHr(open[4])).toBe(`>${Math.round(1.01 * t2)} bpm`);
    }
  });

  it("keeps tight physiological HR bounds monotonic", () => {
    const zones = buildHrZones("lactate", { lt1Hr: 178, lt2Hr: 180, hrMax: 200 });
    expect(zones[2].maxBpm).toBeCloseTo(178);
    expect(zones[3].minBpm).toBeCloseTo(178);
    expect(zones[3].maxBpm).toBeCloseTo(181.8);
  });

  it("returns no HR zones for an unconfigured convention", () => {
    expect(buildHrZones("coggan", { hrMax: 200 })).toEqual([]);
  });
});

describe("anchor extraction and fallback resolution", () => {
  it("extracts every power and HR anchor from an athlete", () => {
    const athlete = makeAthlete({
      ftp_watts: 250,
      map_watts: 400,
      lt1_watts: 200,
      lt2_watts: 300,
      vt1_watts: 180,
      vt2_watts: 280,
      hr_max_bpm: 200,
      lthr_bpm: 170,
      lt1_hr_bpm: 150,
      lt2_hr_bpm: 180,
      vt1_hr_bpm: 145,
      vt2_hr_bpm: 175,
    });
    expect(powerAnchorsFromAthlete(athlete)).toEqual(POWER_ANCHORS);
    expect(hrAnchorsFromAthlete(athlete)).toEqual(HR_ANCHORS);
  });

  it("extracts every power and HR anchor from effective thresholds", () => {
    const effective = makeEffective({
      ftp: threshold(250),
      map: threshold(400),
      lt1_watts: threshold(200),
      lt2_watts: threshold(300),
      vt1_watts: threshold(180),
      vt2_watts: threshold(280),
      hr_max: threshold(200),
      lthr: threshold(170),
      lt1_hr: threshold(150),
      lt2_hr: threshold(180),
      vt1_hr: threshold(145),
      vt2_hr: threshold(175),
    });
    expect(powerAnchorsFromEffective(effective)).toEqual(POWER_ANCHORS);
    expect(hrAnchorsFromEffective(effective)).toEqual(HR_ANCHORS);
  });

  it("falls back from unset ESIE to FTP-only Coggan zones", () => {
    const athlete = makeAthlete({ ftp_watts: 250, power_zone_reference: "esie" });
    const resolved = resolvePowerZones(
      athlete.power_zone_reference,
      powerAnchorsFromAthlete(athlete)
    );
    expect(resolved?.reference).toBe("coggan");
    expect(resolved?.isFallback).toBe(true);
    expect(resolved?.rows).toHaveLength(7);
  });

  it("falls back from unset ventilatory zones to MAP-only ESIE zones", () => {
    const athlete = makeAthlete({ map_watts: 400, power_zone_reference: "ventilatory" });
    const resolved = resolvePowerZones(
      athlete.power_zone_reference,
      powerAnchorsFromAthlete(athlete)
    );
    expect(resolved?.reference).toBe("esie");
    expect(resolved?.isFallback).toBe(true);
    expect(resolved?.rows).toHaveLength(7);
  });

  it.each(["coggan", "lactate", "ventilatory"] as const)(
    "falls back from unset %s HR zones to ESIE when HRmax is set",
    (preferred) => {
      const athlete = makeAthlete({ hr_max_bpm: 200, hr_zone_reference: preferred });
      const resolved = resolveHrZones(preferred, hrAnchorsFromAthlete(athlete));
      expect(resolved?.reference).toBe("esie");
      expect(resolved?.isFallback).toBe(true);
      expect(resolved?.rows).toHaveLength(5);
    }
  );

  it("uses the configured fallback order and preserves legacy grappe resolution", () => {
    expect(resolveEffectivePowerReference("esie", { lt1: 200, lt2: 300, vt1: 180, vt2: 280 })).toBe(
      "lactate"
    );
    expect(
      resolveEffectiveHrReference("esie", { lt1Hr: 150, lt2Hr: 180, vt1Hr: 145, vt2Hr: 175 })
    ).toBe("lactate");
    expect(resolvePowerZones("grappe", { map: 400 })).toMatchObject({
      reference: "esie",
      isFallback: false,
    });
    expect(resolvePowerZones("grappe", { ftp: 250 })).toMatchObject({
      reference: "coggan",
      isFallback: true,
    });
    expect(resolveHrZones("grappe", { hrMax: 200 })).toMatchObject({
      reference: "esie",
      isFallback: false,
    });
  });

  it("returns null when no convention has usable anchors", () => {
    const athlete = makeAthlete();
    expect(
      resolvePowerZones(athlete.power_zone_reference, powerAnchorsFromAthlete(athlete))
    ).toBeNull();
    expect(resolveHrZones(athlete.hr_zone_reference, hrAnchorsFromAthlete(athlete))).toBeNull();
    expect(resolveEffectivePowerReference(null, {})).toBeNull();
    expect(resolveEffectiveHrReference(null, {})).toBeNull();
  });
});

describe("computed ZoneRow conversions", () => {
  it("rounds power bounds and represents open bounds as zero", () => {
    const cogganRows = powerZonesToRows(buildPowerZones("coggan", POWER_ANCHORS));
    expect(cogganRows).toHaveLength(7);
    expect(cogganRows[0]).toEqual({ key: "Z1", minimum: 0, maximum: 138, label: "Recovery" });
    expect(cogganRows[6]).toMatchObject({ minimum: 375, maximum: 0 });

    const openRows = powerZonesToRows(buildPowerZones("lactate", { lt1: 200, lt2: 300 }));
    expect(openRows).toHaveLength(5);
    expect(openRows[4].maximum).toBe(0);
  });

  it("rounds HR bounds and omits non-significant rows", () => {
    const rows = hrZonesToRows(buildHrZones("esie", HR_ANCHORS));
    expect(rows).toHaveLength(5);
    expect(rows[0]).toEqual({ key: "I1", minimum: 0, maximum: 150, label: "Recovery" });
    expect(rows[4]).toMatchObject({ minimum: 192, maximum: 200 });
  });
});
