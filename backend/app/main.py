"""FastAPI application entrypoint and REST routes for Subashini."""

from __future__ import annotations

from datetime import datetime, timezone
import io
from pathlib import Path
import uuid

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.config import (
    Settings,
    get_active_languages,
    get_all_languages,
    get_settings,
    is_language_fully_supported,
)
from app.conversation.engine import ConversationEngine, OCRConflictError, OCRExpiredError
from app.database import SessionCleanupError, SessionRepository, verify_session_token
from app.documents.base import (
    DocumentProviderError,
    DocumentResourceLimitError,
    DocumentTooLargeError,
    MissingDocumentAPIKeyError,
    OCRInput,
    UnsupportedDocumentError,
)
from app.documents.form_analyzer import BlankFormAnalyzer
from app.documents.mapper import DocumentFieldMapper
from app.documents.registry import DocumentProviderRegistry
from app.documents.validators import RequestSizeLimitMiddleware, read_and_validate_upload
from app.forms.definitions import serialize_form_catalog
from app.forms.pdf_generator import generate_form_pdf
from app.models import (
    DocumentCancelResponse,
    DocumentCandidateView,
    DocumentConfirmRequest,
    DocumentHighlightView,
    DocumentScanResponse,
    FieldStatus,
    FieldUpdateRequest,
    FormAnalyzeResponse,
    GeneratePdfRequest,
    ServiceDiscoverRequest,
    ServiceDiscoverResponse,
    SessionAssistanceRequest,
    SessionCreateRequest,
    SessionCreateResponse,
    SessionDeleteResponse,
    SessionFormSelectRequest,
    SessionLanguageRequest,
    SessionResponse,
    UserTurnRequest,
    VoiceSynthesisRequest,
    VoiceSynthesisResponse,
    VoiceTranscribeResponse,
)
from app.services.discovery import ServiceDiscoveryEngine, serialize_discovery_examples
from app.services.presets import list_guided_workflows
from app.voice.base import (
    AudioInput,
    MissingAPIKeyError,
    SynthesisRequest,
    UnsupportedAudioFormatError,
    UnsupportedLanguageError,
    VoiceProviderError,
)
from app.voice.registry import VoiceProviderRegistry


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    settings.ensure_directories()

    repo = SessionRepository(
        settings.database_path,
        retention_hours=settings.session_retention_hours,
        ocr_candidate_ttl_minutes=settings.ocr_candidate_ttl_minutes,
    )
    repo.purge_expired_sessions(settings.pdf_output_dir)
    repo.purge_expired_ocr_scans()
    engine = ConversationEngine(repo)
    voice_registry = VoiceProviderRegistry(settings)
    document_registry = DocumentProviderRegistry(settings)
    document_mapper = DocumentFieldMapper()
    discovery_engine = ServiceDiscoveryEngine()

    app = FastAPI(
        title="Subashini API",
        description="Multilingual voice-first form-filling backend powered by FastAPI and Sarvam AI.",
        version="0.1.0",
    )

    cors_origins = settings.get_cors_origins()
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_request_bytes=settings.max_multipart_request_bytes,
        protected_suffix="/documents/scan",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # Store singletons on app.state for easy testing & dependency injection
    app.state.settings = settings
    app.state.repo = repo
    app.state.engine = engine
    app.state.voice_registry = voice_registry
    app.state.document_registry = document_registry
    app.state.document_mapper = document_mapper
    app.state.discovery_engine = discovery_engine

    def require_session_access(
        session_id: str,
        authorization: str | None = Header(default=None),
    ) -> dict:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Session authorization required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = authorization[len("Bearer "):].strip()
        if not token:
            raise HTTPException(
                status_code=401,
                detail="Session authorization required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        repo.purge_expired_sessions(settings.pdf_output_dir)
        row = repo.get_session(session_id)
        # Return identical 401 whether missing, expired, or wrong token to avoid session enumeration.
        if not row or not verify_session_token(token, row.get("access_token_hash") or ""):
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired session authorization.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        expires_at = row.get("expires_at")
        if expires_at and expires_at <= datetime.now(timezone.utc).isoformat():
            repo.purge_expired_sessions(settings.pdf_output_dir)
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired session authorization.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return row

    @app.get("/api/health")
    def health_check() -> dict:
        return {
            "status": "ok",
            "service": "boloform-backend",
            "voice": voice_registry.status(),
            "active_languages": [l.code for l in get_active_languages()],
        }

    @app.get("/api/languages")
    def list_languages() -> dict:
        return {
            "active": [l.model_dump() for l in get_active_languages()],
            "all": [l.model_dump() for l in get_all_languages()],
        }

    @app.get("/api/forms")
    def list_forms() -> dict:
        return {"forms": serialize_form_catalog()}

    @app.post("/api/forms/analyze", response_model=FormAnalyzeResponse)
    async def analyze_blank_form(
        file: UploadFile = File(...),
        language_code: str = Form("en-IN"),
        use_demo: str | None = Form(None),
    ) -> FormAnalyzeResponse:
        if not is_language_fully_supported(language_code):
            raise HTTPException(status_code=400, detail=f"Unsupported language '{language_code}'.")

        try:
            validated = await read_and_validate_upload(
                file,
                max_bytes=settings.max_document_bytes,
                max_pdf_pages=settings.max_pdf_pages,
                max_image_pixels=settings.max_image_pixels,
                max_image_dimension=settings.max_image_dimension,
            )
        except DocumentTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except UnsupportedDocumentError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentResourceLimitError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        force_live: bool | None = None
        if use_demo is not None:
            force_live = use_demo.lower() not in ("true", "1", "yes")

        analyzer = BlankFormAnalyzer(
            sarvam_api_key=settings.sarvam_api_key,
            sarvam_endpoint_url=settings.sarvam_doc_ai_url or "https://api.sarvam.ai/doc-ai/v1/job/extract",
            default_demo_mode=settings.effective_demo_mode,
            template_storage_dir=str(Path(settings.pdf_output_dir) / "_templates"),
        )
        try:
            return await analyzer.analyze(
                validated=validated,
                filename=file.filename or f"custom_form{validated.extension}",
                language_code=language_code,
                force_live=force_live,
            )
        except MissingDocumentAPIKeyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except UnsupportedDocumentError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/services/examples")
    def list_discovery_examples() -> dict:
        return {"examples": serialize_discovery_examples()}

    @app.get("/api/services/workflows")
    def list_active_service_workflows(language_code: str = "en-IN") -> dict:
        workflows = []
        for wf in list_guided_workflows(language_code):
            item = dict(wf)
            item["custom_schema"] = wf["custom_schema"].model_dump(mode="json")
            workflows.append(item)
        return {"workflows": workflows}

    @app.post("/api/services/discover", response_model=ServiceDiscoverResponse)
    def discover_service(
        payload: ServiceDiscoverRequest,
        authorization: str | None = Header(default=None),
    ) -> ServiceDiscoverResponse:
        if payload.session_id is not None:
            require_session_access(payload.session_id, authorization)

        if not is_language_fully_supported(payload.language_code):
            available = [
                {"code": l.code, "name": l.name, "native_name": l.native_name}
                for l in get_active_languages()
            ]
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "unsupported_language",
                    "message": (
                        f"Language '{payload.language_code}' is not yet verified for service discovery."
                    ),
                    "available_languages": available,
                },
            )

        demo_flag = settings.effective_demo_mode if payload.demo_mode is None else payload.demo_mode
        return discovery_engine.discover(
            transcript=payload.transcript,
            language_code=payload.language_code,
            is_demo=demo_flag,
        )

    @app.post("/api/sessions", response_model=SessionCreateResponse)
    def create_session(payload: SessionCreateRequest) -> SessionCreateResponse:
        repo.purge_expired_sessions(settings.pdf_output_dir)
        if not is_language_fully_supported(payload.language_code):
            available = [
                {"code": l.code, "name": l.name, "native_name": l.native_name}
                for l in get_active_languages()
            ]
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "unsupported_language",
                    "message": (
                        f"Language '{payload.language_code}' is not yet verified for full voice form-filling."
                    ),
                    "available_languages": available,
                },
            )
        demo_flag = settings.effective_demo_mode if payload.demo_mode is None else payload.demo_mode
        try:
            return engine.create_session(
                language_code=payload.language_code,
                form_type=payload.form_type,
                is_demo=demo_flag,
                custom_schema=payload.custom_schema,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/sessions/{session_id}", response_model=SessionResponse)
    def get_session(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        return engine.get_session(session_id)

    @app.delete("/api/sessions/{session_id}", response_model=SessionDeleteResponse)
    def delete_session(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> SessionDeleteResponse:
        try:
            repo.delete_session(session_id, settings.pdf_output_dir)
        except SessionCleanupError as exc:
            raise HTTPException(
                status_code=500,
                detail="Failed to delete all session data cleanly. Please retry.",
            ) from exc
        return SessionDeleteResponse(
            deleted=True,
            session_id=session_id,
            message="Session data and generated files permanently deleted.",
        )

    @app.post("/api/sessions/{session_id}/language", response_model=SessionResponse)
    def select_language(
        session_id: str,
        payload: SessionLanguageRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.select_language(session_id, payload.language_code)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/sessions/{session_id}/assistance", response_model=SessionResponse)
    def set_assistance_mode(
        session_id: str,
        payload: SessionAssistanceRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.set_assistance_mode(
                session_id,
                assistance_mode=payload.assistance_mode,
                helper_name=payload.helper_name,
                helper_role=payload.helper_role,
                citizen_consent_confirmed=payload.citizen_consent_confirmed,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/sessions/{session_id}/form", response_model=SessionResponse)
    def select_form(
        session_id: str,
        payload: SessionFormSelectRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.select_form(session_id, payload.form_type, custom_schema=payload.custom_schema)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/sessions/{session_id}/confirm-pending", response_model=SessionResponse)
    def confirm_pending_fields(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.confirm_pending_fields(session_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/sessions/{session_id}/turn", response_model=SessionResponse)
    def submit_turn(
        session_id: str,
        payload: UserTurnRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.process_turn(
                session_id,
                transcript=payload.transcript,
                confidence=payload.confidence,
                target_field=payload.target_field,
                is_demo=payload.is_demo or (payload.input_source == "demo_sample"),
                detected_language_code=payload.detected_language_code,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/api/sessions/{session_id}/fields/{field_name}", response_model=SessionResponse)
    def update_field(
        session_id: str,
        field_name: str,
        payload: FieldUpdateRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.update_field_manually(
                session_id,
                field_name,
                value=payload.value,
                raw_transcript=payload.raw_transcript,
                confirm=payload.confirm,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/sessions/{session_id}/review", response_model=SessionResponse)
    def move_to_review(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        return engine.move_to_review(session_id)

    @app.post("/api/sessions/{session_id}/documents/scan", response_model=DocumentScanResponse)
    async def scan_document(
        session_id: str,
        file: UploadFile = File(...),
        use_demo: str | None = Form(None),
        demo_sample_id: str | None = Form(None),
        auth_row: dict = Depends(require_session_access),
    ) -> DocumentScanResponse:
        form_type = auth_row.get("form_type")
        if not form_type:
            await file.close()
            raise HTTPException(
                status_code=400,
                detail="Select Pension or Hospital Registration before scanning a helper document.",
            )

        try:
            validated = await read_and_validate_upload(
                file,
                max_bytes=settings.max_document_bytes,
                max_pdf_pages=settings.max_pdf_pages,
                max_image_pixels=settings.max_image_pixels,
                max_image_dimension=settings.max_image_dimension,
            )
        except DocumentTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except UnsupportedDocumentError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentResourceLimitError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        force_live: bool | None = None
        if use_demo is not None:
            force_live = use_demo.lower() not in ("true", "1", "yes")
        provider = document_registry.get_ocr(force_live=force_live)

        try:
            ocr_result = await provider.extract(
                OCRInput(
                    document_bytes=validated.document_bytes,
                    filename=file.filename or f"document{validated.extension}",
                    content_type=validated.content_type,
                    language_code=auth_row["language_code"],
                    form_type=form_type,
                    demo_sample_id=demo_sample_id,
                    image_width=validated.width,
                    image_height=validated.height,
                    custom_schema=auth_row.get("custom_schema"),
                )
            )
        except MissingDocumentAPIKeyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except UnsupportedDocumentError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        mapped = document_mapper.map_result(
            ocr_result=ocr_result,
            form_type=form_type,
            language_code=auth_row["language_code"],
            existing_fields=auth_row["fields"],
            custom_schema=auth_row.get("custom_schema"),
        )

        scan_id = str(uuid.uuid4())
        stored_scan = repo.create_ocr_scan(
            session_id=session_id,
            scan_id=scan_id,
            form_type=form_type,
            language_code=auth_row["language_code"],
            provider=ocr_result.provider,
            is_demo=ocr_result.is_demo,
            document_kind=mapped.document_kind,
            advisory_warning=validated.advisory_filename_warning,
            candidates=[
                {
                    "candidate_id": f"{scan_id[:8]}-{idx}",
                    "field_name": c.field_name,
                    "candidate_value": c.candidate_value,
                    "source_snippet": c.source_snippet,
                    "confidence": c.confidence,
                    "bbox": list(c.bbox) if c.bbox else None,
                }
                for idx, c in enumerate(mapped.candidates, start=1)
            ],
        )

        cand_views = [
            DocumentCandidateView(
                candidate_id=stored_c["candidate_id"],
                field_name=mc.field_name,
                field_label=mc.field_label,
                candidate_value=mc.candidate_value,
                source_snippet=mc.source_snippet,
                confidence=mc.confidence,
                validation_passed=mc.validation_passed,
                validation_error=mc.validation_error,
                existing_status=mc.existing_status,
                existing_value=mc.existing_value,
                existing_confirmed_conflict=mc.existing_confirmed_conflict,
                bbox=mc.bbox,
                region_hint=mc.region_hint,
                voice_explanation=mc.voice_explanation,
            )
            for stored_c, mc in zip(stored_scan["candidates"], mapped.candidates)
        ]

        highlight_views = [
            DocumentHighlightView(
                highlight_id=h.highlight_id,
                label=h.label,
                text_snippet=h.text_snippet,
                bbox=h.bbox,
                region_hint=h.region_hint,
                voice_explanation=h.voice_explanation,
            )
            for h in mapped.unmapped_highlights
        ]

        return DocumentScanResponse(
            scan_id=stored_scan["scan_id"],
            session_id=session_id,
            form_type=form_type,
            language_code=auth_row["language_code"],
            provider=stored_scan["provider"],
            is_demo=stored_scan["is_demo"],
            document_kind=stored_scan["document_kind"],
            raw_document_retained=False,
            advisory_filename_warning=validated.advisory_filename_warning,
            expires_at=stored_scan["expires_at"],
            candidates=cand_views,
            unmapped_highlights=highlight_views,
            warnings=list(mapped.warnings),
        )

    @app.post("/api/sessions/{session_id}/documents/confirm", response_model=SessionResponse)
    def confirm_document_candidates(
        session_id: str,
        payload: DocumentConfirmRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        try:
            return engine.apply_ocr_decisions(
                session_id,
                scan_id=payload.scan_id,
                decisions=[d.model_dump() for d in payload.decisions],
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except OCRExpiredError as exc:
            raise HTTPException(status_code=410, detail=str(exc)) from exc
        except OCRConflictError as exc:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "confirmed_field_conflict",
                    "message": str(exc),
                    "conflict_fields": exc.conflict_fields,
                },
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/sessions/{session_id}/documents/scans/{scan_id}/cancel",
        response_model=DocumentCancelResponse,
    )
    def cancel_document_scan(
        session_id: str,
        scan_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> DocumentCancelResponse:
        cancelled = repo.cancel_ocr_scan(session_id, scan_id)
        return DocumentCancelResponse(
            cancelled=cancelled,
            scan_id=scan_id,
            session_id=session_id,
            message=(
                "Temporary OCR suggestions discarded."
                if cancelled
                else "No active pending OCR scan matched that ID."
            ),
        )

    @app.post("/api/sessions/{session_id}/generate-pdf", response_model=SessionResponse)
    def generate_pdf_endpoint(
        session_id: str,
        payload: GeneratePdfRequest,
        _auth: dict = Depends(require_session_access),
    ) -> SessionResponse:
        session = engine.get_session(session_id)

        if not payload.user_confirmed:
            raise HTTPException(
                status_code=400,
                detail="Explicit user confirmation is required before generating the final PDF.",
            )
        if not session.form_type:
            raise HTTPException(status_code=400, detail="No form selected for this session.")
        row = repo.get_session(session_id)
        assert row is not None
        uncertain_fields = [
            fname for fname, fdata in row["fields"].items() if fdata.status == FieldStatus.UNCERTAIN
        ]
        if session.missing_fields or uncertain_fields:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "missing_required_fields",
                    "message": "All required fields must be completed and valid before generating the final form.",
                    "missing_fields": session.missing_fields,
                    "uncertain_fields": uncertain_fields,
                },
            )
        # Ensure any needs_confirmation fields are explicitly confirmed if user confirmed on Review screen
        for fdata in row["fields"].values():
            if fdata.status == FieldStatus.NEEDS_CONFIRMATION:
                fdata.status = FieldStatus.CONFIRMED

        pdf_path = generate_form_pdf(
            output_dir=settings.pdf_output_dir,
            session_id=session_id,
            form_type=session.form_type,
            language_code=session.language_code,
            fields=row["fields"],
            is_demo=session.is_demo,
            custom_schema=row.get("custom_schema"),
            assistance=row.get("assistance"),
        )
        return engine.mark_pdf_completed(session_id, pdf_path.name, confirmed_fields=row["fields"])

    @app.get("/api/sessions/{session_id}/preview.pdf")
    def preview_pdf(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> Response:
        """Render the exact ReportLab PDF live in-memory (or serve finalized PDF if completed)."""
        try:
            session = engine.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Session not found.") from exc
        if not session.form_type:
            raise HTTPException(status_code=400, detail="No form selected for this session.")

        if session.state.value == "COMPLETED" and session.pdf_filename:
            pdf_dir = Path(settings.pdf_output_dir).resolve()
            pdf_path = (pdf_dir / Path(session.pdf_filename).name).resolve()
            if pdf_path.parent == pdf_dir and pdf_path.exists():
                return Response(
                    content=pdf_path.read_bytes(),
                    media_type="application/pdf",
                    headers={
                        "Cache-Control": "no-store",
                        "Content-Disposition": f'inline; filename="{pdf_path.name}"',
                    },
                )

        row = repo.get_session(session_id)
        assert row is not None
        buf = io.BytesIO()
        generate_form_pdf(
            output_dir=settings.pdf_output_dir,
            session_id=session_id,
            form_type=session.form_type,
            language_code=session.language_code,
            fields=row["fields"],
            is_demo=session.is_demo,
            custom_schema=row.get("custom_schema"),
            assistance=row.get("assistance"),
            output_stream=buf,
            preview_mode=True,
        )
        return Response(
            content=buf.getvalue(),
            media_type="application/pdf",
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": f'inline; filename="subashini_preview_{session_id[:8]}.pdf"',
            },
        )

    @app.get("/api/sessions/{session_id}/pdf")
    def download_pdf(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> Response:
        try:
            session = engine.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Generated PDF file is no longer available.") from exc
        if not session.pdf_filename:
            raise HTTPException(status_code=404, detail="PDF has not been generated yet.")
        pdf_dir = Path(settings.pdf_output_dir).resolve()
        pdf_path = (pdf_dir / Path(session.pdf_filename).name).resolve()
        if pdf_path.parent != pdf_dir:
            raise HTTPException(status_code=404, detail="Generated PDF file is no longer available on disk.")
        try:
            pdf_bytes = pdf_path.read_bytes()
        except OSError as exc:
            raise HTTPException(status_code=404, detail="Generated PDF file is no longer available on disk.") from exc
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{pdf_path.name}"'},
        )

    @app.get("/api/sessions/{session_id}/export.json")
    def export_json(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> JSONResponse:
        session = engine.get_session(session_id)
        return JSONResponse(
            content=session.model_dump(mode="json"),
            headers={
                "Content-Disposition": f'attachment; filename="subashini_{session_id[:8]}.json"'
            },
        )

    @app.get("/api/sessions/{session_id}/interop-payload")
    def export_interop_payload(
        session_id: str,
        _auth: dict = Depends(require_session_access),
    ) -> JSONResponse:
        """Return a standardized civic/HMIS connector JSON payload (no external auto-submit)."""
        session = engine.get_session(session_id)
        structured_fields = {
            fname: fdata.value
            for fname, fdata in session.fields.items()
            if fdata.value not in (None, "")
        }
        audit_fields = {
            fname: {
                "status": fdata.status.value,
                "entered_by": fdata.entered_by,
                "extraction_source": fdata.extraction_source,
                "confidence": fdata.confidence,
                "raw_transcript": fdata.raw_transcript,
            }
            for fname, fdata in session.fields.items()
        }
        payload: dict = {
            "schema_version": "subashini.interop.v1",
            "auto_submitted_to_portal": False,
            "session_id": session.session_id,
            "form_type": session.form_type.value if session.form_type else None,
            "language_code": session.language_code,
            "is_ready_for_submission": session.is_ready_for_pdf,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "fields": structured_fields,
            "audit_provenance": {
                "assistance": session.assistance.model_dump(mode="json"),
                "fields": audit_fields,
            },
        }
        if session.form_type and session.form_type.value == "hospital":
            payload["fhir_intake_draft"] = {
                "resourceType": "Bundle",
                "type": "collection",
                "entry": [
                    {
                        "resource": {
                            "resourceType": "Patient",
                            "name": [{"text": str(structured_fields.get("full_name", ""))}],
                            "telecom": [
                                {"system": "phone", "value": str(structured_fields.get("contact_number", ""))}
                            ],
                            "address": [{"text": str(structured_fields.get("address", ""))}],
                            "extension": [
                                {
                                    "url": "https://subashini.civic/fhir/reported-age",
                                    "valueString": str(structured_fields.get("age", "")),
                                }
                            ],
                        }
                    },
                    {
                        "resource": {
                            "resourceType": "Encounter",
                            "status": "planned",
                            "reasonCode": [{"text": str(structured_fields.get("reason_for_visit", ""))}],
                            "note": [
                                {
                                    "text": (
                                        "User-Reported Symptoms (Not Verified Clinical Diagnosis): "
                                        + str(structured_fields.get("reported_symptoms", ""))
                                    )
                                }
                            ],
                        }
                    },
                ],
            }
        return JSONResponse(
            content=payload,
            headers={
                "Content-Disposition": f'attachment; filename="subashini_interop_{session_id[:8]}.json"'
            },
        )

    @app.get("/api/analytics/summary")
    def analytics_summary() -> dict:
        """Real-time non-PII platform analytics & commercial deployment readiness overview."""
        stats = repo.get_analytics_summary()
        return {
            "service": "Subashini",
            "live_telemetry": stats,
            "capabilities": {
                "supported_languages_count": len(get_active_languages()),
                "voice_stt_provider": voice_registry.status()["stt_provider"],
                "voice_tts_provider": voice_registry.status()["tts_provider"],
                "supports_codemix_accents": True,
                "supports_adjustable_tts_pace": True,
                "supports_wispr_websocket_rest": True,
                "supports_custom_paper_forms": True,
                "consent_audited_assisted_mode": True,
                "deployment_tracks": [
                    "Hospital OPD Desk (FHIR / HMIS Intake)",
                    "Gram Panchayat & CSC Kiosk",
                    "State Pension & Welfare Counter",
                    "Bank KYC & Universal Paper Form Digitizer",
                ],
            },
        }

    @app.post("/api/voice/transcribe", response_model=VoiceTranscribeResponse)
    async def transcribe_audio(
        file: UploadFile = File(...),
        language_code: str = Form("te-IN"),
        use_demo: str | None = Form(None),
        demo_hint_transcript: str | None = Form(None),
        auto_detect: bool = Form(True),
        stt_mode: str | None = Form(None),
    ) -> VoiceTranscribeResponse:
        force_live: bool | None = None
        if use_demo is not None:
            force_live = use_demo.lower() not in ("true", "1", "yes")

        provider = voice_registry.get_stt(force_live=force_live)
        max_audio_bytes = 15 * 1024 * 1024  # 15 MB safeguard
        audio_bytes = await file.read(max_audio_bytes + 1)
        if len(audio_bytes) > max_audio_bytes:
            raise HTTPException(
                status_code=413,
                detail="Audio file exceeds the 15 MB upload limit. Please record a shorter clip (under 30 seconds).",
            )
        normalized_mode = stt_mode if stt_mode in ("transcribe", "codemix", "verbatim") else None
        try:
            res = await provider.transcribe(
                AudioInput(
                    audio_bytes=audio_bytes,
                    filename=file.filename or "recording.webm",
                    content_type=file.content_type or "audio/webm",
                    language_code=language_code,
                    demo_hint_transcript=demo_hint_transcript,
                    auto_detect=auto_detect,
                    stt_mode=normalized_mode,  # type: ignore[arg-type]
                )
            )
        except MissingAPIKeyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except UnsupportedLanguageError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except UnsupportedAudioFormatError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except VoiceProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return VoiceTranscribeResponse(
            transcript=res.transcript,
            language_code=res.language_code,
            confidence=res.confidence,
            provider=res.provider,
            is_demo=res.is_demo,
            low_confidence=res.low_confidence,
            warning=res.warning,
            detected_language_code=res.detected_language_code or res.language_code,
            language_probability=res.language_probability,
        )

    @app.post("/api/voice/synthesize", response_model=VoiceSynthesisResponse)
    async def synthesize_speech(payload: VoiceSynthesisRequest) -> VoiceSynthesisResponse:
        force_live: bool | None = None
        if payload.use_demo is not None:
            force_live = not payload.use_demo

        provider = voice_registry.get_tts(force_live=force_live)
        try:
            res = await provider.synthesize(
                SynthesisRequest(
                    text=payload.text,
                    language_code=payload.language_code,
                    pace=payload.pace,
                )
            )
            return VoiceSynthesisResponse(
                audio_base64=res.audio_base64,
                audio_mime_type=res.audio_mime_type,
                provider=res.provider,
                is_demo=res.is_demo,
                fallback_to_text=res.fallback_to_text,
                message=res.message,
            )
        except (MissingAPIKeyError, UnsupportedLanguageError, VoiceProviderError) as exc:
            # TTS failure never blocks the user: fall back gracefully to displaying text.
            return VoiceSynthesisResponse(
                audio_base64=None,
                audio_mime_type="audio/wav",
                provider=provider.provider_name,
                is_demo=provider.is_demo,
                fallback_to_text=True,
                message=str(exc),
            )

    return app


app = create_app()
