"""Deterministic 1 Hz synthetic activity generator for demo and test data.

Writes gzipped GPX 1.1 that :func:`trainhard.io.parse_activity_from_bytes`
reads back, so demo rides exercise the real parser and analytics instead of
hand-written summary rows. There is no database access here: an intervals ride
takes its block layout as data and the caller loads it from the ride-type
catalog.
"""

from __future__ import annotations

import gzip
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import numpy as np

from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    CadenceTarget,
    expand_block_layout,
)

__all__ = ["ProfileName", "RideProfile", "generate_gpx"]

ProfileName = Literal["endurance", "recovery", "intervals", "sprints"]

# Base intensity per profile, as a fraction of FTP. The intervals profile takes
# its power from the block layout instead, and sprints overwrite their peaks.
_BASE_INTENSITY: dict[str, float] = {
    "endurance": 0.68,
    "recovery": 0.50,
    "sprints": 0.62,
}

_EARTH_M_PER_DEG = 111_320.0
_LOOP_SPEED_MPS = 7.2  # ~26 km/h
_LOOP_ORIGIN = (45.0, 5.0)
_ELEVATION_BASE_M = 320.0
_HR_REST_BPM = 60.0
_HR_AT_FTP_BPM = 168.0
_HR_TAU_UP_S = 12.0
_HR_TAU_DOWN_S = 40.0
_CADENCE_AT_FTP_RPM = 88.0


@dataclass(frozen=True)
class RideProfile:
    """Shape and sensor options of one synthetic ride.

    Parameters
    ----------
    name : {"endurance", "recovery", "intervals", "sprints"}
        Ride profile. ``intervals`` requires ``block_layout``.
    duration_s : int
        Ride length in seconds, and the number of track points.
    ftp_watts : float
        Threshold power the profile intensities resolve against.
    map_watts : float, optional
        Maximal aerobic power, needed when the layout targets MAP.
    block_layout : BlockLayout, optional
        Prescription for the ``intervals`` profile.
    lead_in_s : int, default 300
        Warm-up seconds before the first interval; ``intervals`` only.
    include_power : bool, default True
        Set False to emulate a ride whose power sensor recorded nothing.
    include_heart_rate : bool, default True
        Set False to emulate a ride whose HR strap recorded nothing.
    hr_max_bpm : float, optional
        Athlete's maximum heart rate. When set, threshold HR targets 90% of it.
    """

    name: ProfileName
    duration_s: int
    ftp_watts: float
    map_watts: float | None = None
    block_layout: BlockLayout | None = None
    lead_in_s: int = 300
    include_power: bool = True
    include_heart_rate: bool = True
    hr_max_bpm: float | None = None


def _lead_in(first_watts: float, ftp: float, lead_in_s: int) -> np.ndarray:
    """Warm-up ramping to 60% of the first step, then holding, so it has an edge."""
    if lead_in_s <= 0:
        return np.array([], dtype=np.float64)
    hold_s = min(60, lead_in_s)
    hold_watts = 0.6 * first_watts
    return np.concatenate(
        [
            np.linspace(0.45 * ftp, hold_watts, lead_in_s - hold_s, endpoint=False),
            np.full(hold_s, hold_watts),
        ]
    )


def _cadence_rpm(cadence: CadenceTarget | None) -> float:
    """Prescribed rpm, with the field precedence `align.rasterize_expanded_steps` uses."""
    if cadence is None:
        return float("nan")
    if cadence.target is not None:
        return float(cadence.target)
    if cadence.min is not None and cadence.max is not None:
        return 0.5 * (cadence.min + cadence.max)
    if cadence.min is not None:
        return float(cadence.min)
    if cadence.max is not None:
        return float(cadence.max)
    return float("nan")


