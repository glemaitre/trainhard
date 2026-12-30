from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from trainhard_hub.infrastructure.database.models import AthleteThresholdEvent, Ride, Workout
from trainhard_hub.infrastructure.database.session import session_scope

from trainhard import compute_pmc


def test_athletes_requires_auth(client: TestClient) -> None:
    resp = client.get("/api/athletes")
    assert resp.status_code == 401


def test_workout_summary_reports_ride_duration_and_distance(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9

    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date(2026, 8, 23),
                title="FIT-only ride",
            )
        )
        session.flush()
        session.add(
            Ride(
                workout_id=workout_id,
                total_elapsed_time_s=5400,
                total_distance_m=42000,
            )
        )

    listed = client.get(f"/api/athletes/{athlete_id}/workouts", headers=headers)
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["workout_id"] == workout_id)
    assert row["total_time_actual_h"] == 1.5
    assert row["distance_actual_m"] == 42000
    assert row["template_group"] is None


def test_workout_summary_reports_tagged_template_group(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    template = next(item for item in templates if item["name"].startswith("Maximal Aerobic Power"))
    workout_id = uuid.uuid4().int % 10**9

    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date(2026, 8, 13),
                title="Outdoor ride",
                completed=True,
                template_id=template["template_id"],
            )
        )

    listed = client.get(f"/api/athletes/{athlete_id}/workouts", headers=headers)
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["workout_id"] == workout_id)
    assert row["template_group"] == template["group"]


def test_workout_summary_inherits_linked_plan_template_group(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    template = next(item for item in templates if item["name"].startswith("Maximal Aerobic Power"))
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                title="Linked ride",
                completed=True,
            )
        )
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    listed = client.get(f"/api/athletes/{athlete_id}/workouts", headers=headers)
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["workout_id"] == workout_id)
    assert row["template_group"] == template["group"]


def test_athletes_list_empty_for_new_user(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    resp = client.get(
        "/api/athletes",
        headers={"Authorization": f"Bearer {registered_user['token']}"},
    )
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_patch_athlete_thresholds(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    assert athlete_id

    patched = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 280,
            "map_watts": 355,
            "ftp_source": "ftp_20min",
            "map_source": "estimate",
            "threshold_effective_on": "2026-08-01",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["ftp_watts"] == 280
    assert body["map_watts"] == 355
    assert body["ftp_source"] == "ftp_20min"
    assert body["map_source"] == "estimate"
    assert body["thresholds_updated_at"] is not None

    fetched = client.get(f"/api/athletes/{athlete_id}", headers=headers)
    assert fetched.json()["ftp_watts"] == 280
    assert fetched.json()["map_watts"] == 355

    hr = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "hr_max_bpm": 191,
            "hr_source": "observed",
            "threshold_effective_on": "2026-08-01",
        },
    )
    assert hr.status_code == 200, hr.text
    assert hr.json()["hr_max_bpm"] == 191
    assert hr.json()["hr_source"] == "observed"
    assert hr.json()["thresholds_updated_at"] is not None


def test_patch_threshold_requires_effective_date_but_other_edits_do_not(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]

    missing_date = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 275},
    )
    assert missing_date.status_code == 422
    assert "threshold_effective_on" in missing_date.text

    name_only = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"first_name": "Date-free"},
    )
    assert name_only.status_code == 200, name_only.text
    assert name_only.json()["first_name"] == "Date-free"


