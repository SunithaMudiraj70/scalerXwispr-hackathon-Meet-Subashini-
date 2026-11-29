"""Upload validation, safe Pillow/pypdf inspection, handle cleanup, and request guards."""

from __future__ import annotations

import io
import os
import re
import warnings
import zipfile
from dataclasses import dataclass
from typing import Awaitable, Callable

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.documents.base import (
    DocumentResourceLimitError,
    DocumentTooLargeError,
    UnsupportedDocumentError,
)
from app.security_guard import is_sensitive_credential_filename

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

ALLOWED_DOCUMENT_MIMES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/jpg",  # Normalized to image/jpeg when checking
        "image/png",
        "image/webp",
        "application/pdf",
        DOCX_MIME,
    }
)

MIME_TO_EXTENSIONS: dict[str, frozenset[str]] = {
    "image/jpeg": frozenset({".jpg", ".jpeg"}),
    "image/png": frozenset({".png"}),
    "image/webp": frozenset({".webp"}),
    "application/pdf": frozenset({".pdf"}),
    DOCX_MIME: frozenset({".docx"}),
}

_PDF_ACTIVE_CONTENT_KEYS: frozenset[str] = frozenset(
    {
        "/JS",
        "/JavaScript",
        "/OpenAction",
        "/AA",
        "/Launch",
        "/RichMedia",
        "/EmbeddedFiles",
        "/GoToR",
        "/SubmitForm",
    }
)

_PDF_ACTIVE_BYTE_TOKENS: tuple[bytes, ...] = (
    b"/JavaScript",
    b"/JS",
    b"/OpenAction",
    b"/Launch",
    b"/RichMedia",
)


@dataclass(frozen=True)
class ValidatedDocument:
    """Validated upload metadata and bytes prior to OCR extraction."""

    content_type: str
    extension: str
    document_bytes: bytes
    byte_size: int
    is_pdf: bool
    width: int | None = None
    height: int | None = None
    page_count: int | None = None
    advisory_filename_warning: str | None = None
    content_identified_by_filename_only: bool = False


def check_advisory_filename(filename: str | None) -> str | None:
    """Return an advisory warning ONLY if the filename names sensitive credentials (PIN/CVV/OTP/password)."""
    if not filename:
        return None
    base = os.path.basename(filename)
    if is_sensitive_credential_filename(base):
        return (
            "Advisory filename warning: This filename suggests sensitive banking/login credentials "
            "(Debit/ATM PIN, CVV, OTP, or Password). Never upload PINs or passwords."
        )
    return None


