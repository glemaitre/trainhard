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
        return {"points": [], "per_kg": per_kg} if per_kg else {"points": []}

    monkeypatch.setattr(client, "_get", fake_get)
    try:
        frame = client.power_curve("athlete-id", per_kg=per_kg)
    finally:
        client.close()

    assert captured == expected_params
    assert frame.attrs["per_kg"] is per_kg
