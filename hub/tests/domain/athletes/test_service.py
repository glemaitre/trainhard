from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import event
from sqlalchemy.orm import Session
from trainhard_hub.domain.athletes.service import weights_on
from trainhard_hub.infrastructure.database.models import AthleteThresholdEvent
from trainhard_hub.infrastructure.database.session import get_engine


def test_weights_on_resolves_many_days_with_one_query(
    session: Session,
    registered_user: dict[str, str],
    make_user,
) -> None:
    athlete_id = uuid.UUID(registered_user["owned_athlete_id"])
    session.add_all(
        [
            AthleteThresholdEvent(
                athlete_id=athlete_id,
                metric="weight_kg",
                value=70.0,
                source="manual",
                effective_on=date(2026, 1, 10),
            ),
            AthleteThresholdEvent(
                athlete_id=athlete_id,
                metric="weight_kg",
                value=72.0,
                source="manual",
                effective_on=date(2026, 1, 20),
            ),
        ]
    )
    session.flush()
    statements: list[str] = []

    def count_weight_queries(*args) -> None:
        statement = args[2]
        if statement.lstrip().startswith("SELECT") and "athlete_threshold_events" in statement:
            statements.append(statement)

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", count_weight_queries)
    try:
        days = [
            date(2026, 1, 1),
            date(2026, 1, 15),
            date(2026, 1, 20),
            date(2026, 2, 1),
            date(2026, 1, 15),
        ]
        assert weights_on(session, athlete_id, days) == {
            date(2026, 1, 1): 70.0,
            date(2026, 1, 15): 70.0,
            date(2026, 1, 20): 72.0,
            date(2026, 2, 1): 72.0,
        }
        assert len(statements) == 1

        statements.clear()
        empty_athlete_id = uuid.UUID(make_user(role="athlete")["owned_athlete_id"])
        assert weights_on(session, empty_athlete_id, days) == {day: None for day in set(days)}
        assert len(statements) == 1
    finally:
        event.remove(engine, "before_cursor_execute", count_weight_queries)