def _detect_magic_mime(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    info = zf.getinfo("word/document.xml")
                    if info.file_size <= 15 * 1024 * 1024:
                        return DOCX_MIME
        except zipfile.BadZipFile:
            return None
    return None


def _normalize_declared_mime(content_type: str | None) -> str:
    base = (content_type or "").split(";")[0].strip().lower()
    if base == "image/jpg":
        return "image/jpeg"
    return base


def _inspect_image_safely(
    data: bytes,
    *,
    expected_format: str,
    max_pixels: int,
    max_dimension: int,
) -> tuple[int, int]:
    prior_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                if (img.format or "").upper() != expected_format:
                    raise UnsupportedDocumentError(
                        "Uploaded image format does not match expected image structure."
                    )
                width, height = img.size
                if width <= 0 or height <= 0:
                    raise DocumentResourceLimitError("Uploaded image has invalid dimensions.")
                if width > max_dimension or height > max_dimension or (width * height) > max_pixels:
                    raise DocumentResourceLimitError(
                        f"Image resolution ({width}x{height}) exceeds the safety limit of "
                        f"{max_pixels:,} pixels."
                    )
                img.verify()

            # Re-open and decode pixel stream to catch truncated/corrupt payloads verify() misses.
            with Image.open(io.BytesIO(data)) as img_decode:
                img_decode.load()
                return width, height
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise DocumentResourceLimitError(
            "Image resolution exceeds safe pixel decoding limits."
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        if isinstance(exc, (UnsupportedDocumentError, DocumentResourceLimitError)):
            raise
        raise DocumentResourceLimitError(
            "Uploaded image appears corrupted or unreadable."
        ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prior_limit


def _scan_pdf_obj_for_active_keys(obj: object, visited: set[int], depth: int = 0) -> str | None:
    if depth > 12 or obj is None:
        return None
    obj_id = id(obj)
    if obj_id in visited:
        return None
    visited.add(obj_id)

    try:
        resolved = obj.get_object() if hasattr(obj, "get_object") else obj
    except Exception:
        return None

    if isinstance(resolved, dict):
        for key, val in resolved.items():
            key_str = str(key)
            if key_str in _PDF_ACTIVE_CONTENT_KEYS:
                return key_str
            hit = _scan_pdf_obj_for_active_keys(val, visited, depth + 1)
            if hit:
                return hit
    elif isinstance(resolved, list):
        for item in resolved[:100]:
            hit = _scan_pdf_obj_for_active_keys(item, visited, depth + 1)
            if hit:
                return hit
    return None


def _inspect_pdf_safely(data: bytes, *, max_pages: int) -> int:
    for token in _PDF_ACTIVE_BYTE_TOKENS:
        if token in data:
            raise DocumentResourceLimitError(
                "Uploaded PDF contains unsupported active scripting or launch indicators."
            )

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except PdfReadError as exc:
        raise DocumentResourceLimitError("Uploaded PDF is malformed or unreadable.") from exc
    except Exception as exc:
        raise DocumentResourceLimitError("Uploaded PDF could not be safely inspected.") from exc

    if reader.is_encrypted:
        raise DocumentResourceLimitError(
            "Encrypted or password-protected PDFs are not supported."
        )

    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise DocumentResourceLimitError("Unable to read PDF page structure.") from exc

    if page_count <= 0:
        raise DocumentResourceLimitError("Uploaded PDF contains no readable pages.")
    if page_count > max_pages:
        raise DocumentResourceLimitError(
            f"PDF has {page_count} pages, exceeding the maximum allowed limit of {max_pages} pages."
        )

    visited: set[int] = set()
    root_hit = _scan_pdf_obj_for_active_keys(reader.trailer.get("/Root"), visited)
    if root_hit:
        raise DocumentResourceLimitError(
            "Uploaded PDF contains unsupported active-content or embedded-file structures."
        )
    for page in reader.pages:
        page_hit = _scan_pdf_obj_for_active_keys(page, visited)
        if page_hit:
            raise DocumentResourceLimitError(
                "Uploaded PDF page contains unsupported active-content structures."
            )

    return page_count


def validate_document_bytes(
    data: bytes,
    *,
    filename: str | None = None,
    content_type: str | None = None,
    max_bytes: int = 10 * 1024 * 1024,
    max_pdf_pages: int = 5,
    max_image_pixels: int = 25_000_000,
    max_image_dimension: int = 10000,
) -> ValidatedDocument:
    """Validate uploaded bytes strictly using size, MIME, extension, magic bytes, and structure."""
    if not data:
        raise UnsupportedDocumentError("Uploaded document is empty.")
    if len(data) > max_bytes:
        raise DocumentTooLargeError(
            f"Document size exceeds the maximum allowed limit of {max_bytes // (1024 * 1024)} MB."
        )

    actual_mime = _detect_magic_mime(data)
    if actual_mime is None:
        raise UnsupportedDocumentError(
            "Unsupported or unrecognized file format. Upload a JPEG, PNG, WebP image, or PDF."
        )

    declared_mime = _normalize_declared_mime(content_type)
    if declared_mime and declared_mime != "application/octet-stream":
        if declared_mime not in ALLOWED_DOCUMENT_MIMES or declared_mime != actual_mime:
            raise UnsupportedDocumentError(
                "Declared MIME type does not match the actual uploaded file content."
            )

    clean_name = os.path.basename(filename or "")
    ext = ""
    if "." in clean_name:
        ext = "." + clean_name.rsplit(".", 1)[-1].strip().lower()
    allowed_exts = MIME_TO_EXTENSIONS[actual_mime]
    if ext and ext not in allowed_exts:
        raise UnsupportedDocumentError(
            f"File extension '{ext}' does not match detected content type '{actual_mime}'."
        )

    advisory_warning = check_advisory_filename(clean_name)

    if actual_mime == "application/pdf":
        page_count = _inspect_pdf_safely(data, max_pages=max_pdf_pages)
        return ValidatedDocument(
            content_type=actual_mime,
            extension=ext or ".pdf",
            document_bytes=data,
            byte_size=len(data),
            is_pdf=True,
            page_count=page_count,
            advisory_filename_warning=advisory_warning,
            content_identified_by_filename_only=False,
        )

    if actual_mime == DOCX_MIME:
        return ValidatedDocument(
            content_type=actual_mime,
            extension=ext or ".docx",
            document_bytes=data,
            byte_size=len(data),
            is_pdf=False,
            page_count=1,
            advisory_filename_warning=advisory_warning,
            content_identified_by_filename_only=False,
        )

    pil_expected = {
        "image/jpeg": "JPEG",
        "image/png": "PNG",
        "image/webp": "WEBP",
    }[actual_mime]
    width, height = _inspect_image_safely(
        data,
        expected_format=pil_expected,
        max_pixels=max_image_pixels,
        max_dimension=max_image_dimension,
    )
    default_ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[actual_mime]
    return ValidatedDocument(
        content_type=actual_mime,
        extension=ext or default_ext,
        document_bytes=data,
        byte_size=len(data),
        is_pdf=False,
        width=width,
        height=height,
        advisory_filename_warning=advisory_warning,
        content_identified_by_filename_only=False,
    )


async def read_and_validate_upload(
    upload_file: UploadFile,
    *,
    max_bytes: int = 10 * 1024 * 1024,
    max_pdf_pages: int = 5,
    max_image_pixels: int = 25_000_000,
    max_image_dimension: int = 10000,
    chunk_size: int = 64 * 1024,
) -> ValidatedDocument:
    """Stream an UploadFile into memory up to max_bytes and always close its underlying handle."""
    buffer = bytearray()
    try:
        while True:
            chunk = await upload_file.read(chunk_size)
            if not chunk:
                break
            buffer.extend(chunk)
            if len(buffer) > max_bytes:
                raise DocumentTooLargeError(
                    f"Document exceeds maximum upload limit of {max_bytes // (1024 * 1024)} MB."
                )
        return validate_document_bytes(
            bytes(buffer),
            filename=upload_file.filename,
            content_type=upload_file.content_type,
            max_bytes=max_bytes,
            max_pdf_pages=max_pdf_pages,
            max_image_pixels=max_image_pixels,
            max_image_dimension=max_image_dimension,
        )
    finally:
        await upload_file.close()


class RequestSizeLimitMiddleware:
    """ASGI guard rejecting oversized document requests prior to Starlette multipart spooling."""

    def __init__(
        self,
        app: Callable,
        *,
        max_request_bytes: int = 11 * 1024 * 1024,
        protected_suffix: str = "/documents/scan",
    ) -> None:
        self.app = app
        self.max_request_bytes = max_request_bytes
        self.protected_suffix = protected_suffix

    async def __call__(
        self,
        scope: dict,
        receive: Callable[[], Awaitable[dict]],
        send: Callable[[dict], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http" or not (scope.get("path") or "").endswith(self.protected_suffix):
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        content_length_raw = headers.get(b"content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.decode("ascii"))
            except ValueError:
                await self._send_413(send)
                return
            if content_length > self.max_request_bytes:
                await self._send_413(send)
                return

        seen_bytes = 0

        async def guarded_receive() -> dict:
            nonlocal seen_bytes
            message = await receive()
            if message.get("type") == "http.request":
                seen_bytes += len(message.get("body", b""))
                if seen_bytes > self.max_request_bytes:
                    raise DocumentTooLargeError("Request payload exceeds maximum multipart upload limit.")
            return message

        try:
            await self.app(scope, guarded_receive, send)
        except DocumentTooLargeError:
            await self._send_413(send)

    async def _send_413(self, send: Callable[[dict], Awaitable[None]]) -> None:
        body = b'{"detail":"Uploaded document request exceeds maximum allowed size."}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
