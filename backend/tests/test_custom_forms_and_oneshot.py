"""Tests for custom uploaded blank form analysis and one-shot multi-field voice filling."""

from __future__ import annotations

import io
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.documents.base import OCRBlock
from app.documents.form_analyzer import BlankFormAnalyzer
from app.main import create_app


def _make_app(tmp_path):
    settings = Settings(
        database_path=str(tmp_path / "custom_forms.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return create_app(settings), TestClient(settings_app := create_app(settings)) if False else TestClient(create_app(settings))


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (600, 400), (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_analyze_blank_form_create_custom_voice_session_and_export_pdf(tmp_path) -> None:
    app = create_app(
        Settings(
            database_path=str(tmp_path / "custom.db"),
            pdf_output_dir=str(tmp_path / "pdfs"),
            sarvam_api_key="",
            app_demo_mode=True,
        )
    )
    client = TestClient(app)

    # 1. Analyze uploaded blank form image in Telugu
    analyze_res = client.post(
        "/api/forms/analyze",
        data={"language_code": "te-IN", "use_demo": "true"},
        files={"file": ("ration_form.png", _png_bytes(), "image/png")},
    )
    assert analyze_res.status_code == 200
    schema = analyze_res.json()
    assert schema["is_demo"] is True
    assert len(schema["fields"]) == 5

    # 2. Start voice session from custom uploaded schema
    s_res = client.post(
        "/api/sessions",
        json={
            "language_code": "te-IN",
            "form_type": "custom",
            "custom_schema": {
                "title": schema["title"],
                "description": schema["description"],
                "fields": schema["fields"][:3],  # Keep 3 fields for fast end-to-end test
            },
        },
    )
    assert s_res.status_code == 200
    sess = s_res.json()
    sid, tok = sess["session_id"], sess["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}
    assert sess["form_type"] == "custom"
    assert sess["total_required"] == 3
    assert sess["custom_schema"]["title"] == schema["title"]

    # 3. Answer field 1 & confirm, then use one-shot voice for remaining fields or answer step-by-step
    t1 = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={"transcript": "నా పేరు సీతా దేవి", "confidence": 0.95},
    )
    assert t1.status_code == 200
    assert t1.json()["state"] == "CONFIRM"

    c1 = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={"transcript": "అవును", "confidence": 0.96},
    )
    assert c1.status_code == 200
    assert c1.json()["fields"]["applicant_name"]["status"] == "confirmed"

    # Answer field 2 and field 3 via manual/voice edit or turns
    client.post(f"/api/sessions/{sid}/turn", headers=hdrs, json={"transcript": "రాము దేవి"})
    client.post(f"/api/sessions/{sid}/turn", headers=hdrs, json={"transcript": "అవును"})
    client.post(f"/api/sessions/{sid}/turn", headers=hdrs, json={"transcript": "58"})
    done_turns = client.post(f"/api/sessions/{sid}/turn", headers=hdrs, json={"transcript": "అవును"})
    assert done_turns.status_code == 200
    assert done_turns.json()["state"] == "REVIEW"
    assert done_turns.json()["is_ready_for_pdf"] is True

    # 4. Generate & download PDF for custom uploaded form
    gen = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        headers=hdrs,
        json={"user_confirmed": True},
    )
    assert gen.status_code == 200
    assert gen.json()["pdf_filename"]

    pdf_dl = client.get(f"/api/sessions/{sid}/pdf", headers=hdrs)
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"].startswith("application/pdf")


def test_blank_form_block_parser_extracts_arbitrary_fields() -> None:
    analyzer = BlankFormAnalyzer()
    specs = analyzer.parse_blocks_to_fields(
        blocks=[
            OCRBlock(text="1. Student Full Name: ___________"),
            OCRBlock(text="2. Date of Birth: ____/____/______"),
            OCRBlock(text="3. Parent Mobile Number: ____________"),
            OCRBlock(text="4. Residential Address: ____________"),
            OCRBlock(text="5. Annual Family Income: Rs. _______"),
        ],
        language_code="en-IN",
        filename="scholarship_form.png",
    )
    assert len(specs) == 5
    kinds = [s.field_kind for s in specs]
    assert "date" in kinds
    assert "phone" in kinds
    assert "address" in kinds
    assert "number" in kinds
    assert all(s.question.startswith("Please tell me") for s in specs)


def test_one_shot_multi_field_voice_extraction_en_and_te(tmp_path) -> None:
    app = create_app(
        Settings(
            database_path=str(tmp_path / "oneshot.db"),
            pdf_output_dir=str(tmp_path / "pdfs"),
            sarvam_api_key="",
            app_demo_mode=True,
        )
    )
    client = TestClient(app)

    # English pension session: speak 4 fields in one sentence!
    s_en = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid, tok = s_en["session_id"], s_en["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    res = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={
            "transcript": "My name is Lakshmi Devi, age 68, district Warangal, phone 9848012345",
            "confidence": 0.96,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert set(body["multi_filled_fields"]) >= {"full_name", "age", "district", "contact_number"}
    assert body["fields"]["full_name"]["value"] == "Lakshmi Devi"
    assert body["fields"]["age"]["value"] == 68
    assert body["fields"]["district"]["value"] == "Warangal"
    assert body["fields"]["contact_number"]["value"] == "9848012345"
    assert body["current_field"] == "address"

    # Confirm all one-shot filled fields cleanly
    conf = client.post(f"/api/sessions/{sid}/confirm-pending", headers=hdrs)
    assert conf.status_code == 200
    assert conf.json()["fields"]["full_name"]["status"] == "confirmed"
    assert conf.json()["fields"]["age"]["status"] == "confirmed"

    # Normal comma-separated address stays single-field (no accidental multi-split)
    addr_res = client.post(
        f"/api/sessions/{sid}/turn",
        headers=hdrs,
        json={"transcript": "House number 4-12, Gandhi Nagar, Warangal", "confidence": 0.95},
    )
    assert addr_res.status_code == 200
    assert addr_res.json()["multi_filled_fields"] == []
    assert addr_res.json()["pending_confirmation_field"] == "address"

    # Telugu hospital one-shot utterance
    s_te = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "hospital"},
    ).json()
    res_te = client.post(
        f"/api/sessions/{s_te['session_id']}/turn",
        headers={"Authorization": f"Bearer {s_te['access_token']}"},
        json={
            "transcript": "నా పేరు రాము, వయస్సు 62, ఫోన్ 9876543210",
            "confidence": 0.95,
        },
    )
    assert res_te.status_code == 200
    b_te = res_te.json()
    assert set(b_te["multi_filled_fields"]) >= {"full_name", "age", "contact_number"}
    assert b_te["fields"]["age"]["value"] == 62
    assert b_te["fields"]["contact_number"]["value"] == "9876543210"


