"""Phase 3 Milestone 1 tests: upload validation, mock OCR, and temporary candidate lifecycle."""

from __future__ import annotations

import asyncio
import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import NameObject, TextStringObject
from starlette.datastructures import Headers

from app.config import Settings
from app.conversation.engine import ConversationEngine
from app.database import SessionRepository
from app.documents.base import (
    DocumentResourceLimitError,
    DocumentTooLargeError,
    OCRInput,
    UnsupportedDocumentError,
)
from app.documents.mock_ocr import MockDocumentOCRProvider
from app.documents.validators import (
    RequestSizeLimitMiddleware,
    read_and_validate_upload,
    validate_document_bytes,
)
from app.forms.definitions import HOSPITAL_FIELDS, PENSION_FIELDS
from app.models import FormType


def _make_image_bytes(fmt: str, size: tuple[int, int] = (320, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(240, 245, 250)).save(buf, format=fmt)
    return buf.getvalue()


def _make_pdf_bytes(num_pages: int = 1, *, encrypt_password: str | None = None, js_action: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=300, height=400)
    if js_action:
        writer._root_object.update({NameObject("/OpenAction"): TextStringObject("/JavaScript (alert(1))")})
    if encrypt_password:
        writer.encrypt(encrypt_password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class _TrackingUploadFile:
    """Async UploadFile-compatible stub tracking handle close() cleanup."""

    def __init__(self, data: bytes, filename: str, content_type: str) -> None:
        self._stream = io.BytesIO(data)
        self.filename = filename
        self.content_type = content_type
        self.headers = Headers({"content-type": content_type})
        self.closed = False

    async def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    async def close(self) -> None:
        self.closed = True
        self._stream.close()


def test_valid_jpeg_png_webp_and_bounded_pdf_uploads() -> None:
    for fmt, ext, mime in (
        ("JPEG", "sample.jpg", "image/jpeg"),
        ("PNG", "sample.png", "image/png"),
        ("WEBP", "sample.webp", "image/webp"),
    ):
        raw = _make_image_bytes(fmt, size=(400, 300))
        validated = validate_document_bytes(raw, filename=ext, content_type=mime)
        assert validated.content_type == mime
        assert validated.is_pdf is False
        assert validated.width == 400
        assert validated.height == 300
        assert validated.content_identified_by_filename_only is False

    pdf_5 = _make_pdf_bytes(5)
    validated_pdf = validate_document_bytes(pdf_5, filename="bill.pdf", content_type="application/pdf")
    assert validated_pdf.content_type == "application/pdf"
    assert validated_pdf.is_pdf is True
    assert validated_pdf.page_count == 5


def test_unsupported_formats_and_spoofed_extensions_rejected() -> None:
    # Empty
    with pytest.raises(UnsupportedDocumentError):
        validate_document_bytes(b"", filename="empty.jpg", content_type="image/jpeg")

    # SVG XSS attempt
    with pytest.raises(UnsupportedDocumentError):
        validate_document_bytes(
            b"<svg onload='alert(1)'></svg>",
            filename="evil.svg",
            content_type="image/svg+xml",
        )

    # Spoofed extension: JPEG bytes uploaded as .png / image/png
    jpg = _make_image_bytes("JPEG")
    with pytest.raises(UnsupportedDocumentError):
        validate_document_bytes(jpg, filename="fake.png", content_type="image/png")

    # Spoofed HTML bytes disguised as .jpg / image/jpeg
    with pytest.raises(UnsupportedDocumentError):
        validate_document_bytes(
            b"<html><body>not an image</body></html>",
            filename="fake.jpg",
            content_type="image/jpeg",
        )


def test_oversized_documents_and_upload_handle_cleanup() -> None:
    small_limit = 1024
    large_jpg = _make_image_bytes("JPEG", size=(800, 800))
    assert len(large_jpg) > small_limit

    with pytest.raises(DocumentTooLargeError):
        validate_document_bytes(
            large_jpg,
            filename="big.jpg",
            content_type="image/jpeg",
            max_bytes=small_limit,
        )

    # Verify UploadFile handle is always closed in finally even on oversized stream failure
    tracker = _TrackingUploadFile(large_jpg, "big.jpg", "image/jpeg")
    with pytest.raises(DocumentTooLargeError):
        asyncio.run(read_and_validate_upload(tracker, max_bytes=small_limit, chunk_size=256))
    assert tracker.closed is True

    # Verify UploadFile handle closes cleanly on valid upload too
    valid_png = _make_image_bytes("PNG", size=(100, 100))
    ok_tracker = _TrackingUploadFile(valid_png, "ok.png", "image/png")
    res = asyncio.run(read_and_validate_upload(ok_tracker, max_bytes=1024 * 1024))
    assert ok_tracker.closed is True
    assert res.width == 100


def test_asgi_request_size_limit_middleware_blocks_oversized_multipart() -> None:
    async def dummy_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    guarded = RequestSizeLimitMiddleware(dummy_app, max_request_bytes=1024)
    client = TestClient(guarded)
    res = client.post("/api/sessions/abc/documents/scan", content=b"x" * 2048)
    assert res.status_code == 413


def test_corrupt_images_and_excessive_dimensions_rejected() -> None:
    # Corrupt JPEG header + garbage body
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(
            b"\xff\xd8\xff\xe0CORRUPTED_BYTES_ONLY",
            filename="broken.jpg",
            content_type="image/jpeg",
        )

    # Valid PNG whose pixel count exceeds tight max_image_pixels bound
    png_600 = _make_image_bytes("PNG", size=(600, 600))
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(
            png_600,
            filename="huge.png",
            content_type="image/png",
            max_image_pixels=200_000,
        )

    # Dimension cap
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(
            png_600,
            filename="wide.png",
            content_type="image/png",
            max_image_dimension=500,
        )


def test_encrypted_pdf_over_page_limit_and_active_content_rejected() -> None:
    encrypted_pdf = _make_pdf_bytes(1, encrypt_password="secret")
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(encrypted_pdf, filename="locked.pdf", content_type="application/pdf")

    pdf_6 = _make_pdf_bytes(6)
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(
            pdf_6,
            filename="too_long.pdf",
            content_type="application/pdf",
            max_pdf_pages=5,
        )

    js_pdf = _make_pdf_bytes(1, js_action=True)
    with pytest.raises(DocumentResourceLimitError):
        validate_document_bytes(js_pdf, filename="scripted.pdf", content_type="application/pdf")


def test_advisory_filename_warning_distinguished_from_content_identification() -> None:
    jpg = _make_image_bytes("JPEG")
    # Aadhaar/ID filenames should no longer trigger blocking/exclusion warnings
    id_res = validate_document_bytes(jpg, filename="my_aadhaar_front.jpg", content_type="image/jpeg")
    assert id_res.advisory_filename_warning is None
    assert id_res.content_identified_by_filename_only is False

    # Sensitive banking credential filenames MUST trigger advisory warning
    pin_res = validate_document_bytes(jpg, filename="debit_pin_and_password.jpg", content_type="image/jpeg")
    assert pin_res.advisory_filename_warning is not None
    assert "advisory" in pin_res.advisory_filename_warning.lower()
    assert pin_res.content_identified_by_filename_only is False


def test_mock_ocr_all_languages_and_data_minimization() -> None:
    provider = MockDocumentOCRProvider()
    pension_allowed = {f.name for f in PENSION_FIELDS}
    hospital_allowed = {f.name for f in HOSPITAL_FIELDS}
    forbidden_terms = ("account", "balance", "ifsc", "diagnosis", "medication", "aadhaar")

    for lang in ("te-IN", "hi-IN", "en-IN"):
        for form_type, allowed in (
            (FormType.PENSION, pension_allowed),
            (FormType.HOSPITAL, hospital_allowed),
        ):
            out = asyncio.run(
                provider.extract(
                    OCRInput(
                        document_bytes=b"mock",
                        filename="doc.jpg",
                        content_type="image/jpeg",
                        language_code=lang,
                        form_type=form_type,
                    )
                )
            )
            assert out.is_demo is True
            assert out.language_code == lang
            assert len(out.candidates) >= 3
            for cand in out.candidates:
                assert cand.field_name in allowed
                combined = f"{cand.field_name} {cand.candidate_value} {cand.source_snippet}".lower()
                assert not any(term in combined for term in forbidden_terms)


def test_ocr_candidate_lifecycle_isolation_expiration_superseding_and_cleanup(tmp_path) -> None:
    db_path = str(tmp_path / "m1.db")
    pdf_dir = str(tmp_path / "pdfs")
    settings = Settings(database_path=db_path, pdf_output_dir=pdf_dir, app_demo_mode=True)
    settings.ensure_directories()

    repo = SessionRepository(db_path, retention_hours=24.0, ocr_candidate_ttl_minutes=30.0)
    engine = ConversationEngine(repo)
    s1 = engine.create_session(language_code="te-IN", form_type=FormType.PENSION, is_demo=True)
    s2 = engine.create_session(language_code="hi-IN", form_type=FormType.HOSPITAL, is_demo=True)

    before_fields = json.dumps({k: v.model_dump(mode="json") for k, v in s1.fields.items()}, sort_keys=True)
    t0 = datetime.now(timezone.utc)

    # Scan 1 created without touching sessions.fields_json
    scan1 = repo.create_ocr_scan(
        session_id=s1.session_id,
        scan_id="scan-1111",
        form_type=FormType.PENSION,
        language_code="te-IN",
        provider="demo-mock-ocr",
        is_demo=True,
        document_kind="utility_bill",
        candidates=[
            {
                "field_name": "full_name",
                "candidate_value": "లక్ష్మి దేవి",
                "source_snippet": "పేరు: లక్ష్మి దేవి",
                "confidence": 0.94,
                "bbox": [0.1, 0.2, 0.4, 0.05],
            }
        ],
        now=t0,
    )
    assert scan1["status"] == "pending"
    assert len(scan1["candidates"]) == 1

    # Confirm scanning did not modify sessions.fields_json
    sess_after_scan = engine.get_session(s1.session_id)
    after_fields = json.dumps(
        {k: v.model_dump(mode="json") for k, v in sess_after_scan.fields.items()},
        sort_keys=True,
    )
    assert after_fields == before_fields

    # Session isolation: s2 cannot read or cancel s1's scan
    assert repo.get_ocr_scan(s2.session_id, "scan-1111", now=t0) is None
    assert repo.cancel_ocr_scan(s2.session_id, "scan-1111", now=t0) is False

    # Viewing scan does NOT extend TTL
    expires_before_view = scan1["expires_at"]
    viewed = repo.get_ocr_scan(s1.session_id, "scan-1111", now=t0 + timedelta(minutes=10))
    assert viewed is not None and viewed["expires_at"] == expires_before_view

    # Duplicate scan supersedes scan 1 and scrubs scan 1 pending text
    scan2 = repo.create_ocr_scan(
        session_id=s1.session_id,
        scan_id="scan-2222",
        form_type=FormType.PENSION,
        language_code="te-IN",
        provider="demo-mock-ocr",
        is_demo=True,
        document_kind="passbook",
        candidates=[
            {
                "field_name": "district",
                "candidate_value": "వరంగల్",
                "source_snippet": "జిల్లా: వరంగల్",
                "confidence": 0.95,
            }
        ],
        now=t0 + timedelta(minutes=11),
    )
    assert scan2["status"] == "pending"
    old_scan1 = repo.get_ocr_scan(s1.session_id, "scan-1111", now=t0 + timedelta(minutes=11))
    assert old_scan1 is not None and old_scan1["status"] == "superseded"
    assert old_scan1["candidates"][0]["candidate_value"] == ""

    # Candidate expiration cannot exceed session expiration
    short_session_expiry = (t0 + timedelta(minutes=15)).isoformat()
    repo.set_expires_at(s2.session_id, short_session_expiry)
    scan_s2 = repo.create_ocr_scan(
        session_id=s2.session_id,
        scan_id="scan-3333",
        form_type=FormType.HOSPITAL,
        language_code="hi-IN",
        provider="demo-mock-ocr",
        is_demo=True,
        document_kind="opd_slip",
        candidates=[
            {
                "field_name": "age",
                "candidate_value": "62",
                "source_snippet": "उम्र: 62",
                "confidence": 0.9,
            }
        ],
        now=t0,
    )
    assert scan_s2["expires_at"] <= short_session_expiry

    # Expiration after TTL scrubs values & transitions status
    expired_view = repo.get_ocr_scan(s2.session_id, "scan-3333", now=t0 + timedelta(minutes=16))
    assert expired_view is not None and expired_view["status"] == "expired"
    assert expired_view["candidates"][0]["candidate_value"] == ""

    # Cancellation clears pending scan2
    assert repo.cancel_ocr_scan(s1.session_id, "scan-2222", now=t0 + timedelta(minutes=12)) is True
    cancelled = repo.get_ocr_scan(s1.session_id, "scan-2222", now=t0 + timedelta(minutes=12))
    assert cancelled is not None and cancelled["status"] == "cancelled"

    # Session deletion cascades and cleans up all OCR scans/candidates
    assert repo.delete_session(s1.session_id, pdf_dir) is True
    assert repo.get_ocr_scan(s1.session_id, "scan-2222") is None
    assert repo.get_ocr_scan(s1.session_id, "scan-1111") is None
    # Verify s2's expired session + OCR scan purges cleanly too
    purged = repo.purge_expired_sessions(pdf_dir, now=t0 + timedelta(minutes=20))
    assert purged == 1
    assert repo.get_ocr_scan(s2.session_id, "scan-3333") is None
