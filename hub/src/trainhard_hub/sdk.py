"""Python SDK for the local trainhard FastAPI service.

The `trainhard serve` / `pixi run api` server must be running. The SDK returns
plain pandas DataFrames so you can drop into a notebook and analyse rides
without writing HTTP code yourself.

Example:

    >>> from trainhard_hub.sdk import Client
    >>> with Client() as c:
    ...     athletes = c.athletes()                    # DataFrame
    ...     workouts = c.workouts(athlete_id=12345)    # DataFrame
    ...     ride = c.ride(workout_id=98765)            # Ride object
    >>> ride.track[["t", "power", "hr"]].head()
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import httpx
import pandas as pd


class LocalApiError(RuntimeError):
    """Failure communicating with the local trainhard API."""


class NoFitFileError(LocalApiError):
    """The workout exists but has no parsed FIT file (no per-record track)."""


_TRACK_COLUMNS = ("t", "d", "lat", "lng", "alt", "speed", "power", "hr", "cadence", "temp")


def _to_iso_date(value: str | date | datetime) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    raise TypeError(f"Expected str / date / datetime, got {type(value).__name__}")


@dataclass
class Ride:
    """A single workout, including its per-record track samples as a DataFrame.

    Attributes
    ----------
    workout_id : int
    athlete_id : int
    metadata : dict
        Workout-level info: ``workout_day``, ``title``, ``description``, ``sport``,
        ``completed``, ``coach_comments``, ``athlete_comments``.
    summary : dict
        FIT `session`-level summary: total distance, NP, IF, calories, etc.
    track : pandas.DataFrame
        One row per recorded sample (sub-sampled to ``max_points``). Columns:
        ``t`` (seconds from start), ``d`` (cumulative metres), ``lat``, ``lng``,
        ``alt`` (m), ``speed`` (m/s), ``power`` (W), ``hr`` (bpm),
        ``cadence`` (rpm), ``temp`` (°C). If the FIT session has a ``start_time``,
        a ``timestamp`` column is added.
    laps : pandas.DataFrame
        One row per lap, columns matching the FIT `lap` message (avg/max HR,
        power, cadence, etc.), plus ``start_t``/``end_t``/``duration_s`` joined
        from the per-record stream.
    has_gps : bool
    gps_bounds : dict | None
        ``{min_lat, max_lat, min_lng, max_lng}`` if GPS is available.
    """

    workout_id: int
    athlete_id: str
    metadata: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    track: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=list(_TRACK_COLUMNS)))
    laps: pd.DataFrame = field(default_factory=pd.DataFrame)
    has_gps: bool = False
    gps_bounds: dict[str, float] | None = None

    def __repr__(self) -> str:
        title = self.metadata.get("title") or "Untitled"
        day = self.metadata.get("workout_day") or "?"
        return (
            f"<Ride #{self.workout_id} {day} {title!r} "
            f"laps={len(self.laps)} points={len(self.track)}>"
        )

    @classmethod
    def _from_api(cls, workout: dict[str, Any], track: dict[str, Any]) -> Ride:
        points = track.get("points") or []
        track_df = pd.DataFrame(points)
        if track_df.empty:
            track_df = pd.DataFrame(columns=list(_TRACK_COLUMNS))
        else:
            # Make sure all expected columns exist even when entirely null.
            for col in _TRACK_COLUMNS:
                if col not in track_df.columns:
                    track_df[col] = pd.NA
            track_df = track_df[list(_TRACK_COLUMNS)]

        ride_data = workout.get("ride") or {}
        start_time = ride_data.get("start_time")
        if start_time and "t" in track_df.columns and track_df["t"].notna().any():
            start_ts = pd.to_datetime(start_time)
            track_df["timestamp"] = start_ts + pd.to_timedelta(
                track_df["t"].astype("float64"), unit="s"
            )

        laps_data = ride_data.get("laps") or []
        laps_df = pd.DataFrame(laps_data)

        track_laps = pd.DataFrame(track.get("laps") or [])
        if not laps_df.empty and not track_laps.empty:
            track_laps = track_laps.rename(columns={"index": "lap_index"})
            extra_cols = [
                c
                for c in ("lap_index", "start_t", "end_t", "duration_s")
                if c in track_laps.columns
            ]
            if "lap_index" in laps_df.columns and "lap_index" in extra_cols:
                laps_df = laps_df.merge(track_laps[extra_cols], on="lap_index", how="left")

        metadata_keys = (
            "workout_day",
            "title",
            "description",
            "sport",
            "completed",
            "coach_comments",
            "athlete_comments",
        )
        metadata = {k: workout.get(k) for k in metadata_keys}

        return cls(
            workout_id=int(workout["workout_id"]),
            athlete_id=str(workout["athlete_id"]),
            metadata=metadata,
            summary=ride_data,
            track=track_df,
            laps=laps_df,
            has_gps=bool(track.get("has_gps")),
            gps_bounds=track.get("bounds"),
        )


class Client:
    """Sync HTTP client for the local trainhard API.

    Parameters
    ----------
    base_url : str
        URL of the FastAPI server (default ``http://127.0.0.1:8000``).
    timeout : float
        Request timeout in seconds.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        timeout: float = 30.0,
        token: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        key = api_key or token or os.environ.get("TRAINHARD_API_KEY")
        self._token = key
        headers = {"X-API-Key": key} if key else None
        self._http = httpx.Client(base_url=self._base_url, timeout=timeout, headers=headers)

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # ----- Endpoints --------------------------------------------------------

    def athletes(self) -> pd.DataFrame:
        """Return all athletes in the database as a DataFrame."""
        return pd.DataFrame(self._get("/api/athletes"))

    def workouts(
        self,
        athlete_id: str,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
    ) -> pd.DataFrame:
        """Return one athlete's workouts in a date range as a DataFrame.

        Dates accept ``str`` (ISO ``YYYY-MM-DD``), :class:`datetime.date`, or
        :class:`datetime.datetime`. Omit both for all workouts.
        """
        params: dict[str, str] = {}
        if start is not None:
            params["start"] = _to_iso_date(start)
        if end is not None:
            params["end"] = _to_iso_date(end)
        rows = self._get(f"/api/athletes/{athlete_id}/workouts", params=params)
        df = pd.DataFrame(rows)
        if not df.empty and "workout_day" in df.columns:
            df["workout_day"] = pd.to_datetime(df["workout_day"]).dt.date
        return df

    def power_curve(
        self,
        athlete_id: str,
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
        period: str | None = None,
        exclude_outliers: bool = True,
        per_kg: bool = False,
        after_kj: int | None = None,
        after_kj_per_kg: float | None = None,
    ) -> pd.DataFrame:
        """Return the aggregated power-duration curve as a DataFrame.

        Each row is one duration (in seconds). Columns: ``duration_s``,
        ``max_power``, ``p50``, ``p90``, ``p95``, ``p99``, ``samples_count``,
        ``ride_count``.

        Provide either explicit ``start``/``end`` dates, or a ``period``
        shortcut (``"3m"``, ``"6m"``, ``"1y"``, ``"all"``). When ``period`` is
        set it overrides the explicit dates server-side.

        ``exclude_outliers`` (default True) drops every ride whose peak at any
        duration is above that duration's Tukey fence (sensor spikes). Set to
        False to see raw maxes. ``per_kg`` divides each ride by its day's body
        weight before aggregation and returns null percentile columns.
        ``after_kj`` or ``after_kj_per_kg`` keeps only windows that start after
        that effort level and returns null percentiles.
        """
        params: dict[str, str] = {}
        if start is not None:
            params["start"] = _to_iso_date(start)
        if end is not None:
            params["end"] = _to_iso_date(end)
        if period is not None:
            params["period"] = period
        if not exclude_outliers:
            params["exclude_outliers"] = "false"
        if per_kg:
            params["per_kg"] = "true"
        if after_kj is not None:
            params["after_kj"] = str(after_kj)
        if after_kj_per_kg is not None:
            params["after_kj_per_kg"] = str(after_kj_per_kg)
        payload = self._get(f"/api/athletes/{athlete_id}/power-curve", params=params)
        df = pd.DataFrame(payload.get("points") or [])
        df.attrs["athlete_id"] = payload.get("athlete_id")
        df.attrs["start"] = payload.get("start")
        df.attrs["end"] = payload.get("end")
        df.attrs["period"] = payload.get("period")
        df.attrs["ride_count"] = payload.get("ride_count")
        df.attrs["excluded_outliers"] = payload.get("excluded_outliers")
        df.attrs["exclude_outliers"] = payload.get("exclude_outliers")
        df.attrs["per_kg"] = payload["per_kg"]
        df.attrs["max_work"] = payload.get("max_work")
        df.attrs["history_max_work"] = payload.get("history_max_work")
        return df

    def durability(
        self,
        athlete_id: str,
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
        period: str | None = None,
        work_unit: str = "kj",
        per_kg: bool = False,
        exclude_outliers: bool = True,
    ) -> dict[str, Any]:
        """Return power curves and FTP/MAP fits at each effort level.

        Levels start at 0 and step by 500 kJ or 5 kJ/kg up to ``max_work``.
        The returned dictionary contains ``levels``; each level has its
        ``after``, ``ride_count``, curve ``points``, and FTP and MAP fits.
        """
        params: dict[str, str] = {}
        if start is not None:
            params["start"] = _to_iso_date(start)
        if end is not None:
            params["end"] = _to_iso_date(end)
        if period is not None:
            params["period"] = period
        if work_unit != "kj":
            params["work_unit"] = work_unit
        if per_kg:
            params["per_kg"] = "true"
        if not exclude_outliers:
            params["exclude_outliers"] = "false"
        return self._get(f"/api/athletes/{athlete_id}/durability", params=params)

    def pmc(
        self,
        athlete_id: str,
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
        period: str | None = None,
        tau_ctl: int = 42,
        tau_atl: int = 7,
        forecast_days: int = 7,
    ) -> pd.DataFrame:
        """Return the Performance Manager Chart series as a DataFrame.

        One row per day in the requested window. Columns: ``day`` (date),
        ``tss``, ``ctl`` ("fitness"), ``atl`` ("fatigue"), ``tsb`` ("form").

        Time constants are EWMA windows in days. CTL/ATL warm up from the
        athlete's earliest workout in the database, so the server-side
        computation already accounts for prior load history; the returned
        slice covers only ``[start, end]``.

        ``forecast_days`` extends the series past today with zero TSS so the
        DataFrame includes a recovery-baseline projection. Pass ``0`` to get
        only realised data. ``df.attrs["forecast_start"]`` flags the first
        forecast day (or ``None`` when disabled).
        """
        params: dict[str, str] = {}
        if start is not None:
            params["start"] = _to_iso_date(start)
        if end is not None:
            params["end"] = _to_iso_date(end)
        if period is not None:
            params["period"] = period
        if tau_ctl != 42:
            params["tau_ctl"] = str(tau_ctl)
        if tau_atl != 7:
            params["tau_atl"] = str(tau_atl)
        if forecast_days != 7:
            params["forecast_days"] = str(forecast_days)
        payload = self._get(f"/api/athletes/{athlete_id}/pmc", params=params)
        df = pd.DataFrame(payload.get("points") or [])
        if not df.empty and "day" in df.columns:
            df["day"] = pd.to_datetime(df["day"]).dt.date
        df.attrs["athlete_id"] = payload.get("athlete_id")
        df.attrs["start"] = payload.get("start")
        df.attrs["end"] = payload.get("end")
        df.attrs["period"] = payload.get("period")
        df.attrs["tau_ctl"] = payload.get("tau_ctl")
        df.attrs["tau_atl"] = payload.get("tau_atl")
        df.attrs["ride_count"] = payload.get("ride_count")
        df.attrs["forecast_start"] = payload.get("forecast_start")
        df.attrs["forecast_days"] = payload.get("forecast_days")
        return df

    def ride(self, workout_id: int, max_points: int = 2000) -> Ride:
        """Fetch one workout + its parsed track + laps as a :class:`Ride`.

        Raises
        ------
        NoFitFileError
            The workout has no parsed FIT file (per-record track unavailable).
        LocalApiError
            Any other network / HTTP failure.
        """
        workout = self._get(f"/api/workouts/{workout_id}")
        try:
            track = self._get(
                f"/api/workouts/{workout_id}/track",
                params={"max_points": max_points},
            )
        except NoFitFileError:
            raise
        except LocalApiError as exc:
            if "404" in str(exc):
                raise NoFitFileError(
                    f"Workout {workout_id} has no FIT file parsed. "
                    "Run `pixi run trainhard sync` to download/parse it."
                ) from None
            raise
        return Ride._from_api(workout, track)

    # ----- Internal ---------------------------------------------------------

    def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            resp = self._http.get(path, params=params)
        except httpx.RequestError as exc:
            raise LocalApiError(
                f"Cannot reach trainhard API at {self._base_url}: {exc}. Is `pixi run api` running?"
            ) from exc
        if resp.status_code >= 400:
            raise LocalApiError(
                f"GET {path} -> HTTP {resp.status_code}: {resp.text[:200]}"
                + (
                    ". Create an API key in the UI and pass api_key= or TRAINHARD_API_KEY."
                    if resp.status_code == 401
                    else ""
                )
            )
        return resp.json()
