from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from trainhard_hub.domain.workouts.templates import FTP_OVER_MAP
from trainhard_hub.infrastructure.database.models import PlannedWorkout, Workout


def test_planned_workout_crud(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    assert athlete_id

    templates = client.get("/api/workout-templates", headers=headers)
    assert templates.status_code == 200
    assert templates.json()
    template_id = templates.json()[0]["template_id"]

    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template_id, "planned_day": date.today().isoformat()},
    )
    assert created.status_code == 200, created.text
    planned_id = created.json()["id"]
    assert created.json()["estimated_tss"] > 0
    assert created.json()["ftp_used"] is None
    assert created.json()["template_name"] == templates.json()[0]["name"]

    renamed = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"name": "Custom"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["snapshot_name"] == "Custom"
    assert renamed.json()["template_name"] == templates.json()[0]["name"]

    listed = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
    )
    assert listed.status_code == 200
    assert any(row["id"] == planned_id for row in listed.json())

    detail = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == planned_id

    intruder = make_user(role="athlete")
    intruder_headers = {"Authorization": f"Bearer {intruder['token']}"}
    forbidden = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=intruder_headers,
    )
    assert forbidden.status_code == 403

    missing = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id + 1}",
        headers=headers,
    )
    assert missing.status_code == 404

    deleted = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert deleted.status_code == 204


def test_planned_workout_prefers_stored_ftp(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]

    patched = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 290,
            "ftp_source": "manual",
            "threshold_effective_on": date.today().isoformat(),
            "settings_patch": {
                "powerZones": [{"workoutTypeId": 0, "threshold": 250, "zones": []}],
            },
        },
    )
    assert patched.status_code == 200, patched.text

    templates = client.get("/api/workout-templates", headers=headers)
    template_id = templates.json()[0]["template_id"]
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template_id, "planned_day": date.today().isoformat()},
    )
    assert created.status_code == 200, created.text
    assert created.json()["ftp_used"] == 290


def test_planned_workout_without_template(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    block_layout = {
        "nodes": [
            {
                "type": "step",
                "label": "Z2 · Endurance",
                "end": {"kind": "time", "duration_s": 3600},
                "power": {"basis": "ftp", "min": 0.56, "max": 0.75},
            }
        ],
        "duration_behavior": "fill",
        "remaining_target": {"basis": "free"},
    }

    missing_block_layout = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"planned_day": date.today().isoformat(), "name": "From scratch"},
    )
    assert missing_block_layout.status_code == 400, missing_block_layout.text

    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": date.today().isoformat(),
            "name": "From scratch",
            "group": "power_interval",
            "block_layout": block_layout,
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["template_id"] is None
    assert body["snapshot_name"] == "From scratch"
    assert body["template_name"] is None
    assert body["template_group"] == "power_interval"
    assert body["estimated_duration_h"] == 1.0
    assert body["estimated_tss"] > 0
    source = body["snapshot_source_block_layout"]
    assert source["nodes"][0]["power"]["basis"] == "ftp"
    assert source["nodes"][0]["power"]["value"] == pytest.approx(0.655)
    assert "min" not in source["nodes"][0]["power"]
    assert "max" not in source["nodes"][0]["power"]
    assert source["default_power"]["basis"] == "map"
    assert source["default_power"]["value"] == 0.575
    assert "remaining_target" not in source

    patched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{body['id']}",
        headers=headers,
        json={"name": "Renamed", "total_duration_s": 5400},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["snapshot_name"] == "Renamed"
    assert patched.json()["template_group"] == "power_interval"
    assert patched.json()["estimated_duration_h"] == 1.5


