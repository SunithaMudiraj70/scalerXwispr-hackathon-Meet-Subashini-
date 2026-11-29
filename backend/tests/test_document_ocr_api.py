"""End-to-end Phase 3 OCR API integration tests: scan, confirm, conflict, cancel, expiry, and Sarvam adapter."""

from __future__ import annotations

import asyncio
import io
import json
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.documents.base import DocumentProviderError, OCRInput, OCRResult, OCRExtractedCandidate
from app.documents.mapper import DocumentFieldMapper
from app.documents.sarvam_ocr import SarvamDocumentOCRProvider
from app.main import create_app
from app.models import FieldData, FieldStatus, FormType


def _make_app(tmp_path, **overrides):
    settings = Settings(
        database_path=str(tmp_path / "ocr_api.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
        **overrides,
    )
    app = create_app(settings)
    return app, TestClient(app), settings


def _make_png_bytes(size=(120, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_scan_requires_auth_and_form_and_leaves_session_fields_untouched(tmp_path) -> None:
    app, client, _ = _make_app(tmp_path)
    png = _make_png_bytes()

    s_no_form = client.post("/api/sessions", json={"language_code": "te-IN"}).json()
    sid_nf, tok_nf = s_no_form["session_id"], s_no_form["access_token"]

    # Missing Bearer token -> 401
    unauth = client.post(
        f"/api/sessions/{sid_nf}/documents/scan",
        files={"file": ("bill.png", png, "image/png")},
    )
    assert unauth.status_code == 401

    # Session without selected form -> 400
    no_form = client.post(
        f"/api/sessions/{sid_nf}/documents/scan",
        headers={"Authorization": f"Bearer {tok_nf}"},
        files={"file": ("bill.png", png, "image/png")},
    )
    assert no_form.status_code == 400

    # Session with pension form -> scan returns candidates but does not mutate fields
    s1 = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    ).json()
    sid, tok = s1["session_id"], s1["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    scan_res = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("utility_bill.png", png, "image/png")},
    )
    assert scan_res.status_code == 200
    body = scan_res.json()
    assert body["raw_document_retained"] is False
    assert body["is_demo"] is True
    assert len(body["candidates"]) >= 3

    # Verify session fields remain completely untouched until explicit confirmation
    sess_after = client.get(f"/api/sessions/{sid}", headers=hdrs).json()
    assert sess_after["completed_count"] == 0
    assert all(f["status"] == "empty" for f in sess_after["fields"].values())


def test_confirm_correct_reject_conflict_protection_and_pdf_continuation(tmp_path) -> None:
    app, client, _ = _make_app(tmp_path)
    png = _make_png_bytes()

    s1 = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, tok = s1["session_id"], s1["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    # Citizen first answers full_name manually/by voice as confirmed ("Rama Rao")
    patch_res = client.patch(
        f"/api/sessions/{sid}/fields/full_name",
        headers=hdrs,
        json={"value": "Rama Rao", "confirm": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["fields"]["full_name"]["status"] == "confirmed"

    # Scan returns English passbook candidate (full_name="Lakshmi Devi", address, district, contact_number)
    scan = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("passbook.png", png, "image/png")},
    ).json()
    by_field = {c["field_name"]: c for c in scan["candidates"]}
    assert by_field["full_name"]["existing_confirmed_conflict"] is True
    assert by_field["full_name"]["existing_value"] == "Rama Rao"

    # Attempting to confirm full_name without overwrite_existing=True MUST return 409 Conflict
    conflict_res = client.post(
        f"/api/sessions/{sid}/documents/confirm",
        headers=hdrs,
        json={
            "scan_id": scan["scan_id"],
            "decisions": [
                {"candidate_id": by_field["full_name"]["candidate_id"], "action": "confirm", "overwrite_existing": False},
                {"candidate_id": by_field["address"]["candidate_id"], "action": "confirm"},
            ],
        },
    )
    assert conflict_res.status_code == 409
    assert "full_name" in conflict_res.json()["detail"]["conflict_fields"]
    # Partial updates must not leak during 409 conflict
    assert client.get(f"/api/sessions/{sid}", headers=hdrs).json()["fields"]["address"]["status"] == "empty"

    # Reject conflicting full_name, confirm address & district, correct contact_number
    confirm_res = client.post(
        f"/api/sessions/{sid}/documents/confirm",
        headers=hdrs,
        json={
            "scan_id": scan["scan_id"],
            "decisions": [
                {"candidate_id": by_field["full_name"]["candidate_id"], "action": "reject"},
                {"candidate_id": by_field["address"]["candidate_id"], "action": "confirm"},
                {"candidate_id": by_field["district"]["candidate_id"], "action": "confirm"},
                {
                    "candidate_id": by_field["contact_number"]["candidate_id"],
                    "action": "correct",
                    "corrected_value": "9988776655",
                },
            ],
        },
    )
    assert confirm_res.status_code == 200
    updated = confirm_res.json()
    assert updated["fields"]["full_name"]["value"] == "Rama Rao"
    assert updated["fields"]["address"]["status"] == "confirmed"
    assert updated["fields"]["address"]["extraction_source"] == "ocr"
    assert updated["fields"]["district"]["extraction_source"] == "ocr"
    assert updated["fields"]["contact_number"]["value"] == "9988776655"
    assert updated["fields"]["contact_number"]["extraction_source"] == "manual"
    # Remaining unfilled fields continue seamlessly via voice prompts (age -> monthly_income)
    assert updated["state"] == "ASK_QUESTION"
    assert updated["current_field"] in ("age", "monthly_income")

    # Fill remaining fields and verify PDF export still works end-to-end
    client.patch(f"/api/sessions/{sid}/fields/age", headers=hdrs, json={"value": "68", "confirm": True})
    client.patch(f"/api/sessions/{sid}/fields/monthly_income", headers=hdrs, json={"value": "2000", "confirm": True})
    pdf_res = client.post(f"/api/sessions/{sid}/generate-pdf", headers=hdrs, json={"user_confirmed": True})
    assert pdf_res.status_code == 200
    assert pdf_res.json()["state"] == "COMPLETED"
    pdf_name = pdf_res.json()["pdf_filename"]

    # Combined deletion check: deleting session removes both PDF file and OCR scans/candidates
    del_res = client.delete(f"/api/sessions/{sid}", headers=hdrs)
    assert del_res.status_code == 200
    assert not (tmp_path / "pdfs" / pdf_name).exists()
    with app.state.repo._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM ocr_scans WHERE session_id = ?", (sid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM ocr_candidates WHERE session_id = ?", (sid,)).fetchone()[0] == 0


def test_duplicate_scan_supersedes_cancel_and_expiration(tmp_path) -> None:
    app, client, _ = _make_app(tmp_path)
    png = _make_png_bytes()

    s1 = client.post("/api/sessions", json={"language_code": "hi-IN", "form_type": "hospital"}).json()
    sid, tok = s1["session_id"], s1["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    scan1 = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("opd1.png", png, "image/png")},
    ).json()
    scan2 = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("opd2.png", png, "image/png")},
    ).json()

    # Confirming superseded scan1 must fail
    superseded_attempt = client.post(
        f"/api/sessions/{sid}/documents/confirm",
        headers=hdrs,
        json={
            "scan_id": scan1["scan_id"],
            "decisions": [{"candidate_id": scan1["candidates"][0]["candidate_id"], "action": "confirm"}],
        },
    )
    assert superseded_attempt.status_code == 400

    # Cancel scan2 cleanly
    cancel_res = client.post(
        f"/api/sessions/{sid}/documents/scans/{scan2['scan_id']}/cancel",
        headers=hdrs,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["cancelled"] is True

    # Scan3 expires -> 410 Gone
    scan3 = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("opd3.png", png, "image/png")},
    ).json()
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    with app.state.repo._connect() as conn:
        conn.execute("UPDATE ocr_scans SET expires_at = ? WHERE scan_id = ?", (past, scan3["scan_id"]))

    expired_res = client.post(
        f"/api/sessions/{sid}/documents/confirm",
        headers=hdrs,
        json={
            "scan_id": scan3["scan_id"],
            "decisions": [{"candidate_id": scan3["candidates"][0]["candidate_id"], "action": "confirm"}],
        },
    )
    assert expired_res.status_code == 410


