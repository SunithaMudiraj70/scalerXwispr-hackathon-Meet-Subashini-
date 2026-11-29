"""End-to-end verification across all 10 regional expansion languages and spoken phone digits."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.forms.extractor import DeterministicExtractor
from app.forms.locales import DISCOVERY_EXAMPLES_EXTRA, REGIONAL_LANGUAGES
from app.main import create_app
from app.models import FormType


def _make_client(tmp_path) -> TestClient:
    settings = Settings(
        database_path=str(tmp_path / "regional.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return TestClient(create_app(settings))


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), color=(250, 250, 250)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("lang", REGIONAL_LANGUAGES)
def test_regional_language_discovery_ocr_voice_and_pdf_e2e(tmp_path, lang: str) -> None:
    client = _make_client(tmp_path)

    # 1. Service discovery in regional script
    sample = DISCOVERY_EXAMPLES_EXTRA[lang][0]
    disc = client.post(
        "/api/services/discover",
        json={"language_code": lang, "transcript": sample["transcript"]},
    )
    assert disc.status_code == 200
    assert disc.json()["detected_service"] == "pension"
    assert disc.json()["supported"] is True

    # 2. Session creation + OCR scan + confirm extracted candidates
    sess = client.post(
        "/api/sessions",
        json={"language_code": lang, "form_type": "pension"},
    ).json()
    sid, tok = sess["session_id"], sess["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    scan = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("doc.png", _make_png(), "image/png")},
    )
    assert scan.status_code == 200
    cands = scan.json()["candidates"]
    assert len(cands) == 3

    confirm = client.post(
        f"/api/sessions/{sid}/documents/confirm",
        headers=hdrs,
        json={
            "scan_id": scan.json()["scan_id"],
            "decisions": [{"candidate_id": c["candidate_id"], "action": "confirm"} for c in cands],
        },
    )
    assert confirm.status_code == 200
    assert confirm.json()["fields"]["full_name"]["status"] == "confirmed"
    assert confirm.json()["fields"]["full_name"]["extraction_source"] == "ocr"

    # 3. Complete remaining pension fields + generate PDF cleanly
    for field, val in {
        "age": "66",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }.items():
        res = client.patch(f"/api/sessions/{sid}/fields/{field}", headers=hdrs, json={"value": val, "confirm": True})
        assert res.status_code == 200

    pdf = client.post(f"/api/sessions/{sid}/generate-pdf", headers=hdrs, json={"user_confirmed": True})
    assert pdf.status_code == 200
    assert pdf.json()["state"] == "COMPLETED"
    dl = client.get(f"/api/sessions/{sid}/pdf", headers=hdrs)
    assert dl.status_code == 200
    assert dl.content[:4] == b"%PDF"


def test_spoken_ten_digit_phone_words_across_languages() -> None:
    ext = DeterministicExtractor()
    cases = [
        ("en-IN", "nine eight four eight zero one two three four five"),
        ("te-IN", "తొమ్మిది ఎనిమిది నాలుగు ఎనిమిది సున్నా ఒకటి రెండు మూడు నాలుగు ఐదు"),
        ("hi-IN", "नौ आठ चार आठ शून्य एक दो तीन चार पांच"),
    ]
    for lang, spoken in cases:
        res = ext.extract_field(
            form_type=FormType.PENSION,
            field_name="contact_number",
            transcript=spoken,
            language_code=lang,
        )
        assert res.success is True
        assert res.value == "9848012345"

    # Reject incomplete 9-word sequence
    bad = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="nine eight four eight zero one two three four",
        language_code="en-IN",
    )
    assert bad.success is False


def test_assamese_and_urdu_tts_graceful_text_fallback(tmp_path) -> None:
    client = _make_client(tmp_path)
    for lang in ("as-IN", "ur-IN"):
        res = client.post(
            "/api/voice/synthesize",
            json={"text": "Hello", "language_code": lang, "use_demo": False},
        )
        assert res.status_code == 200
        assert res.json()["fallback_to_text"] is True