def test_weight_threshold_cache_history_effective_and_delete(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    for effective_on, value in (("2026-01-01", 70), ("2026-02-01", 72)):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={
                "weight_kg": value,
                "weight_source": "manual",
                "threshold_effective_on": effective_on,
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["weight_kg"] == value
        assert response.json()["weight_source"] == "manual"

    history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": "weight_kg"},
    )
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 2
    assert [item["value"] for item in history.json()["items"]] == [72.0, 70.0]

    effective = client.get(
        f"/api/athletes/{athlete_id}/thresholds/effective",
        headers=headers,
        params={"on": "2026-01-15"},
    )
    assert effective.status_code == 200, effective.text
    assert effective.json()["weight_kg"] == {
        "value": 70.0,
        "source": "manual",
        "effective_on": "2026-01-01",
    }

    newest_id = history.json()["items"][0]["id"]
    deleted = client.delete(f"/api/athletes/{athlete_id}/thresholds/{newest_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text
    restored = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert restored["weight_kg"] == 70.0
    assert restored["weight_source"] == "manual"


def test_weight_rejects_out_of_range_values(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    for value in (29, 201):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={
                "weight_kg": value,
                "weight_source": "manual",
                "threshold_effective_on": "2026-01-01",
            },
        )
        assert response.status_code == 422


def test_threshold_events_save_upsert_and_effective_earliest_fallback(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]

    created = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 260,
            "ftp_source": "manual",
            "map_watts": 330,
            "map_source": "manual",
            "threshold_effective_on": "2026-02-01",
        },
    )
    assert created.status_code == 200, created.text

    updated = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 265,
            "threshold_effective_on": "2026-02-01",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["ftp_watts"] == 265
    assert updated.json()["ftp_source"] == "manual"

    ftp_history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": "ftp", "page": 1, "page_size": 10},
    )
    assert ftp_history.status_code == 200, ftp_history.text
    assert ftp_history.json()["total"] == 1
    assert ftp_history.json()["items"][0]["value"] == 265
    assert ftp_history.json()["items"][0]["source"] == "manual"

    map_history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": "map", "page": 1, "page_size": 10},
    )
    assert map_history.status_code == 200, map_history.text
    assert [item["value"] for item in map_history.json()["items"]] == [330]

    before_history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/effective",
        headers=headers,
        params={"on": "2020-01-01"},
    )
    assert before_history.status_code == 200, before_history.text
    assert before_history.json() == {
        "ftp": {"value": 265.0, "source": "manual", "effective_on": "2026-02-01"},
        "map": {"value": 330.0, "source": "manual", "effective_on": "2026-02-01"},
        "hr_max": None,
        "weight_kg": None,
        "lthr": None,
        "lt1_watts": None,
        "lt1_hr": None,
        "lt2_watts": None,
        "lt2_hr": None,
        "vt1_watts": None,
        "vt1_hr": None,
        "vt2_watts": None,
        "vt2_hr": None,
    }


def test_threshold_history_pagination_and_access_control(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    for effective_on, value in (
        ("2026-01-01", 250),
        ("2026-02-01", 260),
        ("2026-03-01", 270),
    ):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={
                "ftp_watts": value,
                "ftp_source": "manual",
                "threshold_effective_on": effective_on,
            },
        )
        assert response.status_code == 200, response.text

    first_page = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": "ftp", "page": 1, "page_size": 2},
    )
    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["total"] == 3
    assert first_page.json()["page"] == 1
    assert first_page.json()["page_size"] == 2
    assert [item["effective_on"] for item in first_page.json()["items"]] == [
        "2026-03-01",
        "2026-02-01",
    ]

    outsider = make_user(role="athlete")
    assert outsider["token"]
    blocked = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers={"Authorization": f"Bearer {outsider['token']}"},
        params={"metric": "ftp"},
    )
    assert blocked.status_code == 403