def test_sarvam_nested_documents_pages_blocks_form_analysis(monkeypatch):
    """Verify Sarvam Doc AI nested documents[].pages[].blocks[] JSON feeds real extracted form fields."""
    import asyncio
    from types import SimpleNamespace
    import httpx

    from app.documents.sarvam_ocr import SarvamDocumentOCRProvider
    from app.documents.validators import ValidatedDocument

    nested_payload = {
        "job_id": "job-live-shape-1",
        "type": "digitise",
        "status": "completed",
        "documents": [
            {
                "filename": "form1_eng.png",
                "page_count": 2,
                "pages": [
                    {
                        "page_num": 1,
                        "image_width": 800,
                        "image_height": 1100,
                        "blocks": [
                            {"block_id": "p1-h1", "text": "APPLICATION FORM (PAGE 1)", "bbox_norm": [0.1, 0.04, 0.8, 0.08]},
                            {"block_id": "p1-b1", "text": "1. Beneficiary Full Name: ________________", "bbox_norm": [0.05, 0.12, 0.7, 0.16]},
                            {"block_id": "p1-b2", "text": "2. Date of Birth: ____ / ____ / ________", "bbox_norm": [0.05, 0.18, 0.6, 0.22]},
                            {"block_id": "p1-b3", "text": "3. Gender: [ ] Male [ ] Female", "bbox_norm": [0.05, 0.24, 0.6, 0.28]},
                            {"block_id": "p1-b4", "text": "4. Occupation: _______________________", "bbox_norm": [0.05, 0.30, 0.6, 0.34]},
                            {"block_id": "p1-b5", "text": "5. Monthly Income (Rs.): _____________", "bbox_norm": [0.05, 0.36, 0.6, 0.40]},
                        ],
                    },
                    {
                        "page_num": 2,
                        "image_width": 800,
                        "image_height": 1100,
                        "blocks": [
                            {"block_id": "p2-h1", "text": "FOR OFFICE USE ONLY", "bbox_norm": [0.1, 0.04, 0.7, 0.08]},
                            {"block_id": "p2-b1", "text": "6. Permanent Address: ________________", "bbox_norm": [0.05, 0.12, 0.8, 0.18]},
                            {"block_id": "p2-b2", "text": "7. Mobile Number: ____________________", "bbox_norm": [0.05, 0.20, 0.6, 0.24]},
                            {"block_id": "p2-b3", "text": "8. Bank Account Number: ______________", "bbox_norm": [0.05, 0.26, 0.7, 0.30]},
                            {"block_id": "p2-b4", "text": "9. IFSC Code: ________________________", "bbox_norm": [0.05, 0.32, 0.6, 0.36]},
                            {"block_id": "p2-b5", "text": "10. தொலைபேசி எண்: __________________", "bbox_norm": [0.05, 0.38, 0.6, 0.42]},
                            {"block_id": "p2-f1", "text": "Applicant Signature", "bbox_norm": [0.6, 0.85, 0.9, 0.90]},
                        ],
                    },
                ],
            }
        ],
    }

    provider = SarvamDocumentOCRProvider(api_key="test-key")
    parsed = provider._parse_result_payload(nested_payload, "en-IN", image_size=(800, 1100))
    assert len(parsed.blocks) == 13
    assert parsed.blocks[1].bbox is not None

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            return SimpleNamespace(
                status_code=201,
                text="",
                json=lambda: {"job_id": "job-live-shape-1", "status": "completed"},
            )

        async def get(self, url, **kwargs):
            return SimpleNamespace(status_code=200, text="", json=lambda: nested_payload)

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    raw_png = _png_bytes()
    validated = ValidatedDocument(
        document_bytes=raw_png,
        byte_size=len(raw_png),
        is_pdf=False,
        content_type="image/png",
        extension="png",
        width=800,
        height=1100,
    )
    analyzer = BlankFormAnalyzer(sarvam_api_key="test-key", default_demo_mode=False)
    result = asyncio.run(
        analyzer.analyze(
            validated=validated,
            filename="Form 1 Eng.png",
            language_code="en-IN",
            force_live=True,
        )
    )

    assert result.is_demo is False
    assert result.warnings == []
    labels = [f.label for f in result.fields]
    assert len(labels) == 10
    assert "Beneficiary Full Name" in labels
    assert "IFSC Code" in labels
    assert "தொலைபேசி எண்" in labels
    assert not any("APPLICATION FORM" in lbl or "OFFICE USE" in lbl or "Signature" in lbl for lbl in labels)
    gender_field = next(f for f in result.fields if f.label == "Gender")
    assert "Male, Female" in gender_field.question