def test_template_catalog_is_readable_by_athletes_and_writable_by_coaches(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach_headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete = make_user(role="athlete")
    athlete_headers = {"Authorization": f"Bearer {athlete['token']}"}
    listed = client.get("/api/workout-templates", headers=athlete_headers)
    assert listed.status_code == 200
    catalog = listed.json()
    seeded_ids = {row["id"] for row in catalog}
    assert {
        f"grappe-session-{number:02d}" for number in range(1, 20) if number not in {2, 14, 15}
    } <= seeded_ids
    assert "grappe-session-02" not in seeded_ids
    assert "grappe-session-14" not in seeded_ids
    assert "grappe-session-15" not in seeded_ids
    assert {
        "grappe-session-01",
        "grappe-session-08",
        "grappe-session-11",
    } <= seeded_ids
    assert {
        "grappe-i1-recovery-60",
        "grappe-i7-10x10s",
        "coggan-ana-5x2",
    }.isdisjoint(seeded_ids)
    force = next(row for row in catalog if row["id"] == "grappe-session-11")
    assert force["group"] == "cadence_force"
    assert force["block_layout"]["nodes"][1]["nodes"][0]["cadence"]["target"] == 45
    endurance_names = [
        row["name"]
        for row in catalog
        if row["group"] == "endurance" and str(row["id"]).startswith("grappe-session-")
    ]
    assert endurance_names[:9] == [
        "Recovery",
        "Base Endurance - Short",
        "Base Endurance - Long",
        "Critical Endurance - Short",
        "Critical Endurance - Long",
        "Supra-critical Endurance",
        "Rhythm Interval - Short",
        "Rhythm - Short",
        "Rhythm - Long",
    ]
    power_names = [
        row["name"]
        for row in catalog
        if row["group"] == "power_interval" and str(row["id"]).startswith("grappe-session-")
    ]
    assert power_names == [
        "Anaerobic Threshold Power",
        "Maximal Aerobic Power — Short",
        "Maximal Aerobic Power — Long",
        "Lactate Tolerance",
    ]
    for template_id, easy_pct_map, hard_pct_map in (
        ("grappe-session-07", 0.575, 0.8),
        ("grappe-session-08", 0.7, 1.0),
        ("grappe-session-09", 0.7, 1.0),
    ):
        interval = next(row for row in catalog if row["id"] == template_id)
        steps = interval["block_layout"]["nodes"][0]["nodes"]
        assert [step["power"]["value"] for step in steps] == [easy_pct_map, hard_pct_map]
    sprint_names = [
        row["name"]
        for row in catalog
        if row["group"] == "sprint" and str(row["id"]).startswith("grappe-session-")
    ]
    assert sprint_names == ["Maximal Strength"]

    template_id = f"test-catalog-{uuid.uuid4().hex[:8]}"
    payload = {
        "id": template_id,
        "name": "Catalog permissions",
        "group": "endurance",
        "description": "Test template",
        "default_duration_s": 600,
        "block_layout": {
            "nodes": [
                {
                    "type": "step",
                    "duration_s": 600,
                    "label": "Steady",
                    "power": {"basis": "ftp", "value": 0.6},
                }
            ],
            "duration_behavior": "repeat",
            "default_power": {"basis": "ftp", "value": 0.6},
        },
    }
    forbidden = client.post("/api/workout-templates", headers=athlete_headers, json=payload)
    assert forbidden.status_code == 403
    created = client.post("/api/workout-templates", headers=coach_headers, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["id"] == template_id
    assert created.json()["block_layout"]["duration_behavior"] == "fill"


def test_template_estimate_covers_default_power_for_leftover_duration(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    template_id = f"test-leftover-{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/workout-templates",
        headers=headers,
        json={
            "id": template_id,
            "name": "Leftover fill",
            "group": "endurance",
            "description": "Half the ride is default power",
            "default_duration_s": 1200,
            "block_layout": {
                "nodes": [
                    {
                        "type": "step",
                        "duration_s": 600,
                        "label": "Threshold",
                        "power": {"basis": "ftp", "value": 1.0},
                    }
                ],
                "duration_behavior": "fill",
                "default_power": {"basis": "map", "value": 0.575},
            },
        },
    )
    assert created.status_code == 200, created.text

    listed = client.get("/api/workout-templates", headers=headers)
    template = next(row for row in listed.json() if row["id"] == template_id)

    default_pct_ftp = 0.575 / FTP_OVER_MAP
    intensity = ((600 * 1.0**4 + 600 * default_pct_ftp**4) / 1200) ** 0.25
    assert template["duration_h"] == pytest.approx(1200 / 3600)
    assert template["intensity_factor"] == pytest.approx(intensity)
    assert template["tss"] == pytest.approx(1200 / 3600 * intensity**2 * 100)
    assert [seg["duration_s"] for seg in template["segments"]] == [600, 600]


def test_native_threshold_snapshot_is_immutable_and_linked_plan_rejects_patch(
    client: TestClient,
    registered_user: dict[str, str],
    session: Session,
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers).json()
    athlete_id = me["owned_athlete_id"]
    today = date.today().isoformat()
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 300,
            "ftp_source": "manual",
            "map_watts": 400,
            "map_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert thresholds.status_code == 200, thresholds.text

    template_id = f"test-map-{uuid.uuid4().hex[:8]}"
    template_payload = {
        "id": template_id,
        "name": "Native MAP",
        "group": "power_interval",
        "description": "Native MAP snapshot",
        "default_duration_s": 1200,
        "block_layout": {
            "nodes": [
                {
                    "type": "step",
                    "duration_s": 1200,
                    "label": "MAP work",
                    "power": {"basis": "map", "value": 0.8},
                }
            ],
            "duration_behavior": "fill",
            "default_power": {"basis": "map", "value": 0.5},
        },
    }
    created_template = client.post(
        "/api/workout-templates",
        headers=headers,
        json=template_payload,
    )
    assert created_template.status_code == 200, created_template.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "template_id": template_id,
            "planned_day": today,
            "name": "Snapshot name",
        },
    )
    assert planned.status_code == 200, planned.text
    plan = planned.json()
    assert plan["ftp_used"] == 300
    assert plan["map_used"] == 400
    assert plan["snapshot_source_block_layout"]["nodes"][0]["type"] == "step"
    assert plan["snapshot_block_layout"][0]["power"] == {"basis": "map", "value": 0.8}
    assert plan["snapshot_block_layout"][0]["resolved_watts"] == 320
    assert plan["notes"] == "Native MAP snapshot"

    changed_payload = template_payload["block_layout"] | {
        "nodes": [
            {
                "type": "step",
                "duration_s": 1200,
                "label": "Changed",
                "power": {"basis": "map", "value": 0.5},
            }
        ]
    }
    changed = client.patch(
        f"/api/workout-templates/{template_id}",
        headers=headers,
        json={"block_layout": changed_payload},
    )
    assert changed.status_code == 200, changed.text
    unchanged = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}",
        headers=headers,
    ).json()
    assert unchanged["snapshot_block_layout"][0]["power"]["value"] == 0.8

    patched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}",
        headers=headers,
        json={"total_duration_s": 600},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["estimated_duration_h"] == 1 / 6

    workout_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    notes = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}",
        headers=headers,
        json={"notes": "still the plan's description"},
    )
    assert notes.status_code == 200, notes.text
    assert notes.json()["notes"] == "still the plan's description"
    moved = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}",
        headers=headers,
        json={"planned_day": date.today().isoformat()},
    )
    assert moved.status_code == 409


