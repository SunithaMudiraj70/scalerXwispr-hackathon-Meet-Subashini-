"""Factory and status inspection for live Sarvam vs Demo OCR providers."""

from __future__ import annotations

from app.config import Settings
from app.documents.base import DocumentOCRProvider
from app.documents.mock_ocr import MockDocumentOCRProvider
from app.documents.sarvam_ocr import SarvamDocumentOCRProvider


class DocumentProviderRegistry:
    """Selects live Sarvam Document AI or Demo mock OCR cleanly based on settings."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mock_ocr = MockDocumentOCRProvider()
        self.sarvam_ocr = SarvamDocumentOCRProvider(
            api_key=settings.sarvam_api_key,
            endpoint_url=settings.sarvam_doc_ai_url or "https://api.sarvam.ai/doc-ai/v1/job/extract",
            timeout_seconds=settings.sarvam_doc_ai_timeout_seconds,
        )

    def get_ocr(self, *, force_live: bool | None = None) -> DocumentOCRProvider:
        if force_live is True:
            return self.sarvam_ocr
        if force_live is False or self.settings.effective_demo_mode:
            return self.mock_ocr
        return self.sarvam_ocr

    def status(self) -> dict:
        live_ready = self.settings.has_sarvam_key and not self.settings.app_demo_mode
        return {
            "mode": "live_sarvam" if live_ready else "demo",
            "provider": self.sarvam_ocr.provider_name if live_ready else self.mock_ocr.provider_name,
        }