def _interval_targets(profile: RideProfile) -> tuple[np.ndarray, np.ndarray]:
    """Power target and prescribed-cadence target (NaN outside a cadence step)."""
    if profile.block_layout is None:
        raise ValueError("the intervals profile needs a block_layout")
    ftp = profile.ftp_watts
    steps = expand_block_layout(profile.block_layout, ftp_watts=ftp, map_watts=profile.map_watts)
    layout_s = sum(step.duration_s for step in steps)
    if profile.lead_in_s + layout_s > profile.duration_s:
        raise ValueError(
            f"lead_in_s {profile.lead_in_s} plus the {layout_s} s block layout exceeds "
            f"duration_s {profile.duration_s}"
        )
    fallback = ftp * _BASE_INTENSITY["endurance"]
    watts: list[float] = []
    cadence = np.full(profile.duration_s, np.nan)
    cursor = profile.lead_in_s
    for step in steps:
        if step.resolved_watts is None and step.power.basis == "map":
            raise ValueError("the block layout targets MAP but map_watts is None")
        watts.append(step.resolved_watts if step.resolved_watts is not None else fallback)
        rpm = _cadence_rpm(step.cadence)
        if not math.isnan(rpm):
            cadence[cursor : cursor + step.duration_s] = rpm
        cursor += step.duration_s
    first = watts[0] if watts else fallback
    planned = np.concatenate(
        [_lead_in(first, ftp, profile.lead_in_s)]
        + [np.full(step.duration_s, watt) for step, watt in zip(steps, watts, strict=True)]
    )
    if planned.size < profile.duration_s:
        tail = np.full(profile.duration_s - planned.size, fallback)
        planned = np.concatenate([planned, tail])
    return planned[: profile.duration_s], cadence


def _sprint_power(profile: RideProfile) -> np.ndarray:
    ftp = profile.ftp_watts
    power = np.full(profile.duration_s, _BASE_INTENSITY["sprints"] * ftp)
    for start in range(120, profile.duration_s - 60, 300):
        power[start : start + 15] = ftp * np.linspace(2.6, 1.4, 15)
        power[start + 15 : start + 60] = ftp * 0.45
    return power


def _targets(profile: RideProfile) -> tuple[np.ndarray, np.ndarray | None]:
    """1 Hz power target plus a prescribed cadence target when the layout sets one."""
    if profile.name == "intervals":
        return _interval_targets(profile)
    if profile.name == "sprints":
        return _sprint_power(profile), None
    return np.full(profile.duration_s, _BASE_INTENSITY[profile.name] * profile.ftp_watts), None


def _power(target: np.ndarray, ftp: float, rng: np.random.Generator) -> np.ndarray:
    sigma = max(4.0, 0.05 * ftp)
    return np.clip(target + rng.normal(0.0, sigma, target.size), 0.0, None)


def _heart_rate(
    power: np.ndarray, ftp: float, rng: np.random.Generator, hr_max_bpm: float | None
) -> np.ndarray:
    intensity = np.clip(power / ftp, 0.0, 1.3)
    if hr_max_bpm is None:
        target = _HR_REST_BPM + (_HR_AT_FTP_BPM - _HR_REST_BPM) * intensity
        max_bpm = 220.0
    else:
        target = np.interp(
            intensity,
            [0.0, 1.0, 1.3],
            [_HR_REST_BPM, 0.9 * hr_max_bpm, 0.98 * hr_max_bpm],
        )
        max_bpm = hr_max_bpm
    heart_rate = np.empty(target.size)
    value = _HR_REST_BPM
    for index, wanted in enumerate(target):
        tau = _HR_TAU_UP_S if wanted > value else _HR_TAU_DOWN_S
        value += (wanted - value) * (1.0 - np.exp(-1.0 / tau))
        heart_rate[index] = value + rng.normal(0.0, 1.2)
    return np.clip(np.round(heart_rate), _HR_REST_BPM, max_bpm)


def _cadence(
    power: np.ndarray, ftp: float, target: np.ndarray | None, rng: np.random.Generator
) -> np.ndarray:
    ratio = np.clip(power / ftp, 0.0, 2.0)
    cadence = _CADENCE_AT_FTP_RPM + 18.0 * (ratio - 0.7)
    if target is not None:
        prescribed = np.isfinite(target)
        cadence[prescribed] = target[prescribed]
    cadence = cadence + rng.normal(0.0, 1.8, power.size)
    return np.clip(np.round(cadence), 45.0, 125.0)


