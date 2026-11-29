"""Provider-agnostic OCR contracts and typed errors for assisted form filling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.models import CustomFormSchema, FormType


class DocumentError(Exception):
    """Base error for document validation and OCR operations."""


class UnsupportedDocumentError(DocumentError):
    """Raised when uploaded file type, MIME, extension, or magic bytes are unsupported."""


class DocumentTooLargeError(DocumentError):
    """Raised when document size exceeds configured byte limits."""


class DocumentResourceLimitError(DocumentError):
    """Raised on corrupt images, pixel bombs, encrypted PDFs, active PDF content, or >page limit."""


class DocumentProviderError(DocumentError):
    """Raised when an OCR provider fails or times out."""


class MissingDocumentAPIKeyError(DocumentProviderError):
    """Raised when live OCR is requested without configured backend API credentials."""


@dataclass(frozen=True)
class OCRInput:
    """Validated ephemeral document payload passed to an OCR provider."""

    document_bytes: bytes
    filename: str
    content_type: str
    language_code: str
    form_type: FormType
    demo_sample_id: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    custom_schema: CustomFormSchema | None = None


@dataclass(frozen=True)
class OCRBlock:
    """Single detected text region with optional normalized bounding box [x, y, w, h]."""

    text: str
    confidence: float = 0.0
    bbox: tuple[float, float, float, float] | None = None
    page: int = 1
    layout_tag: str = ""


@dataclass(frozen=True)
class OCRExtractedCandidate:
    """Minimized field candidate containing only data needed for form verification."""

    field_name: str
    candidate_value: str
    source_snippet: str
    confidence: float
    bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class OCRResult:
    """Structured OCR output constrained strictly to minimized form candidates."""

    provider: str
    is_demo: bool
    language_code: str
    document_kind: str
    candidates: tuple[OCRExtractedCandidate, ...]
    blocks: tuple[OCRBlock, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)


class DocumentOCRProvider(ABC):
    """Abstraction allowing Demo mock OCR or live cloud/local OCR adapters."""

    provider_name: str = "unknown"
    is_demo: bool = True

    @abstractmethod
    async def extract(self, doc: OCRInput) -> OCRResult:
        """Extract minimized form candidates from a validated document."""
