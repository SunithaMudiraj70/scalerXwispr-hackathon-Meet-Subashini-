"""Tests for health endpoint, language capability registry, and form selection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path) -> TestClient:
    settings = Settings(
        database_path=str(tmp_path / "test.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return TestClient(create_app(settings))


def test_health_endpoint(tmp_path) -> None:
    client = _make_client(tmp_path)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["voice"]["mode"] == "demo"
    assert {"te-IN", "hi-IN", "en-IN"} <= set(body["active_languages"])
    assert len(body["active_languages"]) == 13


def test_unsupported_language_rejected_with_available_options(tmp_path) -> None:
    client = _make_client(tmp_path)
    res = client.post("/api/sessions", json={"language_code": "xx-IN"})
    assert res.status_code == 400
    detail = res.json()["detail"]
    assert detail["error"] == "unsupported_language"
    codes = {l["code"] for l in detail["available_languages"]}
    assert {"te-IN", "hi-IN", "en-IN", "ta-IN", "kn-IN", "as-IN", "ur-IN"} <= codes


def test_form_selection_pension_and_hospital(tmp_path) -> None:
    client = _make_client(tmp_path)
    forms_res = client.get("/api/forms")
    assert forms_res.status_code == 200
    form_types = {f["form_type"] for f in forms_res.json()["forms"]}
    assert form_types == {"pension", "hospital"}

    session = client.post("/api/sessions", json={"language_code": "te-IN"}).json()
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    pension = client.post(
        f"/api/sessions/{session['session_id']}/form",
        json={"form_type": "pension"},
        headers=headers,
    )
    assert pension.status_code == 200
    p_data = pension.json()
    assert p_data["form_type"] == "pension"
    assert p_data["state"] == "ASK_QUESTION"
    assert p_data["current_field"] == "full_name"
    assert p_data["assistant_message"] == "మీ పూర్తి పేరు ఏమిటి?"

    hospital = client.post(
        f"/api/sessions/{session['session_id']}/form",
        json={"form_type": "hospital"},
        headers=headers,
    )
    assert hospital.status_code == 200
    h_data = hospital.json()
    assert h_data["form_type"] == "hospital"
    assert h_data["fields"]["reported_symptoms"]["is_user_reported_symptom"] is True