def _loop_latlon(count: int) -> tuple[np.ndarray, np.ndarray]:
    """Closed circular loop; the last point returns to the first."""
    radius_m = _LOOP_SPEED_MPS * max(count - 1, 0) / (2.0 * np.pi)
    theta = np.linspace(0.0, 2.0 * np.pi, count)
    lat0, lon0 = _LOOP_ORIGIN
    lat = lat0 + radius_m * np.sin(theta) / _EARTH_M_PER_DEG
    lon = lon0 + radius_m * np.cos(theta) / (_EARTH_M_PER_DEG * np.cos(np.radians(lat0)))
    return lat, lon


def _elevation(distance_m: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    climb = 45.0 * np.sin(2.0 * np.pi * distance_m / 9000.0)
    rolling = 18.0 * np.sin(2.0 * np.pi * distance_m / 3100.0 + 0.7)
    noise = rng.normal(0.0, 0.8, distance_m.size)
    # A 31 s moving average keeps 1 Hz jitter from being counted as climbing.
    smoothed = np.convolve(noise, np.ones(31) / 31, mode="full")[15 : 15 + noise.size]
    return _ELEVATION_BASE_M + climb + rolling + smoothed


def _gpx_xml(
    profile: RideProfile,
    start: datetime,
    lat: np.ndarray,
    lon: np.ndarray,
    elevation: np.ndarray,
    power: np.ndarray | None,
    heart_rate: np.ndarray | None,
    cadence: np.ndarray,
) -> str:
    points: list[str] = []
    for index in range(profile.duration_s):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        samples = f"<cad>{int(cadence[index])}</cad>"
        if power is not None:
            samples += f"<power>{int(power[index])}</power>"
        if heart_rate is not None:
            samples += f"<hr>{int(heart_rate[index])}</hr>"
        points.append(
            f'<trkpt lat="{lat[index]:.6f}" lon="{lon[index]:.6f}">'
            f"<ele>{elevation[index]:.1f}</ele><time>{stamp}</time>{samples}</trkpt>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="trainhard-synthetic"'
        ' xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><type>cycling</type><trkseg>{''.join(points)}</trkseg></trk></gpx>"
    )


def _validate(profile: RideProfile) -> None:
    if profile.duration_s <= 0:
        raise ValueError(f"duration_s must be positive, got {profile.duration_s}")
    if profile.ftp_watts <= 0:
        raise ValueError(f"ftp_watts must be positive, got {profile.ftp_watts}")
    if profile.lead_in_s < 0:
        raise ValueError(f"lead_in_s must not be negative, got {profile.lead_in_s}")


def generate_gpx(profile: RideProfile, *, start: datetime, seed: int) -> bytes:
    """Generate one gzipped GPX 1.1 activity file at 1 Hz.

    Parameters
    ----------
    profile : RideProfile
        Ride shape and sensor options.
    start : datetime
        Timestamp of the first track point; must be timezone-aware. The seed
        and start alone decide the output — no wall clock is read.
    seed : int
        Seed of the NumPy generator.

    Returns
    -------
    bytes
        Gzipped GPX 1.1 payload with one track point per second, readable by
        :func:`trainhard.io.parse_activity_from_bytes`.
    """
    if start.tzinfo is None:
        raise ValueError("start must be timezone-aware")
    _validate(profile)
    power_target, cadence_target = _targets(profile)
    start = start.astimezone(UTC)
    rng = np.random.default_rng(seed)

    distance_m = np.arange(profile.duration_s, dtype=np.float64) * _LOOP_SPEED_MPS
    lat, lon = _loop_latlon(profile.duration_s)
    elevation = _elevation(distance_m, rng)

    power = _power(power_target, profile.ftp_watts, rng)
    heart_rate = _heart_rate(power, profile.ftp_watts, rng, profile.hr_max_bpm)
    cadence = _cadence(power, profile.ftp_watts, cadence_target, rng)
    xml = _gpx_xml(
        profile,
        start,
        lat,
        lon,
        elevation,
        power if profile.include_power else None,
        heart_rate if profile.include_heart_rate else None,
        cadence,
    )
    return gzip.compress(xml.encode("utf-8"), mtime=0)