def test_blank_form_allows_aadhaar_field_and_postal_pincode_while_flagging_sensitive_credentials(monkeypatch):
    """Forms mentioning Aadhaar/Voter ID or Postal PIN Code MUST extract normally; Debit PIN / Password MUST be flagged."""
    import asyncio
    from types import SimpleNamespace
    import httpx

    from app.documents.validators import ValidatedDocument

    form_payload = {
        "job_id": "job-aadhaar-allowed-1",
        "status": "completed",
        "documents": [
            {
                "pages": [
                    {
                        "page_num": 1,
                        "image_width": 800,
                        "image_height": 1100,
                        "blocks": [
                            {"text": "1. Applicant Full Name: ____________________", "bbox_norm": [0.05, 0.10, 0.7, 0.14]},
                            {"text": "2. Aadhaar Number: ________________________", "bbox_norm": [0.05, 0.16, 0.7, 0.20]},
                            {"text": "3. Postal PIN Code: _______________________", "bbox_norm": [0.05, 0.22, 0.7, 0.26]},
                            {"text": "4. Debit Card PIN No: _____________________", "bbox_norm": [0.05, 0.28, 0.7, 0.32]},
                            {"text": "5. Netbanking Password: ___________________", "bbox_norm": [0.05, 0.34, 0.7, 0.38]},
                        ],
                    }
                ]
            }
        ],
    }

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            return SimpleNamespace(status_code=201, text="", json=lambda: {"job_id": "job-aadhaar-allowed-1", "status": "completed"})

        async def get(self, url, **kwargs):
            return SimpleNamespace(status_code=200, text="", json=lambda: form_payload)

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    raw_png = _png_bytes()
    validated = ValidatedDocument(
        document_bytes=raw_png,
        byte_size=len(raw_png),
        is_pdf=False,
        content_type="image/png",
        extension="png",
        width=800,
        height=1100,
    )
    analyzer = BlankFormAnalyzer(sarvam_api_key="test-key", default_demo_mode=False)
    res = asyncio.run(analyzer.analyze(validated=validated, filename="Form_1_Eng.png", language_code="en-IN", force_live=True))

    labels = [f.label for f in res.fields]
    assert "Applicant Full Name" in labels
    assert "Aadhaar Number" in labels
    assert "Postal PIN Code" in labels
    assert not any("Debit" in l or "Password" in l for l in labels)
    assert len(res.warnings) == 1
    assert "sensitive credential" in res.warnings[0].lower()


