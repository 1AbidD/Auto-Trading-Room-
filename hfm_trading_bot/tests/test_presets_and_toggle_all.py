import pytest
from Dashboard import app, _enabled_strategies, BUILTIN_PRESETS


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_toggle_all_strategies(client):
    # Disable all
    res = client.post("/api/strategies/toggle-all", json={"enabled": False})
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "updated"
    assert data["enabled"] is False
    assert not any(data["strategies"].values())

    # Enable all
    res = client.post("/api/strategies/toggle-all", json={"enabled": True})
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "updated"
    assert data["enabled"] is True
    assert all(data["strategies"].values())


def test_presets_list_and_apply(client):
    # List presets
    res = client.get("/api/strategies/presets")
    assert res.status_code == 200
    data = res.get_json()
    assert "presets" in data
    assert len(data["presets"]) >= len(BUILTIN_PRESETS)

    # Apply SMC preset
    res = client.post("/api/strategies/presets/apply", json={"preset_key": "SMC_PRICE_ACTION"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "applied"
    assert data["enabled_count"] == 5
    assert data["strategies"]["ORDER_BLOCK"] is True
    assert data["strategies"]["FVG"] is True
    assert data["strategies"]["BB_MEAN_REVERSION"] is False


def test_custom_preset_lifecycle(client):
    preset_name = "Unit Test Preset"
    strats = ["SNR", "ICT_KILLZONE"]

    # Save
    res = client.post("/api/strategies/presets/save", json={"name": preset_name, "strategies": strats})
    assert res.status_code == 200
    save_data = res.get_json()
    assert save_data["status"] == "saved"
    key = save_data["preset_key"]

    # Apply
    res = client.post("/api/strategies/presets/apply", json={"preset_key": key})
    assert res.status_code == 200
    assert res.get_json()["enabled_count"] == 2

    # Delete
    res = client.post("/api/strategies/presets/delete", json={"preset_key": key})
    assert res.status_code == 200
    assert res.get_json()["status"] == "deleted"