def test_notes_only_patch_does_not_rebuild_snapshot(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 250,
            "ftp_source": "manual",
            "threshold_effective_on": today,
        },
    )
    templates = client.get("/api/workout-templates", headers=headers).json()
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": today},
    )
    assert created.status_code == 200, created.text
    plan = created.json()
    ftp_used = plan["ftp_used"]
    tss = plan["estimated_tss"]
    client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 400,
            "ftp_source": "manual",
            "threshold_effective_on": today,
        },
    )
    patched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan['id']}",
        headers=headers,
        json={"notes": "Keep the frozen TSS"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["notes"] == "Keep the frozen TSS"
    assert patched.json()["ftp_used"] == ftp_used
    assert patched.json()["estimated_tss"] == tss


def test_detach_template_keeps_source_layout(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "template_id": templates[0]["template_id"],
            "planned_day": date.today().isoformat(),
            "name": "Keep me",
        },
    )
    assert created.status_code == 200, created.text
    source = created.json()["snapshot_source_block_layout"]
    patched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{created.json()['id']}",
        headers=headers,
        json={"template_id": None},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["template_id"] is None
    assert patched.json()["snapshot_name"] == "Keep me"
    assert patched.json()["snapshot_source_block_layout"] == source


def test_link_rejects_mismatched_calendar_day(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    workout_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date(2020, 1, 1),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 400
    assert "same calendar day" in linked.json()["detail"]


def test_linked_plan_can_switch_template(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    assert len(templates) >= 2
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    planned_id = planned.json()["id"]
    original_name = planned.json()["template_name"]
    workout_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    switched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"template_id": templates[1]["template_id"]},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["template_id"] == templates[1]["template_id"]
    assert switched.json()["template_name"] != original_name


def test_link_rejects_replacing_an_existing_link(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    planned_id = planned.json()["id"]
    first_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    second_id = first_id + 1
    session.add(
        Workout(
            workout_id=first_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.add(
        Workout(
            workout_id=second_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": first_id},
    )
    assert linked.status_code == 200, linked.text
    replaced = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": second_id},
    )
    assert replaced.status_code == 409
    kept = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert kept.json()["completed_workout_id"] == first_id


def test_prescription_patch_survives_archived_template(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    template_id = f"test-archive-{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/workout-templates",
        headers=headers,
        json={
            "id": template_id,
            "name": "Archive after plan",
            "group": "endurance",
            "description": "Temporary",
            "default_duration_s": 1800,
            "block_layout": {
                "nodes": [
                    {
                        "type": "step",
                        "duration_s": 1800,
                        "label": "Steady",
                        "power": {"basis": "ftp", "value": 0.65},
                    }
                ],
                "duration_behavior": "fill",
                "default_power": {"basis": "ftp", "value": 0.65},
            },
        },
    )
    assert created.status_code == 200, created.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template_id, "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    archived = client.delete(f"/api/workout-templates/{template_id}", headers=headers)
    assert archived.status_code == 200, archived.text
    patched = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}",
        headers=headers,
        json={"total_duration_s": 3600},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["estimated_duration_h"] == 1


def test_unlink_and_delete_linked_plan(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    planned_id = planned.json()["id"]
    workout_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    blocked = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert blocked.status_code == 409
    unlinked = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
    )
    assert unlinked.status_code == 200, unlinked.text
    assert unlinked.json()["completed_workout_id"] is None
    deleted = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert deleted.status_code == 204


def test_planned_route_persistence_and_link_visibility(
    client: TestClient, registered_user: dict[str, str], session: Session
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 250,
            "ftp_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert thresholds.status_code == 200, thresholds.text
    template_id = client.get("/api/workout-templates", headers=headers).json()[0]["template_id"]
    planned_route = {
        "version": 1,
        "waypoints": [
            {"lat": 45.0, "lng": 6.0},
            {"lat": 45.1, "lng": 6.1},
        ],
        "points": [
            {"lat": 45.0, "lng": 6.0, "elevation_m": 500, "distance_m": 0},
            {"lat": 45.1, "lng": 6.1, "elevation_m": 550, "distance_m": 1000},
        ],
        "distance_m": 1000,
        "ascent_m": 50,
        "descent_m": 0,
    }
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "template_id": template_id,
            "planned_day": today,
            "planned_route": planned_route,
        },
    )
    assert created.status_code == 200, created.text
    plan = created.json()
    planned_id = plan["id"]
    assert plan["planned_route"] == planned_route

    listed = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
    )
    listed_plan = next(item for item in listed.json() if item["id"] == planned_id)
    assert "planned_route" not in listed_plan

    changed_threshold = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 400,
            "ftp_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert changed_threshold.status_code == 200, changed_threshold.text
    edited_route = planned_route | {
        "waypoints": [
            {"lat": 45.01, "lng": 6.01},
            planned_route["waypoints"][1],
        ]
    }
    route_only = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"planned_route": edited_route},
    )
    assert route_only.status_code == 200, route_only.text
    assert route_only.json()["planned_route"] == edited_route
    assert route_only.json()["ftp_used"] == plan["ftp_used"]
    assert route_only.json()["estimated_tss"] == plan["estimated_tss"]

    rebuilt = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"total_duration_s": 600},
    )
    assert rebuilt.status_code == 200, rebuilt.text
    assert rebuilt.json()["planned_route"] == edited_route

    workout_id = 9_000_000_000 + int(uuid.uuid4().hex[:6], 16)
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(athlete_id),
            workout_day=date.today(),
            completed=True,
        )
    )
    session.commit()
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["planned_route"] is None
    session.expire_all()
    stored = session.get(PlannedWorkout, planned_id)
    assert stored is not None
    assert stored.planned_route == edited_route

    blocked = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"planned_route": planned_route},
    )
    assert blocked.status_code == 409

    unlinked = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
    )
    assert unlinked.status_code == 200, unlinked.text
    assert unlinked.json()["planned_route"] == edited_route

    cleared = client.patch(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
        json={"planned_route": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["planned_route"] is None


def test_planned_route_roundtrip_without_elevation(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    template_id = client.get("/api/workout-templates", headers=headers).json()[0]["template_id"]
    planned_route = {
        "version": 1,
        "waypoints": [
            {"lat": 45.0, "lng": 6.0},
            {"lat": 45.1, "lng": 6.1},
        ],
        "points": [
            {"lat": 45.0, "lng": 6.0, "distance_m": 0, "elevation_m": None},
            {"lat": 45.1, "lng": 6.1, "distance_m": 1000, "elevation_m": None},
        ],
        "distance_m": 1000,
        "ascent_m": 0,
        "descent_m": 0,
    }
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "template_id": template_id,
            "planned_day": today,
            "planned_route": planned_route,
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["planned_route"] == planned_route

    fetched = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{created.json()['id']}",
        headers=headers,
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["planned_route"] == planned_route
