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

TP_WORKOUT = {
    "title": "Easy spin",
    "workoutDay": "2026-08-01",
    "workoutTypeFamilyId": 2,
    "completed": True,
    "tssActual": 45,
}


class FakeTPClient:
    _next_workout_id = 9_000_000

    def __init__(self, cookie: str, timeout: float = 30.0) -> None:
        self.cookie = cookie
        self.timeout = timeout

    async def __aenter__(self) -> FakeTPClient:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def get_user(self) -> dict[str, Any]:
        return {
            "userId": 99,
            "email": "coach@tp.test",
            "athletes": [dict(TP_ATHLETE)],
        }

    async def list_athletes(self) -> list[dict[str, Any]]:
        return [dict(TP_ATHLETE)]

    async def get_athlete_settings(self, athlete_id: int) -> dict[str, Any]:
        assert athlete_id == TP_ATHLETE["athleteId"]
        return dict(TP_SETTINGS)

    async def get_workouts(
        self, athlete_id: int, start: str, end: str
    ) -> list[dict[str, Any]]:
        _ = start, end
        assert athlete_id == TP_ATHLETE["athleteId"]
        FakeTPClient._next_workout_id += 1
        workout = dict(TP_WORKOUT)
        workout["workoutId"] = FakeTPClient._next_workout_id
        return [workout]

    async def get_workout_details(
        self, athlete_id: int, workout_id: int
    ) -> dict[str, Any] | None:
        _ = athlete_id, workout_id
        return None

    async def download_workout_file(
        self, athlete_id: int, workout_id: int, file_id: str | int
    ) -> tuple[bytes, str | None, str | None]:
        raise AssertionError("FIT download should not run in this fake")
