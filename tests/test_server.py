from fastapi.testclient import TestClient

from agent.server import app

client = TestClient(app)


def test_health_and_resources():
    assert client.get("/api/health").json() == {"status": "ok"}
    r = client.get("/api/resources")
    assert r.status_code == 200
    assert "gpu" in r.json()


def test_setup_status_shape():
    r = client.get("/api/setup/status")
    assert r.status_code == 200
    data = r.json()
    for key in (
        "ollama_installed", "ollama_running", "pulled_models", "gpu",
        "recommendation", "current_default_model", "ready_to_chat",
        "has_recommended_model", "curated_models",
    ):
        assert key in data
    assert len(data["curated_models"]) >= 1


def test_select_model_persists_to_config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = client.post("/api/models/select", json={"tag": "qwen2.5-coder:3b-instruct-q4_K_M"})
    assert r.status_code == 200
    assert r.json()["default_model"] == "qwen2.5-coder:3b-instruct-q4_K_M"
    assert (tmp_path / "config.yaml").exists()


def test_pull_status_for_unknown_tag_is_not_started():
    r = client.get("/api/models/pull/status", params={"tag": "nonexistent-model"})
    assert r.status_code == 200
    assert r.json()["status"] == "not_started"


def test_root_serves_static_ui():
    r = client.get("/")
    assert r.status_code == 200
    assert "Local Dev Agent" in r.text


def test_routing_status_disabled_by_default():
    r = client.get("/api/routing/status")
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] is False
    assert data["mode"] == "private"
    assert "available_modes" in data


def test_routing_mode_rejects_unknown_mode():
    r = client.post("/api/routing/mode", json={"mode": "not-a-mode"})
    assert r.status_code == 400


def test_routing_mode_persists_valid_mode(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = client.post("/api/routing/mode", json={"mode": "hybrid"})
    assert r.status_code == 200
    assert r.json()["mode"] == "hybrid"
    assert (tmp_path / "config.yaml").exists()


def test_routing_zero_cost_cannot_be_disabled_without_explicit_call(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = client.post("/api/routing/zero-cost", json={"zero_cost_mode": False, "paid_authorized": True})
    assert r.status_code == 200
    data = r.json()
    assert data["zero_cost_mode"] is False
    assert data["paid_authorized"] is True

    # Re-enabling zero-cost mode must also clear paid authorization, since
    # paid_authorized is only meaningful alongside zero_cost_mode=False.
    r2 = client.post("/api/routing/zero-cost", json={"zero_cost_mode": True, "paid_authorized": True})
    assert r2.json()["paid_authorized"] is False


def test_routing_catalog_refresh_noop_when_not_routing_provider():
    r = client.post("/api/routing/catalog/refresh")
    assert r.status_code == 200
    assert r.json()["refreshed"] is False
