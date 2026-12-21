from __future__ import annotations

from datetime import date
from uuid import uuid4

from trainhard_hub.domain.ingest.polar_sync import apply_sleep, iso_duration_seconds
from trainhard_hub.infrastructure.database.models import AthleteRecoveryDay


def test_iso_duration_seconds() -> None:
    assert iso_duration_seconds("PT3H11M") == 3 * 3600 + 11 * 60
    assert iso_duration_seconds("PT1H30M") == 5400
    assert iso_duration_seconds(None) is None


def test_apply_sleep_computes_duration() -> None:
    row = AthleteRecoveryDay(athlete_id=uuid4(), date=date(2026, 8, 20), source="polar", raw={})
    apply_sleep(
        row,
        {
            "sleep_start_time": "2026-08-19T23:10:00+02:00",
            "sleep_end_time": "2026-08-20T07:10:00+02:00",
            "sleep_score": 82,
            "light_sleep": 100,
            "deep_sleep": 200,
            "rem_sleep": 300,
            "hypnogram": {"23:10": 2},
        },
    )
    assert row.sleep_duration_s == 8 * 3600
    assert row.sleep_score == 82
    assert row.hypnogram == {"23:10": 2}


def test_apply_recharge_maps_ans_fields() -> None:
    from trainhard_hub.domain.ingest.polar_sync import apply_recharge

    row = AthleteRecoveryDay(athlete_id=uuid4(), date=date(2026, 8, 20), source="polar", raw={})
    apply_recharge(
        row,
        {
            "heart_rate_avg": 52,
            "heart_rate_variability_avg": 48,
            "beat_to_beat_avg": 816,
            "breathing_rate_avg": 13.2,
            "nightly_recharge_status": 3,
            "ans_charge": 1.7,
        },
    )
    assert row.overnight_hr_avg == 52
    assert row.hrv_avg == 48
    assert row.beat_to_beat_avg == 816
    assert row.breathing_rate_avg == 13.2
    assert row.nightly_recharge_status == 3
    assert row.ans_charge == 1.7


def test_apply_activity_accepts_hyphenated_polar_keys() -> None:
    from trainhard_hub.domain.ingest.polar_sync import apply_activity

    row = AthleteRecoveryDay(athlete_id=uuid4(), date=date(2026, 8, 20), source="polar", raw={})
    apply_activity(
        row,
        {
            "date": "2026-08-20",
            "active-steps": 1000,
            "active-calories": 400,
            "active-duration": "PT45M",
            "daily-activity": 70,
        },
    )
    assert row.steps == 1000
    assert row.calories == 400
    assert row.active_duration_s == 45 * 60
    assert row.daily_activity_score == 70


def test_polar_sync_upserts_recovery_day(
    registered_user: dict[str, str], fake_polar: type, test_config
) -> None:
    import asyncio
    import uuid

    from sqlalchemy import select, text
    from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete
    from trainhard_hub.infrastructure.crypto import encrypt
    from trainhard_hub.infrastructure.database.models import Athlete, AthleteRecoveryDay
    from trainhard_hub.infrastructure.database.session import session_scope

    _ = fake_polar
    with session_scope() as sess:
        sess.execute(
            text("UPDATE athletes SET polar_user_id = NULL, polar_access_token_encrypted = NULL")
        )
        sess.execute(text("DELETE FROM athlete_recovery_days"))
    athlete_id = uuid.UUID(registered_user["owned_athlete_id"])
    with session_scope() as sess:
        row = sess.get(Athlete, athlete_id)
        assert row is not None
        row.polar_user_id = 475
        row.polar_access_token_encrypted = encrypt("token", test_config.require_secret_key())
        sess.add(row)

    stats = asyncio.run(sync_polar_athlete(athlete_id, test_config))
    assert stats["days"] >= 1

    with session_scope() as sess:
        day = sess.scalar(
            select(AthleteRecoveryDay).where(
                AthleteRecoveryDay.athlete_id == athlete_id,
                AthleteRecoveryDay.date == date(2026, 8, 20),
            )
        )
        assert day is not None
        assert day.steps == 8421
        assert day.sleep_score == 82
        assert day.hrv_avg == 48
        assert day.beat_to_beat_avg == 816