def test_voice_and_manual_turns_flag_sensitive_credentials_but_allow_regular_inputs(tmp_path):
    """Spoken/manual Debit PINs, OTPs, CVVs, or Passwords are flagged and never stored; Aadhaar/pincode work cleanly."""
    _, client = _make_app(tmp_path)
    created = client.post("/api/sessions", json={"form_type": "pension", "language_code": "en-IN"})
    assert created.status_code in (200, 201)
    sess = created.json()
    headers = {"Authorization": f"Bearer {sess['access_token']}"}

    # Spoken ATM/Debit PIN MUST be flagged and never saved into full_name
    pin_turn = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={"transcript": "My debit card pin number is 4512", "confidence": 0.96},
    )
    assert pin_turn.status_code == 200
    pin_data = pin_turn.json()
    assert pin_data["error_hint"] == "sensitive_credential"
    assert pin_data["fields"]["full_name"]["value"] is None

    # Spoken Password via manual edit MUST also be flagged
    pwd_manual = client.patch(
        f"/api/sessions/{sess['session_id']}/fields/address",
        headers=headers,
        json={"value": "netbanking password secret123", "confirm": True},
    )
    assert pwd_manual.status_code == 200
    pwd_data = pwd_manual.json()
    assert pwd_data["error_hint"] == "sensitive_credential"
    assert pwd_data["fields"]["address"]["value"] is None

    # Regular address with postal PIN code MUST succeed cleanly
    addr_ok = client.patch(
        f"/api/sessions/{sess['session_id']}/fields/address",
        headers=headers,
        json={"value": "Plot 12, Uppal, Hyderabad Postal PIN Code 500039", "confirm": True},
    )
    assert addr_ok.status_code == 200
    assert addr_ok.json()["error_hint"] is None
    assert "500039" in addr_ok.json()["fields"]["address"]["value"]


def test_html_table_cells_and_verifier_headers_cleaned() -> None:
    """Raw HTML table markup (<td>, <th>, <br/>) and verifier/declaration headers must be stripped."""
    analyzer = BlankFormAnalyzer(sarvam_api_key="test-key", default_demo_mode=False)
    html_block = OCRBlock(
        text=(
            "<table>"
            "<tr><th>S.<br/>No.</th><th>Particulars</th></tr>"
            '<tr><td colspan="2">For update, additional information:<br/>(a) Aadhaar Number: ___</td></tr>'
            "<tr><td>2. Applicant Full Name: _______________</td><td></td></tr>"
            '<tr><td colspan="2">Declaration</td></tr>'
            "<tr><td>Signature of verifier</td><td>Name of verifier</td></tr>"
            "<tr><td>Signature / thumb impression of applicant*</td><td>Date and time</td></tr>"
            "</table>"
        ),
        confidence=0.92,
        bbox=(0.05, 0.15, 0.90, 0.65),
        page=1,
    )
    specs = analyzer.parse_blocks_to_fields(blocks=[html_block], language_code="te-IN", filename="aadhaar_form.png")
    labels = [s.label for s in specs]
    assert "Aadhaar Number" in labels
    assert "Applicant Full Name" in labels
    for s in specs:
        assert "<td" not in s.label.lower()
        assert "<th" not in s.label.lower()
        assert "<br" not in s.label.lower()
        assert "<td" not in s.question.lower()
        assert "verifier" not in s.label.lower()
        assert "thumb impression" not in s.label.lower()
        assert "declaration" not in s.label.lower()
        assert "s. no" not in s.label.lower()


