"""Phase 1 tests: structured extraction, source spans, spoken intents, and 7 language gates."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import LANGUAGE_REGISTRY, LanguageCapability, Settings, get_active_languages
from app.forms.extractor import DeterministicExtractor, parse_turn_intent
from app.main import create_app
from app.models import ConversationState, FormType


def _make_client(tmp_path) -> TestClient:
    settings = Settings(
        database_path=str(tmp_path / "phase1.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return TestClient(create_app(settings))


def test_conversational_filler_removal_preserves_raw_transcript_and_spans() -> None:
    ext = DeterministicExtractor()

    te_name = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="నా పేరు లక్ష్మి దేవి అని రాయండి సార్",
        language_code="te-IN",
    )
    assert te_name.success is True
    assert te_name.value == "లక్ష్మి దేవి"
    assert te_name.preserved_transcript == "నా పేరు లక్ష్మి దేవి అని రాయండి సార్"
    assert te_name.source_text == "లక్ష్మి దేవి"
    assert te_name.source_span is not None

    hi_name = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="मेरा नाम रामू नायक लिख दो कृपया",
        language_code="hi-IN",
    )
    assert hi_name.success is True
    assert hi_name.value == "रामू नायक"

    en_name = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="Please put my name as Dr. K. Lakshmi Devi thank you",
        language_code="en-IN",
    )
    assert en_name.success is True
    assert en_name.value == "Dr. K. Lakshmi Devi"

    # Unrelated age digits in utterance must not corrupt phone extraction
    phone = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="my age is 67 and my mobile number is 98480 12345 please note",
        language_code="en-IN",
    )
    assert phone.success is True
    assert phone.value == "9848012345"


def test_district_mandal_and_address_separation() -> None:
    ext = DeterministicExtractor()

    d1 = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="district",
        transcript="I live in Warangal district, Telangana, please note it down",
        language_code="en-IN",
    )
    assert d1.success is True
    assert d1.value == "Warangal"

    d2 = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="district",
        transcript="House 4-12 Gandhi Nagar, మెదక్ జిల్లా",
        language_code="te-IN",
    )
    assert d2.success is True
    assert d2.value == "మెదక్"

    m1 = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="mandal",
        transcript="నా మండలం హసన్‌పర్తి అని రాయండి",
        language_code="te-IN",
    )
    assert m1.success is True
    assert m1.value == "హసన్‌పర్తి"

    addr = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="address",
        transcript="My address is H.No 4-12, Gandhi Nagar, Warangal please write",
        language_code="en-IN",
    )
    assert addr.success is True
    assert addr.value == "H.No 4-12, Gandhi Nagar, Warangal"


def test_account_number_leading_zeros_and_dates() -> None:
    ext = DeterministicExtractor()

    acct = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="account_number",
        transcript="my bank account number is 00045129876 please note",
        language_code="en-IN",
    )
    assert acct.success is True
    assert isinstance(acct.value, str)
    assert acct.value == "00045129876"

    te_acct = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="account_number",
        transcript="ఖాతా నంబర్ 000987654321",
        language_code="te-IN",
    )
    assert te_acct.success is True
    assert te_acct.value == "000987654321"

    d_valid = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="date",
        transcript="15 ఆగస్టు 1958",
        language_code="te-IN",
    )
    assert d_valid.success is True
    assert d_valid.value == "1958-08-15"

    d_invalid = ext.extract_field(
        form_type=FormType.PENSION,
        field_name="date",
        transcript="31/02/1960",
        language_code="en-IN",
    )
    assert d_invalid.success is False


def test_spoken_repeat_correct_change_and_ambiguous_intents(tmp_path) -> None:
    # Direct intent unit checks
    assert parse_turn_intent("మళ్ళీ చెప్పండి", language_code="te-IN").intent == "repeat"
    assert parse_turn_intent("फिर से बोलिए", language_code="hi-IN").intent == "repeat"
    assert parse_turn_intent("please repeat", language_code="en-IN").intent == "repeat"

    assert parse_turn_intent("అవును కాదు", language_code="te-IN", state=ConversationState.CONFIRM).intent == "ambiguous"
    assert parse_turn_intent("yes wait no", language_code="en-IN", state=ConversationState.CONFIRM).intent == "ambiguous"
    assert parse_turn_intent("शायद", language_code="hi-IN", state=ConversationState.CONFIRM).intent == "ambiguous"

    # Full conversation engine flow with repeat, ambiguous, correct, and change_field
    client = _make_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    # Answer name with filler -> CONFIRM
    turn1 = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "నా పేరు లక్ష్మి దేవి అని రాయండి సార్", "confidence": 0.95},
        headers=headers,
    ).json()
    assert turn1["state"] == "CONFIRM"
    assert turn1["fields"]["full_name"]["value"] == "లక్ష్మి దేవి"
    assert turn1["fields"]["full_name"]["source_text"] == "లక్ష్మి దేవి"
    assert turn1["fields"]["full_name"]["validation_passed"] is True

    # Repeat during CONFIRM preserves CONFIRM state and prompt
    rep = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "మళ్ళీ చెప్పండి", "confidence": 0.95},
        headers=headers,
    ).json()
    assert rep["state"] == "CONFIRM"
    assert rep["assistant_message"] == turn1["assistant_message"]

    # Ambiguous confirmation NEVER confirms
    amb = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "అవును కాదు", "confidence": 0.95},
        headers=headers,
    ).json()
    assert amb["state"] == "CONFIRM"
    assert amb["fields"]["full_name"]["status"] == "needs_confirmation"
    assert amb["error_hint"] == "ambiguous_confirmation"

    # Confirm name -> advances to age
    conf = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "అవును", "confidence": 0.95},
        headers=headers,
    ).json()
    assert conf["current_field"] == "age"
    assert conf["fields"]["full_name"]["status"] == "confirmed"

    # Answer age -> CONFIRM, then say "మార్చండి" (correct) -> returns to ASK_QUESTION for age
    client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "అరవై ఏడు", "confidence": 0.95},
        headers=headers,
    )
    corr = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "మార్చండి", "confidence": 0.95},
        headers=headers,
    ).json()
    assert corr["state"] == "ASK_QUESTION"
    assert corr["current_field"] == "age"
    assert corr["fields"]["age"]["value"] is None

    # Re-answer age and confirm, then use spoken "పేరు మార్చండి" to jump back to full_name
    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "68", "confidence": 0.95}, headers=headers)
    client.post(f"/api/sessions/{sid}/turn", json={"transcript": "అవును", "confidence": 0.95}, headers=headers)

    jump = client.post(
        f"/api/sessions/{sid}/turn",
        json={"transcript": "పేరు మార్చండి", "confidence": 0.95},
        headers=headers,
    ).json()
    assert jump["state"] == "ASK_QUESTION"
    assert jump["current_field"] == "full_name"


def test_seven_gate_language_capability_registry() -> None:
    active_codes = {lang.code for lang in get_active_languages()}
    assert {"te-IN", "hi-IN", "en-IN"} <= active_codes
    assert len(active_codes) == 13

    for code in ("te-IN", "hi-IN", "en-IN"):
        assert LANGUAGE_REGISTRY[code].all_gates_passed is True
        assert LANGUAGE_REGISTRY[code].capability_state == "verified"

    assert LANGUAGE_REGISTRY["or-IN"].tts_code == "od-IN"
    assert LANGUAGE_REGISTRY["as-IN"].tts_supported is False
    assert LANGUAGE_REGISTRY["ur-IN"].tts_supported is False

    # Missing even 1 of the 7 gates keeps all_gates_passed == False
    partial = LanguageCapability(
        code="ta-IN",
        name="Tamil",
        native_name="தமிழ்",
        stt_code="ta-IN",
        tts_code="ta-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=False,
        verified=True,
        status="active",
    )
    assert partial.all_gates_passed is False
