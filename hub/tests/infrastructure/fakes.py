"""In-memory TrainingPeaks client for tests. Never talks to the network."""

from __future__ import annotations

from typing import Any

TP_ATHLETE = {
    "athleteId": 4242,
    "firstName": "Pat",
    "lastName": "Peak",
    "email": "pat@tp.test",
}

TP_SETTINGS = {
    "age": 34,
    "gender": "male",
    "timeZone": "Europe/Paris",
    "units": "metric",
    "powerThreshold": 280,
    "maximumHeartRate": 190,
    "powerZones": [{"minimum": 0, "maximum": 150, "label": "Z1"}],
    "heartRateZones": [],
}

TP_WORKOUT_ID = 9_000_001
TP_WORKOUT = {
    "workoutId": TP_WORKOUT_ID,
    "title": "Easy spin",
    "workoutDay": "2026-08-01",
    "workoutTypeFamilyId": 2,
    "completed": True,
    "tssActual": 45,
}


class FakeTPClient:
    workouts: list[dict[str, Any]] = [dict(TP_WORKOUT)]
    details: dict[int, dict[str, Any] | None] = {}
    files: dict[str, bytes | Exception] = {}
    last_instance: FakeTPClient | None = None
    account: str = "coach"

    def __init__(self, cookie: str, timeout: float = 30.0) -> None:
        self.cookie = cookie
        self.timeout = timeout
        self.downloads: list[str] = []
        type(self).last_instance = self

    async def __aenter__(self) -> FakeTPClient:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def get_user(self) -> dict[str, Any]:
        if type(self).account == "athlete":
            return {
                "userId": TP_ATHLETE["athleteId"],
                "email": TP_ATHLETE["email"],
                "athletes": [dict(TP_ATHLETE)],
            }
        if type(self).account == "athlete_empty_roster":
            return {
                "userId": TP_ATHLETE["athleteId"],
                "email": TP_ATHLETE["email"],
                "athletes": [],
            }
        return {
            "userId": 99,
            "email": "coach@tp.test",
            "athletes": [dict(TP_ATHLETE)],
        }

    async def list_athletes(self) -> list[dict[str, Any]]:
        user = await self.get_user()
        return [dict(athlete) for athlete in user.get("athletes") or []]

    async def get_athlete_settings(self, athlete_id: int) -> dict[str, Any]:
        assert athlete_id == TP_ATHLETE["athleteId"]
        return dict(TP_SETTINGS)

    async def get_workouts(self, athlete_id: int, start: str, end: str) -> list[dict[str, Any]]:
        _ = start, end
        assert athlete_id == TP_ATHLETE["athleteId"]
        return [dict(workout) for workout in type(self).workouts]

    async def get_workout_details(self, athlete_id: int, workout_id: int) -> dict[str, Any] | None:
        _ = athlete_id
        details = type(self).details.get(workout_id)
        return dict(details) if details is not None else None

    async def download_workout_file(
        self, athlete_id: int, workout_id: int, file_id: str | int
    ) -> tuple[bytes, str | None, str | None]:
        _ = athlete_id, workout_id
        key = str(file_id)
        self.downloads.append(key)
        result = type(self).files.get(key)
        if isinstance(result, Exception):
            raise result
        if result is None:
            raise AssertionError(f"No fake workout file for {key}")
        return result, "application/gpx+xml", f'attachment; filename="{key}.gpx"'


POLAR_USER_ID = 475
POLAR_SLEEP_DATE = "2026-08-20"
POLAR_SLEEP = {
    "date": POLAR_SLEEP_DATE,
    "sleep_start_time": "2026-08-19T23:10:00+02:00",
    "sleep_end_time": "2026-08-20T07:10:00+02:00",
    "sleep_score": 82,
    "light_sleep": 12000,
    "deep_sleep": 8000,
    "rem_sleep": 7000,
    "hypnogram": {"23:10": 2, "00:10": 3},
    "heart_rate_samples": {"23:15": 54, "23:20": 52, "23:25": 51},
}
POLAR_RECHARGE = {
    "date": POLAR_SLEEP_DATE,
    "heart_rate_avg": 52,
    "heart_rate_variability_avg": 48,
    "beat_to_beat_avg": 816,
    "breathing_rate_avg": 13.2,
    "nightly_recharge_status": 3,
    "ans_charge": 1,
    "hrv_samples": {"23:40": 45, "23:45": 48, "23:50": 50},
    "breathing_samples": {"23:40": 13.4, "23:45": 13.2, "23:50": 13.1},
}
POLAR_ACTIVITY = {
    "start_time": "2026-08-20T00:00:00",
    "active_duration": "PT1H30M",
    "daily_activity": 80.0,
    "calories": 2100,
    "steps": 8421,
}


class FakePolarClient:
    last_code: str | None = None
    registered: list[str] = []
    deregistered: list[int] = []

    def __init__(self, access_token: str | None = None, *, timeout: float = 30.0) -> None:
        self.access_token = access_token
        self.timeout = timeout

    async def __aenter__(self) -> FakePolarClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def exchange_authorization_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str,
    ) -> object:
        from trainhard_hub.infrastructure.polar.client import PolarToken

        _ = client_id, client_secret, redirect_uri
        type(self).last_code = code
        return PolarToken(
            access_token="polar-access-token", expires_in=3600, polar_user_id=POLAR_USER_ID
        )

    async def register_user(self, member_id: str | None = None) -> dict[str, object]:
        type(self).registered.append(member_id or "")
        return {"polar-user-id": POLAR_USER_ID}

    async def deregister_user(self, polar_user_id: int) -> None:
        type(self).deregistered.append(polar_user_id)

    async def list_sleep(self) -> list[dict[str, object]]:
        return [dict(POLAR_SLEEP)]

    async def list_nightly_recharge(self) -> list[dict[str, object]]:
        return [dict(POLAR_RECHARGE)]

    async def list_activities(self, start: object, end: object) -> list[dict[str, object]]:
        _ = start, end
        return [dict(POLAR_ACTIVITY)]
