"""Pydantic schemas and enums for BoloForm sessions, forms, and voice endpoints."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ConversationState(str, Enum):
    WELCOME = "WELCOME"
    LANGUAGE_SELECTED = "LANGUAGE_SELECTED"
    FORM_SELECTED = "FORM_SELECTED"
    ASK_QUESTION = "ASK_QUESTION"
    LISTEN_TO_RESPONSE = "LISTEN_TO_RESPONSE"
    TRANSCRIBE = "TRANSCRIBE"
    EXTRACT_FIELD = "EXTRACT_FIELD"
    VALIDATE = "VALIDATE"
    CONFIRM = "CONFIRM"
    NEXT_QUESTION = "NEXT_QUESTION"
    REVIEW = "REVIEW"
    GENERATE_PDF = "GENERATE_PDF"
    COMPLETED = "COMPLETED"


class FieldStatus(str, Enum):
    EMPTY = "empty"
    PENDING = "pending"
    NEEDS_CONFIRMATION = "needs_confirmation"
    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"


class FormType(str, Enum):
    PENSION = "pension"
    HOSPITAL = "hospital"
    CUSTOM = "custom"


class CustomFormFieldSpec(BaseModel):
    """Schema describing one voice-collectible field parsed from an uploaded blank form."""

    name: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=320)
    field_kind: Literal["text", "number", "phone", "date", "address", "choice", "checkbox", "digit_cells"] = "text"
    required: bool = True
    options: list[str] = Field(default_factory=list)
    option_bboxes: dict[str, tuple[float, float, float, float]] = Field(default_factory=dict)
    bbox: tuple[float, float, float, float] | None = None
    page_num: int = Field(default=1, ge=1, le=20)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    needs_review: bool = False


class CustomFormSchema(BaseModel):
    """Dynamic form schema created by uploading any printed/blank civic or clinic form."""

    title: str = Field(min_length=1, max_length=140)
    description: str = Field(default="", max_length=400)
    fields: list[CustomFormFieldSpec] = Field(min_length=1, max_length=30)
    template_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{16,40}$")


class FormAnalyzeResponse(BaseModel):
    """Structured fields inferred from an uploaded blank paper form image or PDF."""

    title: str
    description: str = ""
    language_code: str
    provider: str
    is_demo: bool
    fields: list[CustomFormFieldSpec] = Field(default_factory=list)
    template_id: str | None = None
    advisory_filename_warning: str | None = None
    warnings: list[str] = Field(default_factory=list)


class FieldData(BaseModel):
    """Represents the extracted and validated state of a single form field."""

    field_name: str
    label: str
    value: Any = None
    raw_transcript: str | None = None
    source_span: tuple[int, int] | None = None
    source_text: str | None = None
    confidence: float = 0.0
    validation_passed: bool = False
    extraction_source: Literal["deterministic", "manual", "sarvam_llm", "ocr"] = "deterministic"
    status: FieldStatus = FieldStatus.EMPTY
    required: bool = True
    error_message: str | None = None
    warning_message: str | None = None
    is_user_reported_symptom: bool = False
    entered_by: Literal["citizen", "assisted_helper"] = "citizen"


class AssistanceMetadata(BaseModel):
    """Explicit consent-tracked assistance mode for family or community helpers."""

    assistance_mode: Literal["self", "assisted"] = "self"
    helper_name: str | None = Field(default=None, max_length=120)
    helper_role: str | None = Field(default=None, max_length=120)
    citizen_consent_confirmed: bool = False


class SessionAssistanceRequest(BaseModel):
    assistance_mode: Literal["self", "assisted"]
    helper_name: str | None = Field(default=None, max_length=120)
    helper_role: str | None = Field(default=None, max_length=120)
    citizen_consent_confirmed: bool = False


class SessionCreateRequest(BaseModel):
    language_code: str = "te-IN"
    form_type: FormType | None = None
    demo_mode: bool | None = None
    custom_schema: CustomFormSchema | None = None


class SessionLanguageRequest(BaseModel):
    language_code: str


class SessionFormSelectRequest(BaseModel):
    form_type: FormType
    custom_schema: CustomFormSchema | None = None


class UserTurnRequest(BaseModel):
    transcript: str = Field(default="", max_length=2000)
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    target_field: str | None = None
    input_source: Literal["voice", "manual", "demo_sample", "browser_speech"] = "voice"
    is_demo: bool = False
    detected_language_code: str | None = None


class FieldUpdateRequest(BaseModel):
    value: Any
    raw_transcript: str | None = None
    confirm: bool = True


class GeneratePdfRequest(BaseModel):
    user_confirmed: bool = False


class SessionResponse(BaseModel):
    session_id: str
    state: ConversationState
    language_code: str
    form_type: FormType | None = None
    current_field: str | None = None
    pending_confirmation_field: str | None = None
    assistant_message: str
    fields: dict[str, FieldData] = Field(default_factory=dict)
    progress_percent: int = 0
    completed_count: int = 0
    total_required: int = 0
    missing_fields: list[str] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)
    is_ready_for_pdf: bool = False
    is_demo: bool = True
    pdf_filename: str | None = None
    custom_schema: CustomFormSchema | None = None
    multi_filled_fields: list[str] = Field(default_factory=list)
    language_switched_from: str | None = None
    recommended_action: Literal["none", "open_camera"] = "none"
    assistance: AssistanceMetadata = Field(default_factory=AssistanceMetadata)
    error_hint: str | None = None
    created_at: str
    updated_at: str
    expires_at: str | None = None


class SessionCreateResponse(SessionResponse):
    """Returned once on session creation; includes the bearer access token."""

    access_token: str


class SessionDeleteResponse(BaseModel):
    deleted: bool
    session_id: str
    message: str


class VoiceSynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language_code: str = "te-IN"
    pace: float = Field(default=1.0, ge=0.5, le=2.0)
    use_demo: bool | None = None


class VoiceSynthesisResponse(BaseModel):
    audio_base64: str | None = None
    audio_mime_type: str = "audio/wav"
    provider: str
    is_demo: bool
    fallback_to_text: bool = False
    message: str | None = None


class VoiceTranscribeResponse(BaseModel):
    transcript: str
    language_code: str
    confidence: float
    provider: str
    is_demo: bool
    low_confidence: bool = False
    warning: str | None = None
    detected_language_code: str | None = None
    language_probability: float | None = None


class ServiceDiscoverRequest(BaseModel):
    language_code: str = "te-IN"
    transcript: str = Field(default="", max_length=2000)
    demo_mode: bool | None = None
    session_id: str | None = None


class SuggestedService(BaseModel):
    service_id: FormType
    title: str
    description: str


class ServiceDiscoverResponse(BaseModel):
    detected_service: FormType | None = None
    confidence: float = 0.0
    assistant_message: str
    requires_confirmation: bool = False
    supported: bool = False
    status: Literal["matched", "ambiguous", "unsupported", "empty"]
    language_code: str
    is_demo: bool = True
    classification_source: Literal["deterministic", "demo_deterministic", "ai_adapter"]
    preserved_transcript: str = ""
    available_services: list[SuggestedService] = Field(default_factory=list)
    workflow_tips: list[str] = Field(default_factory=list)
    custom_schema: CustomFormSchema | None = None


class DocumentHighlightView(BaseModel):
    """Non-form or reference line highlighted on the scanned document with voice guidance."""

    highlight_id: str
    label: str
    text_snippet: str
    bbox: tuple[float, float, float, float] | None = None
    region_hint: str | None = None
    voice_explanation: str = ""


class DocumentCandidateView(BaseModel):
    candidate_id: str
    field_name: str
    field_label: str
    candidate_value: str
    source_snippet: str
    confidence: float
    validation_passed: bool
    validation_error: str | None = None
    existing_status: FieldStatus
    existing_value: Any = None
    existing_confirmed_conflict: bool = False
    bbox: tuple[float, float, float, float] | None = None
    region_hint: str | None = None
    voice_explanation: str = ""


class DocumentScanResponse(BaseModel):
    scan_id: str
    session_id: str
    form_type: FormType
    language_code: str
    provider: str
    is_demo: bool
    document_kind: str
    raw_document_retained: bool = False
    advisory_filename_warning: str | None = None
    expires_at: str
    candidates: list[DocumentCandidateView] = Field(default_factory=list)
    unmapped_highlights: list[DocumentHighlightView] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DocumentCandidateDecision(BaseModel):
    candidate_id: str
    action: Literal["confirm", "correct", "reject"]
    corrected_value: str | None = Field(default=None, max_length=1000)
    overwrite_existing: bool = False


class DocumentConfirmRequest(BaseModel):
    scan_id: str
    decisions: list[DocumentCandidateDecision] = Field(default_factory=list)


class DocumentCancelResponse(BaseModel):
    cancelled: bool
    scan_id: str
    session_id: str
    message: str
