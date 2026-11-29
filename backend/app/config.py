"""Application configuration, Sarvam settings, and multilingual capability registry."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LanguageCapability(BaseModel):
    """Defines separate verification gates and capability state per language."""

    code: str
    name: str
    native_name: str
    stt_code: str | None = None
    tts_code: str | None = None
    stt_supported: bool = False
    tts_supported: bool = False
    prompts_ready: bool = False
    number_extraction_ready: bool = False
    field_extraction_ready: bool = False
    confirmation_phrases_ready: bool = False
    e2e_verified: bool = False
    verified: bool = False
    engineering_verified: bool = False
    native_speaker_verified: bool = False
    supports_code_mix: bool = False
    capability_state: Literal["verified", "experimental", "planned"] = "planned"
    status: Literal["active", "planned"] = "planned"

    @property
    def all_gates_passed(self) -> bool:
        return all(
            [
                self.stt_supported,
                self.tts_supported,
                self.prompts_ready,
                self.number_extraction_ready,
                self.field_extraction_ready,
                self.confirmation_phrases_ready,
                self.e2e_verified,
            ]
        )


LANGUAGE_REGISTRY: dict[str, LanguageCapability] = {
    "te-IN": LanguageCapability(
        code="te-IN",
        name="Telugu",
        native_name="తెలుగు",
        stt_code="te-IN",
        tts_code="te-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="verified",
        status="active",
    ),
    "hi-IN": LanguageCapability(
        code="hi-IN",
        name="Hindi",
        native_name="हिन्दी",
        stt_code="hi-IN",
        tts_code="hi-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="verified",
        status="active",
    ),
    "en-IN": LanguageCapability(
        code="en-IN",
        name="English",
        native_name="English",
        stt_code="en-IN",
        tts_code="en-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="verified",
        status="active",
    ),
    # Expansion regional languages with localized UI, prompts, extraction, discovery & OCR
    "ta-IN": LanguageCapability(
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
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "kn-IN": LanguageCapability(
        code="kn-IN",
        name="Kannada",
        native_name="ಕನ್ನಡ",
        stt_code="kn-IN",
        tts_code="kn-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "ml-IN": LanguageCapability(
        code="ml-IN",
        name="Malayalam",
        native_name="മലയാളം",
        stt_code="ml-IN",
        tts_code="ml-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "bn-IN": LanguageCapability(
        code="bn-IN",
        name="Bengali",
        native_name="বাংলা",
        stt_code="bn-IN",
        tts_code="bn-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "mr-IN": LanguageCapability(
        code="mr-IN",
        name="Marathi",
        native_name="मराठी",
        stt_code="mr-IN",
        tts_code="mr-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "gu-IN": LanguageCapability(
        code="gu-IN",
        name="Gujarati",
        native_name="ગુજરાતી",
        stt_code="gu-IN",
        tts_code="gu-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "pa-IN": LanguageCapability(
        code="pa-IN",
        name="Punjabi",
        native_name="ਪੰਜਾਬੀ",
        stt_code="pa-IN",
        tts_code="pa-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
    "or-IN": LanguageCapability(
        code="or-IN",
        name="Odia",
        native_name="ଓଡ଼ିଆ",
        stt_code="or-IN",
        tts_code="od-IN",
        stt_supported=True,
        tts_supported=True,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=False,
        capability_state="experimental",
        status="active",
    ),
    # Assamese & Urdu: STT supported by Saaras v4; Bulbul TTS unsupported (text/browser voice fallback)
    "as-IN": LanguageCapability(
        code="as-IN",
        name="Assamese",
        native_name="অসমীয়া",
        stt_code="as-IN",
        tts_code=None,
        stt_supported=True,
        tts_supported=False,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=False,
        capability_state="experimental",
        status="active",
    ),
    "ur-IN": LanguageCapability(
        code="ur-IN",
        name="Urdu",
        native_name="اردو",
        stt_code="ur-IN",
        tts_code=None,
        stt_supported=True,
        tts_supported=False,
        prompts_ready=True,
        number_extraction_ready=True,
        field_extraction_ready=True,
        confirmation_phrases_ready=True,
        e2e_verified=True,
        verified=True,
        engineering_verified=True,
        native_speaker_verified=False,
        supports_code_mix=True,
        capability_state="experimental",
        status="active",
    ),
}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    app_name: str = "BoloForm API"
    app_env: str = "development"
    app_demo_mode: bool = False
    database_path: str = "./data/boloform.db"
    pdf_output_dir: str = "./data/pdfs"

    sarvam_api_key: str = Field(default="")
    sarvam_stt_url: str = "https://api.sarvam.ai/speech-to-text"
    sarvam_tts_url: str = "https://api.sarvam.ai/text-to-speech"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str = "transcribe"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_tts_speaker: str = ""
    sarvam_timeout_seconds: float = 20.0

    wispr_api_key: str = Field(default="")
    wispr_client_token: str = Field(default="")
    wispr_api_url: str = "https://platform-api.wisprflow.ai/api/v1/dash/api"
    wispr_ws_url: str = "wss://platform-api.wisprflow.ai/api/v1/dash/ws"
    wispr_transport: Literal["auto", "websocket", "rest"] = "auto"
    voice_stt_provider: Literal["auto", "sarvam", "wispr"] = "auto"

    # Phase 3: Document upload and temporary OCR candidate limits
    max_document_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    max_multipart_request_bytes: int = Field(default=11 * 1024 * 1024, gt=0)
    max_pdf_pages: int = Field(default=5, gt=0)
    max_image_pixels: int = Field(default=25_000_000, gt=0)
    max_image_dimension: int = Field(default=10000, gt=0)
    ocr_candidate_ttl_minutes: float = Field(default=30.0, gt=0.0)
    sarvam_doc_ai_url: str = ""
    sarvam_doc_ai_timeout_seconds: float = 25.0

    session_retention_hours: float = Field(default=24.0, gt=0.0)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=(".env", str(Path(__file__).resolve().parents[2] / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_cors_origins(self) -> list[str]:
        """Validate and return explicit CORS origins; never allow wildcard '*'."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if any(o == "*" for o in origins):
            raise ValueError(
                "Wildcard '*' is not allowed in CORS_ORIGINS. Specify explicit origins instead."
            )
        if not origins:
            if self.app_env.lower() == "production":
                raise ValueError(
                    "CORS_ORIGINS must be explicitly configured when APP_ENV=production."
                )
            return [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:5173",
            ]
        return origins

    @property
    def has_sarvam_key(self) -> bool:
        return bool(self.sarvam_api_key and self.sarvam_api_key.strip())

    @property
    def has_wispr_key(self) -> bool:
        return bool(
            (self.wispr_api_key and self.wispr_api_key.strip())
            or (self.wispr_client_token and self.wispr_client_token.strip())
        )

    @property
    def effective_demo_mode(self) -> bool:
        if self.app_demo_mode:
            return True
        if self.voice_stt_provider == "wispr":
            return not self.has_wispr_key
        return not (self.has_sarvam_key or self.has_wispr_key)

    def ensure_directories(self) -> None:
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.pdf_output_dir).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings


def _is_language_enabled(lang: LanguageCapability | None) -> bool:
    if not lang or not lang.verified or lang.status != "active":
        return False
    if lang.all_gates_passed:
        return True
    # Experimental STT-only languages (as-IN, ur-IN) lack Sarvam Bulbul TTS so fall back cleanly to text/browser voice.
    return bool(
        lang.capability_state == "experimental"
        and lang.stt_supported
        and lang.prompts_ready
        and lang.number_extraction_ready
        and lang.field_extraction_ready
        and lang.confirmation_phrases_ready
        and lang.e2e_verified
    )


def get_active_languages() -> list[LanguageCapability]:
    """Return active verified and enabled experimental languages."""
    return [lang for lang in LANGUAGE_REGISTRY.values() if _is_language_enabled(lang)]


def get_all_languages() -> list[LanguageCapability]:
    """Return all 13 configured Indian languages with gate and state flags."""
    return list(LANGUAGE_REGISTRY.values())


def is_language_fully_supported(code: str) -> bool:
    return _is_language_enabled(LANGUAGE_REGISTRY.get(code))
