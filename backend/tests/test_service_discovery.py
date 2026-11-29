"""Phase 2 automated tests for natural-language service discovery and safety boundaries."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models import FormType
from app.services.discovery import (
    ServiceClassification,
    ServiceClassifierInterface,
    ServiceDiscoveryEngine,
)


def _make_client(tmp_path, **overrides) -> tuple[TestClient, Settings]:
    settings = Settings(
        database_path=str(tmp_path / "phase2.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
        **overrides,
    )
    app = create_app(settings)
    return TestClient(app), settings


@pytest.mark.parametrize(
    ("lang", "transcript", "expected_service"),
    [
        ("te-IN", "నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి.", "pension"),
        ("te-IN", "మా అమ్మకు వృద్ధాప్య పెన్షన్ కావాలి.", "pension"),
        ("te-IN", "నాకు pension apply చేయాలి.", "pension"),  # Telugu-English code-mix
        ("hi-IN", "मुझे पेंशन के लिए आवेदन करना है।", "pension"),
        ("hi-IN", "बुढ़ापा पेंशन फॉर्म भरना है।", "pension"),
        ("hi-IN", "मुझे pension के लिए apply करना है।", "pension"),  # Hindi-English code-mix
        ("en-IN", "I want to apply for a pension.", "pension"),
        ("te-IN", "నాకు హాస్పిటల్ రిజిస్ట్రేషన్ కావాలి.", "hospital"),
        ("te-IN", "నాకు ఆసుపత్రిలో నమోదు చేసుకోవాలి.", "hospital"),
        ("te-IN", "hospital lo OPD registration కావాలి.", "hospital"),  # Telugu-English code-mix
        ("hi-IN", "मुझे अस्पताल में पंजीकरण कराना है।", "hospital"),
        ("hi-IN", "मुझे अस्पताल में रजिस्ट्रेशन कराना है।", "hospital"),
        ("hi-IN", "अस्पताल में OPD registration कराना है।", "hospital"),  # Hindi-English code-mix
        ("en-IN", "I need help registering at a hospital.", "hospital"),
        ("en-IN", "I need hospital registration.", "hospital"),
        ("en-IN", "I have a fever and need hospital OPD registration.", "hospital"),
    ],
)
def test_multilingual_pension_and_hospital_discovery(
    tmp_path, lang: str, transcript: str, expected_service: str
) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": transcript},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] == expected_service
    assert body["supported"] is True
    assert body["requires_confirmation"] is True
    assert body["status"] == "matched"
    assert body["confidence"] >= 0.85
    assert body["language_code"] == lang
    assert body["preserved_transcript"] == transcript
    assert len(body["available_services"]) == 2
    assert body["assistant_message"]


@pytest.mark.parametrize(
    ("lang", "transcript"),
    [
        ("en-IN", "I want to apply for a driving license."),
        ("te-IN", "నాకు రేషన్ కార్డు కావాలి."),
        ("hi-IN", "मुझे पासपोर्ट बनवाना है।"),
        ("en-IN", "Check my Aadhaar eligibility and bank loan."),
    ],
)
def test_unsupported_service_requests_do_not_hallucinate(
    tmp_path, lang: str, transcript: str
) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": transcript},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] is None
    assert body["supported"] is False
    assert body["requires_confirmation"] is False
    assert body["status"] == "unsupported"
    assert body["confidence"] == 0.0
    assert [s["service_id"] for s in body["available_services"]] == ["pension", "hospital"]
    # Guard against fabricated scheme amounts, approvals, or portal guarantees
    msg_lower = body["assistant_message"].lower()
    assert "approved" not in msg_lower
    assert "eligible" not in msg_lower


@pytest.mark.parametrize(
    ("lang", "transcript"),
    [
        ("en-IN", "I have a fever."),
        ("en-IN", "I need to go to a clinic for a checkup."),
        ("en-IN", "doctor"),
        ("te-IN", "నాకు వైద్యుడిని కలవాలి."),
        ("te-IN", "నాకు జ్వరంగా ఉంది."),
        ("hi-IN", "मुझे बुखार है।"),
        ("hi-IN", "डॉक्टर के पास जाना है।"),
    ],
)
def test_indirect_medical_references_prefer_clarification(
    tmp_path, lang: str, transcript: str
) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": transcript},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] is None
    assert body["supported"] is False
    assert body["requires_confirmation"] is False
    assert body["status"] == "ambiguous"
    assert body["assistant_message"]


@pytest.mark.parametrize(
    ("lang", "transcript"),
    [
        ("en-IN", "I want a pension and a driving license."),
        ("te-IN", "నాకు హాస్పిటల్ రిజిస్ట్రేషన్ మరియు రేషన్ కార్డు కావాలి."),
        ("hi-IN", "मुझे पेंशन और आधार कार्ड बनवाना है।"),
    ],
)
def test_mixed_supported_and_unsupported_requests_never_auto_match(
    tmp_path, lang: str, transcript: str
) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": transcript},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] is None
    assert body["supported"] is False
    assert body["requires_confirmation"] is False
    assert body["status"] == "unsupported"
    assert body["confidence"] == 0.0


@pytest.mark.parametrize(
    ("lang", "transcript", "expected_status"),
    [
        ("en-IN", "", "empty"),
        ("te-IN", "   ", "empty"),
        ("en-IN", "...?!।", "empty"),
        ("en-IN", "I need help filling out a form.", "ambiguous"),
        ("en-IN", "The weather is nice today.", "ambiguous"),
        ("te-IN", "నేను ఈరోజు భోజనం చేశాను.", "ambiguous"),
        ("te-IN", "పెన్షన్ లేదా ఆసుపత్రి ఫారం కావాలి.", "ambiguous"),
        ("hi-IN", "मुझे सहायता चाहिए।", "ambiguous"),
    ],
)
def test_empty_and_ambiguous_requests_ask_clarification(
    tmp_path, lang: str, transcript: str, expected_status: str
) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": transcript},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] is None
    assert body["supported"] is False
    assert body["requires_confirmation"] is False
    assert body["status"] == expected_status
    assert body["assistant_message"]


def test_unavailable_languages_blocked_by_seven_gate_registry(tmp_path) -> None:
    client, _ = _make_client(tmp_path)
    for bad_lang in ("fr-FR", "xx-IN"):
        res = client.post(
            "/api/services/discover",
            json={"language_code": bad_lang, "transcript": "I want pension"},
        )
        assert res.status_code == 400
        detail = res.json()["detail"]
        assert detail["error"] == "unsupported_language"
        active_codes = {item["code"] for item in detail["available_languages"]}
        assert {"te-IN", "hi-IN", "en-IN"} <= active_codes
        assert len(active_codes) == 13


def test_explicit_confirmation_required_before_session_creation_and_rejection(tmp_path) -> None:
    client, settings = _make_client(tmp_path)

    # Multiple discovery turns across languages must never create any DB session automatically.
    for lang, text in (
        ("te-IN", "నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి."),
        ("hi-IN", "मुझे अस्पताल में पंजीकरण कराना है।"),
        ("en-IN", "I want to apply for a pension."),
    ):
        res = client.post(
            "/api/services/discover",
            json={"language_code": lang, "transcript": text},
        )
        assert res.status_code == 200
        assert res.json()["requires_confirmation"] is True

    conn = sqlite3.connect(settings.database_path)
    count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    conn.close()
    assert count == 0

    # Simulating citizen rejection ("No") after discovery keeps 0 sessions created.
    # Session creation only happens when the citizen explicitly confirms via POST /api/sessions.
    confirm_res = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    )
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["access_token"]
    assert confirm_body["form_type"] == "pension"
    assert confirm_body["state"] == "ASK_QUESTION"


def test_demo_mode_operation_and_optional_ai_adapter_boundary(tmp_path) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need hospital registration."},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["is_demo"] is True
    assert body["classification_source"] == "demo_deterministic"

    examples = client.get("/api/services/examples")
    assert examples.status_code == 200
    ex_data = examples.json()["examples"]
    assert {"te-IN", "hi-IN", "en-IN"} <= set(ex_data.keys())

    # Verify optional AI classifier adapter interface respects deterministic-first and Demo Mode rules.
    class _StubAIClassifier(ServiceClassifierInterface):
        def __init__(self) -> None:
            self.calls = 0

        def classify(self, *, transcript: str, language_code: str) -> ServiceClassification | None:
            self.calls += 1
            return ServiceClassification(
                service=FormType.PENSION,
                confidence=0.81,
                status="matched",
                source="ai_adapter",
            )

    stub = _StubAIClassifier()
    engine = ServiceDiscoveryEngine(ai_classifier=stub)

    # Deterministic clear hit must NOT call AI adapter
    res1 = engine.discover(transcript="I want pension", language_code="en-IN", is_demo=False)
    assert res1.classification_source == "deterministic"
    assert stub.calls == 0

    # Demo mode must NEVER call AI adapter even on ambiguous utterances
    res2 = engine.discover(transcript="I need senior care help", language_code="en-IN", is_demo=True)
    assert res2.classification_source == "demo_deterministic"
    assert res2.status == "ambiguous"
    assert stub.calls == 0

    # Non-demo ambiguous input invokes optional AI adapter cleanly while still requiring confirmation
    res3 = engine.discover(transcript="I need senior care help", language_code="en-IN", is_demo=False)
    assert res3.classification_source == "ai_adapter"
    assert res3.detected_service == FormType.PENSION
    assert res3.requires_confirmation is True
    assert stub.calls == 1


def test_discovery_session_authentication_enforcement(tmp_path) -> None:
    client, settings = _make_client(tmp_path)
    s1 = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    s2 = client.post("/api/sessions", json={"language_code": "hi-IN", "form_type": "hospital"}).json()
    sid1 = s1["session_id"]
    tok1 = s1["access_token"]
    tok2 = s2["access_token"]

    # Missing Bearer token rejected when session_id is supplied
    missing = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need hospital registration", "session_id": sid1},
    )
    assert missing.status_code == 401

    # Another session's Bearer token rejected
    wrong = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need hospital registration", "session_id": sid1},
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert wrong.status_code == 401

    # Matching session Bearer token succeeds without overwriting active session fields or persisting transcript
    valid = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need hospital registration", "session_id": sid1},
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert valid.status_code == 200
    assert valid.json()["detected_service"] == "hospital"

    fetched = client.get(f"/api/sessions/{sid1}", headers={"Authorization": f"Bearer {tok1}"})
    assert fetched.status_code == 200
    assert fetched.json()["form_type"] == "pension"

    conn = sqlite3.connect(settings.database_path)
    all_rows_text = str(conn.execute("SELECT * FROM sessions").fetchall())
    conn.close()
    assert "I need hospital registration" not in all_rows_text


def test_discovery_goal_document_prep_guidance_and_subashini_branding(tmp_path) -> None:
    client, _ = _make_client(tmp_path)
    res = client.post(
        "/api/services/discover",
        json={
            "language_code": "en-IN",
            "transcript": "I want to apply for my pension. I don't know what documents I need.",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_service"] == "pension"
    assert body["requires_confirmation"] is True
    assert "passbook" in body["assistant_message"].lower()

    unsup = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need a passport"},
    )
    assert unsup.status_code == 200
    assert "Subashini" in unsup.json()["assistant_message"]
