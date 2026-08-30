from __future__ import annotations

import uuid
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from trainhard_hub.domain.planning.match import match_workouts_to_plans
from trainhard_hub.infrastructure.database.models import PlannedWorkout, Workout


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _athlete_id(client: TestClient, user: dict[str, str]) -> uuid.UUID:
    me = client.get("/api/users/me", headers=_headers(user))
    assert me.status_code == 200
    return uuid.UUID(me.json()["owned_athlete_id"])


def _wid() -> int:
    return uuid.uuid4().int % 2_000_000_000 + 1_000_000


def _workout(athlete_id: uuid.UUID, workout_id: int, day: date, title: str) -> Workout:
    return Workout(
        workout_id=workout_id,
        athlete_id=athlete_id,
        workout_day=day,
        title=title,
        tss_actual=50.0,
    )


def _plan(athlete_id: uuid.UUID, day: date, notes: str) -> PlannedWorkout:
    return PlannedWorkout(
        athlete_id=athlete_id,
        planned_day=day,
        template_id=None,
        estimated_tss=80.0,
        estimated_duration_h=1.5,
        estimated_if=0.8,
        notes=notes,
    )


def test_one_to_one_same_day_auto_links(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    athlete_id = _athlete_id(client, registered_user)
    day = date(2026, 8, 1)
    wid = _wid()
    plan = _plan(athlete_id, day, "Sweet spot")
    session.add(plan)
    session.add(_workout(athlete_id, wid, day, "Ride"))
    session.flush()

    ambiguities = match_workouts_to_plans(session, athlete_id, [wid])
    session.flush()

    assert ambiguities == []
    assert plan.completed_workout_id == wid


def test_two_plans_one_workout_is_ambiguous(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    athlete_id = _athlete_id(client, registered_user)
    day = date(2026, 8, 2)
    wid = _wid()
    session.add_all(
        [
            _plan(athlete_id, day, "A"),
            _plan(athlete_id, day, "B"),
            _workout(athlete_id, wid, day, "Ride"),
        ]
    )
    session.flush()

    ambiguities = match_workouts_to_plans(session, athlete_id, [wid])
    assert len(ambiguities) == 1
    assert ambiguities[0].day == day
    assert len(ambiguities[0].plans) == 2
    assert len(ambiguities[0].workouts) == 1
    assert session.get(PlannedWorkout, ambiguities[0].plans[0].id).completed_workout_id is None


def test_one_plan_two_workouts_is_ambiguous(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    athlete_id = _athlete_id(client, registered_user)
    day = date(2026, 8, 3)
    am, pm = _wid(), _wid()
    session.add_all(
        [
            _plan(athlete_id, day, "A"),
            _workout(athlete_id, am, day, "AM"),
            _workout(athlete_id, pm, day, "PM"),
        ]
    )
    session.flush()

    ambiguities = match_workouts_to_plans(session, athlete_id, [am, pm])
    assert len(ambiguities) == 1
    assert {c.id for c in ambiguities[0].workouts} == {am, pm}


def test_already_linked_plan_is_skipped(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    athlete_id = _athlete_id(client, registered_user)
    day = date(2026, 8, 4)
    old_id, new_id = _wid(), _wid()
    linked = _plan(athlete_id, day, "Linked")
    leftover = _plan(athlete_id, day, "Leftover")
    session.add_all(
        [
            linked,
            leftover,
            _workout(athlete_id, old_id, day, "Old"),
            _workout(athlete_id, new_id, day, "New"),
        ]
    )
    session.flush()
    linked.completed_workout_id = old_id
    session.flush()

    ambiguities = match_workouts_to_plans(session, athlete_id, [new_id])
    session.flush()
    assert leftover.completed_workout_id == new_id
    assert linked.completed_workout_id == old_id
    assert ambiguities == []


def test_plan_candidate_uses_snapshot_name(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    athlete_id = _athlete_id(client, registered_user)
    day = date(2026, 8, 5)
    am, pm = _wid(), _wid()
    named = _plan(athlete_id, day, "hidden notes")
    named.params = {"snapshot": {"name": "Sweet spot"}}
    session.add_all(
        [
            named,
            _plan(athlete_id, day, "Other"),
            _workout(athlete_id, am, day, "AM"),
            _workout(athlete_id, pm, day, "PM"),
        ]
    )
    session.flush()

    ambiguities = match_workouts_to_plans(session, athlete_id, [am, pm])
    titles = {c.title for c in ambiguities[0].plans}
    assert "Sweet spot" in titles
    assert "Other" in titles