def test_post_ocr_allows_aadhaar_id_but_flags_sensitive_credentials() -> None:
    mapper = DocumentFieldMapper()

    # 1) Aadhaar / ID helper cards should map safe form fields (name) rather than blocking service delivery
    aadhaar_ocr = OCRResult(
        provider="demo-mock-ocr",
        is_demo=True,
        language_code="en-IN",
        document_kind="uploaded_document",
        candidates=(
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="Citizen Name",
                source_snippet="UIDAI Aadhaar 1234 5678 9012",
                confidence=0.9,
            ),
        ),
    )
    mapped_id = mapper.map_result(
        ocr_result=aadhaar_ocr,
        form_type=FormType.PENSION,
        language_code="en-IN",
        existing_fields={"full_name": FieldData(field_name="full_name", label="Full Name")},
    )
    assert mapped_id.aadhaar_marker_detected is False
    assert mapped_id.sensitive_credential_detected is False
    assert len(mapped_id.candidates) == 1
    assert mapped_id.candidates[0].candidate_value == "Citizen Name"

    # 2) Genuinely sensitive credentials (Debit/ATM PIN, CVV, OTP, Password) MUST be flagged & discarded
    sensitive_ocr = OCRResult(
        provider="demo-mock-ocr",
        is_demo=True,
        language_code="en-IN",
        document_kind="uploaded_document",
        candidates=(
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="Citizen Name",
                source_snippet="Debit Card PIN: 4512, CVV 789",
                confidence=0.9,
            ),
        ),
    )
    mapped_secret = mapper.map_result(
        ocr_result=sensitive_ocr,
        form_type=FormType.PENSION,
        language_code="en-IN",
        existing_fields={"full_name": FieldData(field_name="full_name", label="Full Name")},
    )
    assert mapped_secret.sensitive_credential_detected is True
    assert mapped_secret.candidates == ()
    assert any("PIN" in w or "Security" in w for w in mapped_secret.warnings)


