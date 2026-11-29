"""Tests for stateful conversation flow, SQLite session persistence, and edge cases."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_app(tmp_path):
    settings = Settings(
        database_path=str(tmp_path / "sessions.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return create_app(settings), settings


def test_telugu_pension_conversation_and_session_resume(tmp_path) -> None:
    app, settings = _make_app(tmp_path)
    client = TestClient(app)

    created = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}
    assert created["assistant_message"] == "మీ పూర్తి పేరు ఏమిటి?"

    # User answers name
    turn1 = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "నా పేరు లక్ష్మి దేవి.", "confidence": 0.95},
        headers=headers,
    ).json()
    assert turn1["state"] == "CONFIRM"
    assert "మీ పేరు లక్ష్మి దేవి అని విన్నాను. ఇది సరైనదేనా?" in turn1["assistant_message"]
    assert "స్పెల్లింగ్" in turn1["assistant_message"]

    # User confirms -> moves to Age question with warm Thank you
    turn2 = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "అవును.", "confidence": 0.96},
        headers=headers,
    ).json()
    assert turn2["state"] == "ASK_QUESTION"
    assert turn2["current_field"] == "age"
    assert "ధన్యవాదాలు" in turn2["assistant_message"]
    assert "మీ వయస్సు ఎంత?" in turn2["assistant_message"]

    # Simulate app restart with a fresh FastAPI instance sharing the same SQLite DB
    client2 = TestClient(create_app(settings))
    resumed = client2.get(f"/api/sessions/{sid}", headers=headers)
    assert resumed.status_code == 200
    assert resumed.json()["fields"]["full_name"]["value"] == "లక్ష్మి దేవి"
    assert resumed.json()["fields"]["full_name"]["status"] == "confirmed"
    assert resumed.json()["current_field"] == "age"


def test_low_confidence_and_skip_and_inline_correction(tmp_path) -> None:
    app, _ = _make_app(tmp_path)
    client = TestClient(app)

    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    # Low confidence noise must NEVER be confirmed
    noisy = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "muffled noise", "confidence": 0.30},
        headers=headers,
    ).json()
    assert noisy["state"] == "ASK_QUESTION"
    assert noisy["fields"]["full_name"]["status"] == "uncertain"
    assert noisy["error_hint"] == "low_confidence"

    # Provide valid name and confirm
    client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "Ramesh Kumar", "confidence": 0.95},
        headers=headers,
    )
    client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "yes", "confidence": 0.95},
        headers=headers,
    )

    # Skip age -> marks pending and reports missing field
    skipped = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "skip", "confidence": 0.95},
        headers=headers,
    ).json()
    assert skipped["fields"]["age"]["status"] == "pending"
    assert "age" in skipped["missing_fields"]
    assert skipped["current_field"] == "address"

    # Correct earlier field (full_name) without restarting form
    updated = client.patch(
        f"/api/sessions/{sid}/fields/full_name",
        json={"value": "Ramesh Goud", "confirm": True},
        headers=headers,
    ).json()
    assert updated["fields"]["full_name"]["value"] == "Ramesh Goud"
    assert updated["fields"]["age"]["status"] == "pending"

    # Asking assistant to check a document triggers open_camera without skipping active field
    cam_help = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "I don't know, can you look into this document and tell me", "confidence": 0.95},
        headers=headers,
    )
    assert cam_help.status_code == 200
    assert cam_help.json()["recommended_action"] == "open_camera"
    assert cam_help.json()["current_field"] == "address"

    # Asking Explain-My-Field ("What does this mean? I live in a rented house") explains without skipping
    explained = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "What does this mean? I live in a rented house.", "confidence": 0.95},
        headers=headers,
    )
    assert explained.status_code == 200
    exp_body = explained.json()
    assert exp_body["current_field"] == "address"
    assert "rented house" in exp_body["assistant_message"].lower()
    assert "verify" in exp_body["assistant_message"].lower()

    # Telugu Explain-My-Field request stays on active field
    te_created = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    ).json()
    te_headers = {"Authorization": f"Bearer {te_created['access_token']}"}
    te_exp = client.post(
        f"/api/sessions/{te_created['session_id']}/turn",
        json={"transcript": "దీని అర్థం ఏమిటి?", "confidence": 0.95},
        headers=te_headers,
    )
    assert te_exp.status_code == 200
    assert te_exp.json()["current_field"] == "full_name"
    assert "పూర్తి పేరు" in te_exp.json()["assistant_message"]


def test_consent_based_assisted_mode_requires_consent_and_tracks_entries(tmp_path) -> None:
    app, _ = _make_app(tmp_path)
    client = TestClient(app)
    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    # Missing citizen permission -> 400
    denied = client.post(
        f"/api/sessions/{sid}/assistance",
        json={
            "assistance_mode": "assisted",
            "helper_name": "Ravi",
            "helper_role": "Son",
            "citizen_consent_confirmed": False,
        },
        headers=headers,
    )
    assert denied.status_code == 400

    # Explicit citizen permission -> 200 + fields filled afterward stamped as assisted_helper
    enabled = client.post(
        f"/api/sessions/{sid}/assistance",
        json={
            "assistance_mode": "assisted",
            "helper_name": "Ravi",
            "helper_role": "Son",
            "citizen_consent_confirmed": True,
        },
        headers=headers,
    )
    assert enabled.status_code == 200
    assert enabled.json()["assistance"]["assistance_mode"] == "assisted"
    assert enabled.json()["assistance"]["helper_name"] == "Ravi"

    turn = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "Lakshmi Devi", "confidence": 0.95},
        headers=headers,
    )
    assert turn.status_code == 200
    assert turn.json()["fields"]["full_name"]["entered_by"] == "assisted_helper"

    # Switching back to citizen direct clears assisted mode cleanly
    self_mode = client.post(
        f"/api/sessions/{sid}/assistance",
        json={"assistance_mode": "self"},
        headers=headers,
    )
    assert self_mode.status_code == 200
    assert self_mode.json()["assistance"]["assistance_mode"] == "self"


def test_telugu_confirmation_phrases_survive_low_conf_and_ask_state(tmp_path) -> None:
    """Confirming with 'అవును, సరైనది.' or 'yes, it's correct' confirms cleanly without re-asking."""
    app, _ = _make_app(tmp_path)
    client = TestClient(app)
    created = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "hospital"},
    ).json()
    sid = created["session_id"]
    hdrs = {"Authorization": f"Bearer {created['access_token']}"}

    # Answer full_name and age cleanly, reach contact_number
    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "Mudiraj Sunil Kumar", "confidence": 0.95}, headers=hdrs)
    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "అవును, సరైనది.", "confidence": 0.95}, headers=hdrs)
    assert client.get(f"/api/sessions/{sid}", headers=hdrs).json()["fields"]["full_name"]["status"] == "confirmed"

    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "69", "confidence": 0.95}, headers=hdrs)
    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "yes, it's correct", "confidence": 0.95}, headers=hdrs)
    assert client.get(f"/api/sessions/{sid}", headers=hdrs).json()["fields"]["age"]["status"] == "confirmed"

    # Provide mobile number -> noisy low-confidence turn must NOT break CONFIRM state
    p1 = client.post(f"/api/sessions/{sid}/turn", json={"transcript": "6304180176", "confidence": 0.96}, headers=hdrs).json()
    assert p1["state"] == "CONFIRM"
    noisy = client.post(f"/api/sessions/{sid}/turn", json={"transcript": "...", "confidence": 0.30}, headers=hdrs).json()
    assert noisy["state"] == "CONFIRM"
    assert noisy["pending_confirmation_field"] == "contact_number"

    # Confirming with "అవును, సరైనది." advances straight to address instead of failing validation
    confirmed = client.post(f"/api/sessions/{sid}/turn", json={"transcript": "అవును, సరైనది.", "confidence": 0.96}, headers=hdrs).json()
    assert confirmed["fields"]["contact_number"]["status"] == "confirmed"
    assert confirmed["fields"]["contact_number"]["value"] == "6304180176"
    assert confirmed["fields"]["contact_number"]["raw_transcript"] == "6304180176"
    assert confirmed["current_field"] == "address"