def test_delete_threshold_event_recomputes_fallback_and_clear(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]

    for payload in (
        {
            "ftp_watts": 250,
            "ftp_source": "manual",
            "threshold_effective_on": "2026-01-01",
        },
        {
            "ftp_watts": None,
            "ftp_source": None,
            "threshold_effective_on": "2026-02-01",
        },
    ):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 200, response.text

    cleared = client.get(f"/api/athletes/{athlete_id}", headers=headers)
    assert cleared.json()["ftp_watts"] is None
    assert cleared.json()["ftp_source"] is None

    history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": "ftp"},
    ).json()["items"]
    clear_event = next(item for item in history if item["effective_on"] == "2026-02-01")
    fallback_event = next(item for item in history if item["effective_on"] == "2026-01-01")

    outsider = make_user(role="athlete")
    assert outsider["token"]
    blocked = client.delete(
        f"/api/athletes/{athlete_id}/thresholds/{clear_event['id']}",
        headers={"Authorization": f"Bearer {outsider['token']}"},
    )
    assert blocked.status_code == 403

    missing = client.delete(f"/api/athletes/{athlete_id}/thresholds/0", headers=headers)
    assert missing.status_code == 404

    deleted = client.delete(
        f"/api/athletes/{athlete_id}/thresholds/{clear_event['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text
    fallback = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert fallback["ftp_watts"] == 250
    assert fallback["ftp_source"] == "manual"

    deleted = client.delete(
        f"/api/athletes/{athlete_id}/thresholds/{fallback_event['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text
    empty = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert empty["ftp_watts"] is None
    assert empty["ftp_source"] is None


_NEW_METRIC_FIELDS = {
    "lthr": ("lthr_bpm", "lthr_source"),
    "lt1_watts": ("lt1_watts", "lt1_watts_source"),
    "lt1_hr": ("lt1_hr_bpm", "lt1_hr_source"),
    "lt2_watts": ("lt2_watts", "lt2_watts_source"),
    "lt2_hr": ("lt2_hr_bpm", "lt2_hr_source"),
    "vt1_watts": ("vt1_watts", "vt1_watts_source"),
    "vt1_hr": ("vt1_hr_bpm", "vt1_hr_source"),
    "vt2_watts": ("vt2_watts", "vt2_watts_source"),
    "vt2_hr": ("vt2_hr_bpm", "vt2_hr_source"),
}


def _physiology_payload(effective_on: str, increment: int = 0) -> dict[str, object]:
    return {
        "lthr_bpm": 170 + increment,
        "lthr_source": "lthr_30min",
        "lt1_watts": 220 + increment,
        "lt1_watts_source": "lactate_mod_dmax",
        "lt1_hr_bpm": 150 + increment,
        "lt1_hr_source": "lactate_baseline_4mmol",
        "lt2_watts": 260 + increment,
        "lt2_watts_source": "mlss_30min",
        "lt2_hr_bpm": 170 + increment,
        "lt2_hr_source": "field_proxy",
        "vt1_watts": 210 + increment,
        "vt1_watts_source": "cpet_ramp",
        "vt1_hr_bpm": 140 + increment,
        "vt1_hr_source": "cpet_step",
        "vt2_watts": 280 + increment,
        "vt2_watts_source": "talk_test",
        "vt2_hr_bpm": 180 + increment,
        "vt2_hr_source": "manual",
        "threshold_effective_on": effective_on,
    }


def test_zone_references_default_and_change_without_threshold_events(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    detail = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert detail["power_zone_reference"] == "esie"
    assert detail["hr_zone_reference"] == "esie"
    assert all(detail[field] is None for fields in _NEW_METRIC_FIELDS.values() for field in fields)

    for convention in ("coggan", "esie", "lactate", "ventilatory"):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={"power_zone_reference": convention, "hr_zone_reference": convention},
        )
        assert response.status_code == 200, response.text
        assert response.json()["power_zone_reference"] == convention
        assert response.json()["hr_zone_reference"] == convention

    with session_scope() as session:
        event_count = session.scalar(
            select(func.count())
            .select_from(AthleteThresholdEvent)
            .where(AthleteThresholdEvent.athlete_id == uuid.UUID(athlete_id))
        )
    assert event_count == 0

    for payload in (
        {"power_zone_reference": None},
        {"hr_zone_reference": None},
        {"power_zone_reference": "invalid"},
        {"hr_zone_reference": "invalid"},
    ):
        response = client.patch(f"/api/athletes/{athlete_id}", headers=headers, json=payload)
        assert response.status_code == 422, payload


def test_physiology_thresholds_update_all_cached_fields(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    payload = _physiology_payload("2026-03-01", increment=5)
    payload.update({"hr_max_bpm": 190, "hr_source": "manual"})

    response = client.patch(f"/api/athletes/{athlete_id}", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    fetched = client.get(f"/api/athletes/{athlete_id}", headers=headers)
    assert fetched.status_code == 200, fetched.text
    expected = {key: value for key, value in payload.items() if key != "threshold_effective_on"}
    for field, value in expected.items():
        assert response.json()[field] == value, field
        assert fetched.json()[field] == value, field


def test_physiology_thresholds_resolve_effective_dates_and_earliest_fallback(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    first = _physiology_payload("2026-02-01")
    second = _physiology_payload("2026-03-01", increment=10)
    for payload in (first, second):
        response = client.patch(f"/api/athletes/{athlete_id}", headers=headers, json=payload)
        assert response.status_code == 200, response.text

    for on, expected, effective_on in (
        ("2020-01-01", first, "2026-02-01"),
        ("2026-02-15", first, "2026-02-01"),
        ("2026-03-15", second, "2026-03-01"),
    ):
        response = client.get(
            f"/api/athletes/{athlete_id}/thresholds/effective",
            headers=headers,
            params={"on": on},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert set(body) == {"ftp", "map", "hr_max", "weight_kg", *_NEW_METRIC_FIELDS}
        for metric, (value_field, source_field) in _NEW_METRIC_FIELDS.items():
            assert body[metric] == {
                "value": expected[value_field],
                "source": expected[source_field],
                "effective_on": effective_on,
            }


@pytest.mark.parametrize("metric", tuple(_NEW_METRIC_FIELDS))
def test_physiology_threshold_history_clear_and_delete_recompute_cache(
    client: TestClient,
    registered_user: dict[str, str],
    metric: str,
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    value_field, source_field = _NEW_METRIC_FIELDS[metric]
    template = _physiology_payload("2026-01-01")
    source = str(template[source_field])
    first = float(template[value_field])
    second = first + 5

    for effective_on, value, event_source in (
        ("2026-01-01", first, source),
        ("2026-02-01", second, source),
        ("2026-03-01", None, None),
    ):
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={
                value_field: value,
                source_field: event_source,
                "threshold_effective_on": effective_on,
            },
        )
        assert response.status_code == 200, response.text

    cleared = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert cleared[value_field] is None
    assert cleared[source_field] is None

    history = client.get(
        f"/api/athletes/{athlete_id}/thresholds/history",
        headers=headers,
        params={"metric": metric},
    )
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 3
    items = history.json()["items"]
    assert [item["metric"] for item in items] == [metric] * 3
    assert [item["value"] for item in items] == [None, second, first]
    assert [item["source"] for item in items] == [None, source, source]

    for item, (expected_value, expected_source) in zip(
        items,
        ((second, source), (first, source), (None, None)),
        strict=True,
    ):
        deleted = client.delete(
            f"/api/athletes/{athlete_id}/thresholds/{item['id']}",
            headers=headers,
        )
        assert deleted.status_code == 204, deleted.text
        detail = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
        assert detail[value_field] == expected_value
        assert detail[source_field] == expected_source


def test_new_threshold_fields_require_an_effective_date(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    for fields in _NEW_METRIC_FIELDS.values():
        for field in fields:
            response = client.patch(
                f"/api/athletes/{athlete_id}",
                headers=headers,
                json={field: None},
            )
            assert response.status_code == 422, field
            assert "threshold_effective_on" in response.text


def test_physiology_threshold_validation_rejects_invalid_bounds_sources_and_ordering(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    invalid_payloads = (
        {"hr_max_bpm": 99},
        {"hr_max_bpm": 241},
        {"ftp_watts": 0},
        {"map_watts": -1},
        {"lt1_watts": 0},
        {"lt2_watts": -1},
        {"vt1_watts": 0},
        {"vt2_watts": -1},
        {"vt2_watts": 3001},
        {"lthr_bpm": 0},
        {"lthr_bpm": 39},
        {"lthr_bpm": 241},
        {"lt1_hr_bpm": 39},
        {"lt2_hr_bpm": 241},
        {"vt1_hr_bpm": 0},
        {"vt2_hr_bpm": 241},
        {"lthr_source": "cpet_ramp"},
        {"lt1_watts_source": "cpet_ramp"},
        {"vt1_hr_source": "lactate_mod_dmax"},
        {"lt1_watts": 250, "lt2_watts": 250},
        {"lt1_watts": 251, "lt2_watts": 250},
        {"vt1_watts": 250, "vt2_watts": 250},
        {"vt1_watts": 251, "vt2_watts": 250},
        {"lt1_hr_bpm": 160, "lt2_hr_bpm": 160},
        {"lt1_hr_bpm": 161, "lt2_hr_bpm": 160},
        {"vt1_hr_bpm": 150, "vt2_hr_bpm": 150},
        {"vt1_hr_bpm": 151, "vt2_hr_bpm": 150},
    )
    for payload in invalid_payloads:
        response = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={**payload, "threshold_effective_on": "2026-01-01"},
        )
        assert response.status_code == 422, payload


def test_threshold_ordering_allows_sequential_raises(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    for payload in (
        {
            "lt1_watts": 200,
            "lt2_watts": 300,
            "threshold_effective_on": "2026-01-01",
        },
        {"lt1_watts": 350, "threshold_effective_on": "2026-02-01"},
        {"lt2_watts": 400, "threshold_effective_on": "2026-02-01"},
    ):
        response = client.patch(f"/api/athletes/{athlete_id}", headers=headers, json=payload)
        assert response.status_code == 200, response.text
    assert response.json()["lt1_watts"] == 350
    assert response.json()["lt2_watts"] == 400


def test_patch_athlete_rejects_tp_athlete_id(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    response = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"tp_athlete_id": 4242},
    )
    assert response.status_code == 422, response.text
    detail = client.get(f"/api/athletes/{athlete_id}", headers=headers).json()
    assert detail["tp_athlete_id"] is None


def test_athletes_list_reports_triage_metrics(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today()

    empty = client.get("/api/athletes", headers=headers)
    assert empty.status_code == 200, empty.text
    row = next(item for item in empty.json() if item["athlete_id"] == athlete_id)
    assert row["last_ride_day"] is None
    assert row["ftp_watts"] is None
    assert row["ctl"] is None
    assert row["atl"] is None
    assert row["tsb"] is None

    threshold = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 280,
            "ftp_source": "manual",
            "threshold_effective_on": (today - timedelta(days=30)).isoformat(),
        },
    )
    assert threshold.status_code == 200, threshold.text

    with session_scope() as session:
        session.add_all(
            [
                Workout(
                    workout_id=uuid.uuid4().int % 10**12,
                    athlete_id=uuid.UUID(athlete_id),
                    workout_day=today - timedelta(days=10),
                    completed=True,
                    tss_actual=100.0,
                ),
                Workout(
                    workout_id=uuid.uuid4().int % 10**12,
                    athlete_id=uuid.UUID(athlete_id),
                    workout_day=today - timedelta(days=2),
                    completed=True,
                    tss_actual=50.0,
                ),
                Workout(
                    workout_id=uuid.uuid4().int % 10**12,
                    athlete_id=uuid.UUID(athlete_id),
                    workout_day=today - timedelta(days=1),
                    title="Planned only",
                    completed=False,
                    tss_planned=30.0,
                ),
                Workout(
                    workout_id=uuid.uuid4().int % 10**12,
                    athlete_id=uuid.UUID(athlete_id),
                    workout_day=today + timedelta(days=5),
                    title="Future plan",
                    completed=False,
                    tss_planned=999.0,
                ),
            ]
        )

    listed = client.get("/api/athletes", headers=headers)
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["athlete_id"] == athlete_id)
    expected = compute_pmc(
        {
            today - timedelta(days=10): 100.0,
            today - timedelta(days=2): 50.0,
            today - timedelta(days=1): 30.0,
        },
        start=today - timedelta(days=10),
        end=today,
    )[-1]
    assert row["last_ride_day"] == (today - timedelta(days=2)).isoformat()
    assert row["ftp_watts"] == 280.0
    assert row["ctl"] == pytest.approx(expected.ctl)
    assert row["atl"] == pytest.approx(expected.atl)
    assert row["tsb"] == pytest.approx(expected.tsb)