def test_mocked_sarvam_doc_ai_provider_lifecycle_and_errors() -> None:
    calls = {"poll": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/extract"):
            return httpx.Response(200, json={"job_id": "job-123", "status": "pending"})
        if request.url.path.endswith("/job-123/status"):
            calls["poll"] += 1
            return httpx.Response(200, json={"status": "completed"})
        if request.url.path.endswith("/job-123/results"):
            return httpx.Response(
                200,
                json={
                    "extracted_fields": {
                        "full_name": {"value": "Lakshmi Devi", "confidence": 0.92},
                        "district": "Warangal",
                    }
                },
            )
        return httpx.Response(404)

    async def _run():
        transport = httpx.MockTransport(handler)
        orig_async_client = httpx.AsyncClient

        class _MockClient(httpx.AsyncClient):
            def __init__(self, *args, **kwargs):
                kwargs["transport"] = transport
                super().__init__(*args, **kwargs)

        httpx.AsyncClient = _MockClient  # type: ignore[misc]
        try:
            provider = SarvamDocumentOCRProvider(api_key="test-key", poll_interval_seconds=0.0)
            res = await provider.extract(
                OCRInput(
                    document_bytes=b"img",
                    filename="bill.jpg",
                    content_type="image/jpeg",
                    language_code="en-IN",
                    form_type=FormType.PENSION,
                )
            )
            assert res.provider == "sarvam-doc-ai"
            assert res.is_demo is False
            assert calls["poll"] == 1
            assert {c.field_name for c in res.candidates} == {"full_name", "district"}

            # Timeout failure
            def timeout_handler(request: httpx.Request) -> httpx.Response:
                raise httpx.ReadTimeout("timeout", request=request)

            class _TimeoutClient(orig_async_client):
                def __init__(self, *args, **kwargs):
                    kwargs["transport"] = httpx.MockTransport(timeout_handler)
                    super().__init__(*args, **kwargs)

            httpx.AsyncClient = _TimeoutClient  # type: ignore[misc]
            try:
                await provider.extract(
                    OCRInput(
                        document_bytes=b"img",
                        filename="bill.jpg",
                        content_type="image/jpeg",
                        language_code="en-IN",
                        form_type=FormType.PENSION,
                    )
                )
                assert False, "Expected DocumentProviderError on timeout"
            except DocumentProviderError:
                pass
        finally:
            httpx.AsyncClient = orig_async_client  # type: ignore[misc]

    asyncio.run(_run())


def test_ocr_scan_returns_bbox_voice_explanations_and_normalizes_pixel_boxes(tmp_path) -> None:
    app, client, _ = _make_app(tmp_path)
    png = _make_png_bytes((1000, 500))

    s = client.post("/api/sessions", json={"language_code": "te-IN", "form_type": "pension"}).json()
    sid, tok = s["session_id"], s["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    scan_res = client.post(
        f"/api/sessions/{sid}/documents/scan",
        headers=hdrs,
        files={"file": ("passbook.png", png, "image/png")},
    )
    assert scan_res.status_code == 200
    body = scan_res.json()
    assert len(body["candidates"]) >= 3
    first = body["candidates"][0]
    assert first["bbox"] is not None
    assert first["region_hint"]
    assert first["voice_explanation"]
    assert len(body["unmapped_highlights"]) >= 2
    assert body["unmapped_highlights"][0]["bbox"] is not None
    assert body["unmapped_highlights"][0]["voice_explanation"]
    joined_expl = " ".join(h["voice_explanation"] for h in body["unmapped_highlights"])
    assert "ఎరుపు గీత పైభాగంలో" in joined_expl
    assert "క్రింది ఎడమ మూలలో" in joined_expl

    # Also verify English corner/red-line explanations for ID number & Issued Date
    s_en = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    scan_en = client.post(
        f"/api/sessions/{s_en['session_id']}/documents/scan",
        headers={"Authorization": f"Bearer {s_en['access_token']}"},
        files={"file": ("passbook.png", png, "image/png")},
    ).json()
    en_joined = " ".join(h["voice_explanation"] for h in scan_en["unmapped_highlights"])
    assert "above the red line" in en_joined
    assert "bottom-left corner" in en_joined
    assert "Issued Date" in en_joined

    # Verify pixel-space bounding box normalization and block bbox inheritance on SarvamDocumentOCRProvider
    provider = SarvamDocumentOCRProvider(api_key="test-key")
    parsed = provider._parse_result_payload(
        {
            "extracted_fields": {
                "full_name": {
                    "value": "Lakshmi Devi",
                    "confidence": 0.94,
                    "bounding_box": {"x": 100, "y": 100, "width": 400, "height": 50},
                },
                "district": "Warangal",
            },
            "blocks": [
                {
                    "text": "District: Warangal",
                    "confidence": 0.92,
                    "bbox": [100, 200, 300, 40],
                },
                {
                    "text": "Slip ID: PB-991",
                    "confidence": 0.95,
                    "bbox": [600, 40, 250, 40],
                },
            ],
        },
        "en-IN",
        image_size=(1000, 500),
    )
    by_name = {c.field_name: c for c in parsed.candidates}
    assert by_name["full_name"].bbox == (0.1, 0.2, 0.4, 0.1)
    assert by_name["district"].bbox == (0.1, 0.4, 0.3, 0.08)
    assert parsed.blocks[1].bbox == (0.6, 0.08, 0.25, 0.08)

    # Verify live Sarvam /doc-ai/v1/job/{id}/results shape ('result' + 'annotations[].sources[].region_norm')
    sarvam_live = provider._parse_result_payload(
        {
            "job_id": "job-live-1",
            "status": "completed",
            "result": {
                "contact_number": "9848012345",
                "document_reference_number": "PB-2026-88",
            },
            "annotations": {
                "contact_number": {
                    "confidence": 1,
                    "sources": [{"page_num": 1, "region_norm": [0.14, 0.39, 0.24, 0.45]}],
                },
                "document_reference_number": {
                    "confidence": 0.92,
                    "sources": [{"page_num": 1, "region_norm": [0.55, 0.08, 0.85, 0.14]}],
                },
            },
        },
        "en-IN",
    )
    live_by_name = {c.field_name: c for c in sarvam_live.candidates}
    assert live_by_name["contact_number"].candidate_value == "9848012345"
    assert live_by_name["contact_number"].confidence == 1.0
    assert live_by_name["contact_number"].bbox == (0.14, 0.39, 0.1, 0.06)
    assert any("ID / Ref No: PB-2026-88" in b.text for b in sarvam_live.blocks)


def test_custom_form_numeric_pincode_and_dob_patch_confirm(tmp_path) -> None:
    _, client, _ = _make_app(tmp_path)
    s = client.post(
        "/api/sessions",
        json={
            "language_code": "en-IN",
            "form_type": "custom",
            "custom_schema": {
                "form_id": "custom_test_1",
                "title": "Uploaded Form",
                "fields": [
                    {
                        "name": "pin_code",
                        "label": "PIN code",
                        "question": "What is your PIN code?",
                        "field_kind": "number",
                        "required": True,
                    },
                    {
                        "name": "date_of_birth_age",
                        "label": "Date of Birth / Age",
                        "question": "What is your Date of Birth or Age?",
                        "field_kind": "date",
                        "required": True,
                    },
                ],
            },
        },
    ).json()
    sid, tok = s["session_id"], s["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    pin_res = client.patch(
        f"/api/sessions/{sid}/fields/pin_code",
        headers=hdrs,
        json={"value": "500039", "confirm": True},
    )
    assert pin_res.status_code == 200
    assert pin_res.json()["fields"]["pin_code"]["value"] == "500039"
    assert pin_res.json()["fields"]["pin_code"]["status"] == "confirmed"

    dob_res = client.patch(
        f"/api/sessions/{sid}/fields/date_of_birth_age",
        headers=hdrs,
        json={"value": "17.08.2004", "confirm": True},
    )
    assert dob_res.status_code == 200
    assert dob_res.json()["fields"]["date_of_birth_age"]["value"] == "2004-08-17"
    assert dob_res.json()["fields"]["date_of_birth_age"]["status"] == "confirmed"
