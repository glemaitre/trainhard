from __future__ import annotations

import pytest
from trainhard_hub.sdk import Client


@pytest.mark.parametrize(
    ("per_kg", "expected_params"),
    [(False, {}), (True, {"per_kg": "true"})],
)
def test_power_curve_per_kg_parameter(
    monkeypatch: pytest.MonkeyPatch,
    per_kg: bool,
    expected_params: dict[str, str],
) -> None:
    client = Client()
    captured: dict[str, str] = {}

    def fake_get(path: str, params: dict[str, str] | None = None):
        assert path == "/api/athletes/athlete-id/power-curve"
        captured.update(params or {})
        return {"points": [], "per_kg": per_kg}

    monkeypatch.setattr(client, "_get", fake_get)
    try:
        frame = client.power_curve("athlete-id", per_kg=per_kg)
    finally:
        client.close()

    assert captured == expected_params
    assert frame.attrs["per_kg"] is per_kg


def test_power_curve_after_work_and_durability_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = Client()
    captured: list[tuple[str, dict[str, str]]] = []

    def fake_get(path: str, params: dict[str, str] | None = None):
        captured.append((path, dict(params or {})))
        if path.endswith("/durability"):
            return {"levels": []}
        return {"points": [], "per_kg": False}

    monkeypatch.setattr(client, "_get", fake_get)
    try:
        client.power_curve("athlete-id", after_kj_per_kg=1.5, exclude_outliers=False)
        client.durability(
            "athlete-id",
            period="1y",
            work_unit="kj_per_kg",
            per_kg=True,
            exclude_outliers=False,
        )
    finally:
        client.close()

    assert captured == [
        (
            "/api/athletes/athlete-id/power-curve",
            {"exclude_outliers": "false", "after_kj_per_kg": "1.5"},
        ),
        (
            "/api/athletes/athlete-id/durability",
            {
                "period": "1y",
                "work_unit": "kj_per_kg",
                "per_kg": "true",
                "exclude_outliers": "false",
            },
        ),
    ]