def test_uploaded_form_converted_to_clean_digital_pdf(tmp_path) -> None:
    """Uploading an image/PDF/Word form stores a clean converted digital form without colliding overlays."""
    import asyncio
    import zipfile
    from pypdf import PdfReader
    from app.documents.validators import DOCX_MIME, validate_document_bytes
    from app.forms.pdf_generator import generate_form_pdf
    from app.models import CustomFormFieldSpec, CustomFormSchema, FieldData, FieldStatus, FormType

    # 1) Verify Word (.docx) upload parses natively into structured editable fields
    docx_buf = io.BytesIO()
    with zipfile.ZipFile(docx_buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body>"
                "<w:p><w:r><w:t>1. Applicant Full Name: _______________</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>2. Mobile Number: _____________________</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>3. Permanent Address: _________________</w:t></w:r></w:p>"
                "</w:body></w:document>"
            ),
        )
    validated_docx = validate_document_bytes(
        docx_buf.getvalue(),
        filename="application_form.docx",
        content_type=DOCX_MIME,
    )
    analyzer = BlankFormAnalyzer(sarvam_api_key="test", default_demo_mode=False)
    analyzed = asyncio.run(
        analyzer.analyze(validated=validated_docx, filename="application_form.docx", language_code="en-IN")
    )
    assert [f.label for f in analyzed.fields] == ["Applicant Full Name", "Mobile Number", "Permanent Address"]

    # 2) Verify converted custom form renders a clean digital table without overlay clutter
    schema = CustomFormSchema(
        title="Uploaded Word Form",
        description="Clean converted form",
        fields=[
            CustomFormFieldSpec(
                name="applicant_full_name",
                label="Applicant Full Name",
                question="Your name?",
                field_kind="text",
            )
        ],
    )
    out_stream = io.BytesIO()
    generate_form_pdf(
        output_dir=str(tmp_path / "pdfs"),
        session_id="sess12345678",
        form_type=FormType.CUSTOM,
        language_code="en-IN",
        fields={
            "applicant_full_name": FieldData(
                field_name="applicant_full_name",
                label="Applicant Full Name",
                value="Sita Devi",
                status=FieldStatus.CONFIRMED,
            )
        },
        is_demo=False,
        custom_schema=schema,
        output_stream=out_stream,
        preview_mode=True,
    )
    reader = PdfReader(io.BytesIO(out_stream.getvalue()))
    txt = reader.pages[0].extract_text() or ""
    assert "Applicant Full Name" in txt
    assert "Sita Devi" in txt
    assert "Original Spoken Transcript" not in txt


def test_name_spelling_check_thank_you_and_grievance_intake(tmp_path) -> None:
    """Verify name casing/spelling prompt, 'Thank you!' feedback, grievance completion message, and unlisted service intake."""
    _, client = _make_app(tmp_path)

    # 1) Unlisted spoken service returns a Customer Service & Grievance intake schema warmly
    disc = client.post(
        "/api/services/discover",
        json={"language_code": "en-IN", "transcript": "I need a water connection certificate"},
    )
    assert disc.status_code == 200
    dbody = disc.json()
    assert dbody["custom_schema"] is not None
    assert "grievance" in dbody["custom_schema"]["title"].lower()
    assert "thank you" in dbody["assistant_message"].lower()

    # 2) Name spelling normalization + check prompt + warm Thank you + Grievance completion message
    grievance_schema = {
        "title": "Customer Grievance & Service Complaint Desk",
        "description": "Grievance desk",
        "fields": [
            {
                "name": "full_name",
                "label": "Full Name",
                "question": "What is your name?",
                "field_kind": "text",
                "required": True,
            },
            {
                "name": "contact_number",
                "label": "Mobile Number",
                "question": "What is your mobile number?",
                "field_kind": "phone",
                "required": True,
            },
        ],
    }
    sess = client.post(
        "/api/sessions",
        json={"form_type": "custom", "language_code": "en-IN", "custom_schema": grievance_schema},
    ).json()
    headers = {"Authorization": f"Bearer {sess['access_token']}"}

    t1 = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={"transcript": "my name is akhila vaikunthpuri", "confidence": 0.95},
    ).json()
    assert t1["fields"]["full_name"]["value"] == "Akhila Vaikunthpuri"
    assert "spelling" in t1["assistant_message"].lower()

    t2 = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={"transcript": "Yes", "confidence": 0.96},
    ).json()
    assert t2["assistant_message"].lower().startswith("thank you!")

    t3 = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={"transcript": "9876543210", "confidence": 0.96},
    ).json()
    assert t3["state"] == "CONFIRM"

    t4 = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={"transcript": "Yes", "confidence": 0.96},
    ).json()
    assert t4["state"] == "REVIEW"
    assert "consult" in t4["assistant_message"].lower()
    assert "download your grievance" in t4["assistant_message"].lower()


def test_sarvam_tts_preserves_default_speaker_when_unset() -> None:
    from app.voice.sarvam import SarvamTTSProvider

    provider = SarvamTTSProvider(api_key="test-key", model="bulbul:v4-flash", speaker="")
    assert provider._effective_speaker("te-IN") is None
    assert provider._effective_speaker("en-IN") is None


def test_telugu_codemix_document_offer_triggers_open_camera(tmp_path) -> None:
    """Spoken code-mix offer like 'నేను document ఇస్తాను. అది చూసి fill up చేసుకో' opens camera instead of storing."""
    _, client = _make_app(tmp_path)
    sess = client.post("/api/sessions", json={"form_type": "pension", "language_code": "te-IN"}).json()
    headers = {"Authorization": f"Bearer {sess['access_token']}"}
    res = client.post(
        f"/api/sessions/{sess['session_id']}/turn",
        headers=headers,
        json={
            "transcript": "నా enrollment number అడుగుతున్నావా నువ్వు? లేకపోతే చెప్పు, నేను document ఇస్తాను. అది చూసి fill up చేసుకో.",
            "confidence": 0.94,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["recommended_action"] == "open_camera"
    assert body["fields"]["full_name"]["value"] is None


def test_doc_ai_header_caption_and_fee_table_skipped() -> None:
    """Layout tags header/image-caption/footnote and Page-2 instruction/fee tables must not become form fields."""
    analyzer = BlankFormAnalyzer(sarvam_api_key="test", default_demo_mode=False)
    blocks = [
        OCRBlock(text="Unique Identification Authority of India", confidence=0.95, layout_tag="header"),
        OCRBlock(text="FORM 1: Aadhaar Enrolment and Update", confidence=0.95, layout_tag="image-caption"),
        OCRBlock(text="* In case applicant is a person with disability...", confidence=0.95, layout_tag="footnote"),
        OCRBlock(
            text="<table><tr><th>S.<br>No.</th><th>Item</th><th>Instruction</th><th>Mandatory or optional</th></tr><tr><td>1</td><td>Purpose</td><td>Please tick</td><td>Mandatory</td></tr></table>",
            confidence=0.95,
            page=2,
            layout_tag="table",
        ),
        OCRBlock(
            text='<table><tr><td>1</td><td colspan="9">Purpose: <input type="checkbox"> Enrolment OR <input type="checkbox"> Update</td></tr><tr><td colspan="4">(d) Email:</td><td colspan="5">(e) Mobile number:</td></tr></table>',
            confidence=0.95,
            bbox=(0.07, 0.07, 0.86, 0.85),
            page=1,
            layout_tag="table",
        ),
    ]
    specs = analyzer.parse_blocks_to_fields(blocks=blocks, language_code="en-IN", filename="Form_1_Eng.pdf")
    labels = [s.label for s in specs]
    assert labels == ["Purpose", "Email", "Mobile number"]
    assert "Enrolment, Update" in specs[0].question


def test_mapper_explains_certificate_number_and_issued_date_locations() -> None:
    from app.documents.base import OCRResult
    from app.documents.mapper import DocumentFieldMapper
    from app.models import FieldData, FormType

    mapper = DocumentFieldMapper()
    res = mapper.map_result(
        ocr_result=OCRResult(
            provider="test-ocr",
            is_demo=True,
            language_code="en-IN",
            document_kind="uploaded_document",
            candidates=(),
            blocks=(
                OCRBlock(text="Certificate No: CERT-2026-4410", confidence=0.95, bbox=(0.35, 0.45, 0.30, 0.08)),
                OCRBlock(text="Issued on: 14/08/2024", confidence=0.93, bbox=(0.68, 0.12, 0.25, 0.06)),
            ),
        ),
        form_type=FormType.PENSION,
        language_code="en-IN",
        existing_fields={"full_name": FieldData(field_name="full_name", label="Full Name")},
    )
    assert len(res.unmapped_highlights) == 2
    cert_hl, date_hl = res.unmapped_highlights
    assert "Certificate / ID Number" in cert_hl.label
    assert "middle of your document" in cert_hl.voice_explanation
    assert "Issued Date" in date_hl.label
    assert "top-right corner" in date_hl.voice_explanation


def test_active_service_workflows_and_discovery(tmp_path) -> None:
    _, client = _make_app(tmp_path)

    wf_res = client.get("/api/services/workflows?language_code=en-IN")
    assert wf_res.status_code == 200
    wfs = wf_res.json()["workflows"]
    assert {w["workflow_id"] for w in wfs} == {"bank_account", "appointment", "grievance"}

    for utterance in (
        "I want to open a bank account",
        "I need to book an appointment",
        "I want to file a customer grievance complaint",
    ):
        disc = client.post(
            "/api/services/discover",
            json={"language_code": "en-IN", "transcript": utterance},
        )
        assert disc.status_code == 200
        body = disc.json()
        assert body["supported"] is True
        assert body["detected_service"] == "custom"
        assert body["requires_confirmation"] is True
        assert body["custom_schema"] is not None
        assert len(body["workflow_tips"]) >= 2


def test_custom_field_strips_spoken_fillers_smooths_tts_and_case_insensitive_ocr(tmp_path) -> None:
    """Verify 'My ward number is 562' -> '562', natural TTS punctuation smoothing, and idempotent OCR confirm."""
    from app.documents.base import OCRExtractedCandidate, OCRResult
    from app.documents.mapper import DocumentFieldMapper
    from app.forms.extractor import DeterministicExtractor
    from app.models import CustomFormFieldSpec, CustomFormSchema, FieldData, FieldStatus, FormType
    from app.voice.sarvam import _smooth_spoken_text

    extractor = DeterministicExtractor()
    ext_ward = extractor.extract_field(
        form_type=FormType.CUSTOM,
        field_name="ward_no",
        transcript="My ward number is 562",
        language_code="en-IN",
    )
    assert ext_ward.success and ext_ward.value == "562"

    ext_po = extractor.extract_field(
        form_type=FormType.CUSTOM,
        field_name="post_office",
        transcript="The post office is Uppal please",
        language_code="en-IN",
    )
    assert ext_po.success and ext_po.value == "Uppal"

    assert _smooth_spoken_text("Area/Locality/Sector — 17/08/2004") == "Area or Locality or Sector , 17/08/2004"

    # Case-insensitive matching OCR candidate ("FEMALE" vs confirmed "Female") must NOT flag as conflict
    mapper = DocumentFieldMapper()
    custom_schema = CustomFormSchema(
        title="Form 1",
        fields=[
            CustomFormFieldSpec(name="gender", label="Gender", question="Gender?", field_kind="text"),
        ],
    )
    mapped = mapper.map_result(
        ocr_result=OCRResult(
            provider="sarvam-doc-ai",
            is_demo=False,
            language_code="en-IN",
            document_kind="id_card",
            candidates=(
                OCRExtractedCandidate(
                    field_name="gender",
                    candidate_value="FEMALE",
                    source_snippet="FEMALE",
                    confidence=0.99,
                ),
            ),
        ),
        form_type=FormType.CUSTOM,
        language_code="en-IN",
        existing_fields={"gender": FieldData(field_name="gender", label="Gender", value="Female", status=FieldStatus.CONFIRMED)},
        custom_schema=custom_schema,
    )
    assert len(mapped.candidates) == 1
    assert mapped.candidates[0].existing_confirmed_conflict is False




