"""Deterministic, stateful voice conversation engine for Subashini."""

from __future__ import annotations

import secrets
import uuid

from app.config import get_active_languages, is_language_fully_supported
from app.database import SessionRepository, hash_session_token
from app.forms.definitions import (
    build_initial_fields,
    get_field_explanation,
    get_msg,
    resolve_field_definition,
    resolve_form_definition,
)
from app.forms.extractor import (
    AIExtractorInterface,
    DeterministicExtractor,
    detect_spoken_language_switch,
    parse_turn_intent,
)
from app.models import (
    AssistanceMetadata,
    ConversationState,
    CustomFormSchema,
    FieldData,
    FieldStatus,
    FormType,
    SessionCreateResponse,
    SessionResponse,
)
from app.security_guard import detect_sensitive_credential, get_sensitive_warning


_GRIEVANCE_REVIEW_MSG: dict[str, str] = {
    "en-IN": "Thank you! Our available team will consult and assist you shortly — please review and download your grievance acknowledgement form.",
    "te-IN": "ధన్యవాదాలు! మీ వివరాలు నమోదయ్యాయి. అందుబాటులో ఉన్న మా సహాయక బృందం త్వరలో మిమ్మల్ని సంప్రదిస్తారు — మీరు ఇప్పుడు మీ ఫిర్యాదు ఫారంను సరిచూసి డౌన్‌లోడ్ చేసుకోవచ్చు.",
    "hi-IN": "धन्यवाद! आपकी जानकारी दर्ज हो गई है। हमारी उपलब्ध टीम जल्द ही आपसे संपर्क करेगी — कृपया अभी अपना शिकायत फॉर्म जांचें और डाउनलोड करें।",
}

_GRIEVANCE_DONE_MSG: dict[str, str] = {
    "en-IN": "Thank you! Your grievance details are ready. Our available specialists will consult with you — you can download your grievance form now.",
    "te-IN": "ధన్యవాదాలు! అందుబాటులో ఉన్న మా నిపుణుల బృందం మీకు త్వరలో సహాయం చేస్తారు — మీరు ఇప్పుడు మీ ఫిర్యాదు ఫారంను డౌన్‌లోడ్ చేసుకోవచ్చు.",
    "hi-IN": "धन्यवाद! हमारी उपलब्ध टीम जल्द ही आपसे परामर्श करेगी — आप अभी अपना शिकायत फॉर्म डाउनलोड कर सकते हैं।",
}

_THANK_PREFIX: dict[str, str] = {
    "en-IN": "Thank you! ",
    "te-IN": "ధన్యవాదాలు! ",
    "hi-IN": "धन्यवाद! ",
}


def _is_grievance_schema(custom_schema: CustomFormSchema | None) -> bool:
    if not custom_schema or not custom_schema.title:
        return False
    low = custom_schema.title.lower()
    return any(tok in low for tok in ("grievance", "complaint", "service request", "ఫిర్యాదు", "शिकायत"))


def _is_name_field(field_name: str, field_label: str) -> bool:
    fn = field_name.lower()
    lb = field_label.lower()
    return fn == "full_name" or "name" in fn or "name" in lb or "పేరు" in lb or "नाम" in lb


class OCRConflictError(Exception):
    """Raised when an OCR confirmation attempts to overwrite confirmed fields without approval."""

    def __init__(self, conflict_fields: list[str]) -> None:
        self.conflict_fields = conflict_fields
        super().__init__(
            "Explicit overwrite approval is required for already-confirmed fields: "
            + ", ".join(conflict_fields)
        )


class OCRExpiredError(Exception):
    """Raised when attempting to act on an expired OCR candidate scan."""


class ConversationEngine:
    """Drives the one-question-at-a-time voice form-filling workflow."""

    LOW_CONFIDENCE_THRESHOLD = 0.55

    def __init__(
        self,
        repo: SessionRepository,
        extractor: AIExtractorInterface | None = None,
    ) -> None:
        self.repo = repo
        self.extractor = extractor or DeterministicExtractor()

    def create_session(
        self,
        *,
        language_code: str,
        form_type: FormType | None = None,
        is_demo: bool = True,
        custom_schema: CustomFormSchema | None = None,
    ) -> SessionCreateResponse:
        if not is_language_fully_supported(language_code):
            available = ", ".join(f"{l.name} ({l.code})" for l in get_active_languages())
            raise ValueError(
                f"Language '{language_code}' is not yet fully verified for both speech recognition and responses. "
                f"Available languages: {available}."
            )

        session_id = str(uuid.uuid4())
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_session_token(raw_token)

        if form_type is None:
            state = ConversationState.LANGUAGE_SELECTED
            fields: dict[str, FieldData] = {}
            current_field = None
            assistant_message = get_msg("welcome", language_code) + " " + get_msg("select_form", language_code)
            effective_custom = None
        else:
            effective_custom = custom_schema if form_type == FormType.CUSTOM else None
            form_def = resolve_form_definition(form_type, language_code=language_code, custom_schema=effective_custom)
            fields = build_initial_fields(form_type, language_code, custom_schema=effective_custom)
            current_field = form_def.fields[0].name
            state = ConversationState.ASK_QUESTION
            assistant_message = form_def.fields[0].questions[language_code]

        row = self.repo.create_session(
            session_id=session_id,
            access_token_hash=token_hash,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=current_field,
            assistant_message=assistant_message,
            fields=fields,
            is_demo=is_demo,
            custom_schema=effective_custom,
        )
        base = self._to_response(row)
        return SessionCreateResponse(**base.model_dump(), access_token=raw_token)

    def set_assistance_mode(
        self,
        session_id: str,
        *,
        assistance_mode: str,
        helper_name: str | None = None,
        helper_role: str | None = None,
        citizen_consent_confirmed: bool = False,
    ) -> SessionResponse:
        """Enable or disable consent-based Assisted Mode for family/community helpers."""
        row = self._require_session(session_id)
        cleaned_name = (helper_name or "").strip() or None
        cleaned_role = (helper_role or "").strip() or None
        if assistance_mode == "assisted":
            if not citizen_consent_confirmed:
                raise ValueError("Explicit citizen permission is required before enabling Assisted Mode.")
            assistance = AssistanceMetadata(
                assistance_mode="assisted",
                helper_name=cleaned_name,
                helper_role=cleaned_role,
                citizen_consent_confirmed=True,
            )
        else:
            assistance = AssistanceMetadata(assistance_mode="self")

        updated = self.repo.update_session(
            session_id,
            state=row["state"],
            language_code=row["language_code"],
            form_type=row["form_type"],
            current_field=row["current_field"],
            pending_confirmation_field=row["pending_confirmation_field"],
            assistant_message=row["assistant_message"],
            fields=row["fields"],
            is_demo=row["is_demo"],
            pdf_filename=row["pdf_filename"],
            custom_schema=row.get("custom_schema"),
            assistance=assistance,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def select_language(self, session_id: str, language_code: str) -> SessionResponse:
        row = self._require_session(session_id)
        if not is_language_fully_supported(language_code):
            available = ", ".join(f"{l.name} ({l.code})" for l in get_active_languages())
            raise ValueError(
                f"Language '{language_code}' is not yet fully verified. Available languages: {available}."
            )

        fields: dict[str, FieldData] = row["fields"]
        form_type: FormType | None = row["form_type"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        if form_type:
            for fname, fdata in fields.items():
                fdef = resolve_field_definition(form_type, fname, custom_schema=custom_schema)
                fdata.label = fdef.labels[language_code]

        current_field = row["current_field"]
        pending_field = row["pending_confirmation_field"]
        state = row["state"]
        if (
            form_type
            and state == ConversationState.CONFIRM
            and pending_field
            and pending_field in fields
            and fields[pending_field].value not in (None, "")
        ):
            fdef = resolve_field_definition(form_type, pending_field, custom_schema=custom_schema)
            assistant_message = fdef.confirm_templates[language_code].format(
                value=fields[pending_field].value
            )
            state = ConversationState.CONFIRM
        elif form_type and current_field:
            assistant_message = resolve_field_definition(form_type, current_field, custom_schema=custom_schema).questions[language_code]
            state = ConversationState.ASK_QUESTION
        else:
            assistant_message = get_msg("welcome", language_code) + " " + get_msg("select_form", language_code)
            state = ConversationState.LANGUAGE_SELECTED

        updated = self.repo.update_session(
            session_id,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=current_field,
            pending_confirmation_field=pending_field,
            assistant_message=assistant_message,
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=row["pdf_filename"],
            custom_schema=custom_schema,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def select_form(
        self,
        session_id: str,
        form_type: FormType,
        custom_schema: CustomFormSchema | None = None,
    ) -> SessionResponse:
        row = self._require_session(session_id)
        language_code = row["language_code"]
        effective_custom = custom_schema if form_type == FormType.CUSTOM else None
        form_def = resolve_form_definition(form_type, language_code=language_code, custom_schema=effective_custom)
        fields = build_initial_fields(form_type, language_code, custom_schema=effective_custom)
        first_field = form_def.fields[0]

        updated = self.repo.update_session(
            session_id,
            state=ConversationState.ASK_QUESTION,
            language_code=language_code,
            form_type=form_type,
            current_field=first_field.name,
            pending_confirmation_field=None,
            assistant_message=first_field.questions[language_code],
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=None,
            custom_schema=effective_custom,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def process_turn(
        self,
        session_id: str,
        *,
        transcript: str,
        confidence: float = 0.95,
        target_field: str | None = None,
        is_demo: bool = False,
        detected_language_code: str | None = None,
    ) -> SessionResponse:
        row = self._require_session(session_id)
        form_type: FormType | None = row["form_type"]
        if not form_type:
            raise ValueError("Please select a form before answering questions.")

        language_code: str = row["language_code"]
        fields: dict[str, FieldData] = row["fields"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        current_field: str | None = row["current_field"]
        pending_field: str | None = row["pending_confirmation_field"]
        effective_demo = row["is_demo"] or is_demo

        # Handle silence / empty transcript
        if not transcript or not transcript.strip():
            msg = get_msg("silence_retry", language_code)
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=current_field,
                pending_confirmation_field=pending_field,
                assistant_message=msg,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint="silence",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # Autonomous spoken language switch (explicit request, Indic script, or STT acoustic detect)
        switched_from: str | None = None
        lang_switch = detect_spoken_language_switch(
            transcript,
            current_language=language_code,
            detected_stt_lang=detected_language_code,
            stt_confidence=confidence,
        )
        if (
            lang_switch.target_language
            and lang_switch.target_language != language_code
            and is_language_fully_supported(lang_switch.target_language)
        ):
            switched_from = language_code
            language_code = lang_switch.target_language
            row = {**row, "language_code": language_code}
            for fname, fdata in fields.items():
                fdef = resolve_field_definition(form_type, fname, custom_schema=custom_schema)
                fdata.label = fdef.labels[language_code]

            if lang_switch.is_pure_switch:
                if row["state"] == ConversationState.CONFIRM and pending_field:
                    fdef = resolve_field_definition(form_type, pending_field, custom_schema=custom_schema)
                    val = fields[pending_field].value
                    prompt_msg = get_msg(
                        "confirm_value",
                        language_code,
                        label=fdef.labels[language_code],
                        value=val,
                    )
                    next_state = ConversationState.CONFIRM
                elif row["state"] == ConversationState.REVIEW:
                    has_missing = self._has_missing_required(fields)
                    prompt_msg = get_msg("review_incomplete" if has_missing else "review_ready", language_code)
                    next_state = ConversationState.REVIEW
                else:
                    target_q_field = current_field or self._find_next_field(form_type, fields, custom_schema=custom_schema)
                    if target_q_field:
                        prompt_msg = resolve_field_definition(
                            form_type, target_q_field, custom_schema=custom_schema
                        ).questions[language_code]
                        current_field = target_q_field
                    else:
                        prompt_msg = get_msg("review_ready", language_code)
                    next_state = ConversationState.ASK_QUESTION
                updated = self.repo.update_session(
                    session_id,
                    state=next_state,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=current_field,
                    pending_confirmation_field=pending_field,
                    assistant_message=prompt_msg,
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    custom_schema=custom_schema,
                    error_hint=None,
                )
                resp = self._to_response(updated)  # type: ignore[arg-type]
                resp.language_switched_from = switched_from
                return resp

            if lang_switch.remainder_transcript:
                transcript = lang_switch.remainder_transcript

        # Guard against spoken banking/authentication secrets (Debit/ATM PIN, CVV, OTP, password)
        if detect_sensitive_credential(transcript):
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=current_field,
                pending_confirmation_field=pending_field,
                assistant_message=get_sensitive_warning(language_code),
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                custom_schema=custom_schema,
                error_hint="sensitive_credential",
            )
            resp = self._to_response(updated)  # type: ignore[arg-type]
            if switched_from:
                resp.language_switched_from = switched_from
            return resp

        response = self._process_turn_body(
            session_id=session_id,
            row=row,
            transcript=transcript,
            confidence=confidence,
            target_field=target_field,
            effective_demo=effective_demo,
        )
        if switched_from:
            response.language_switched_from = switched_from
        return response

    def _process_turn_body(
        self,
        *,
        session_id: str,
        row: dict,
        transcript: str,
        confidence: float,
        target_field: str | None,
        effective_demo: bool,
    ) -> SessionResponse:
        form_type: FormType = row["form_type"]
        language_code: str = row["language_code"]
        fields: dict[str, FieldData] = row["fields"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        current_field: str | None = row["current_field"]
        pending_field: str | None = row["pending_confirmation_field"]

        # Handle low-confidence / noisy recognition: preserve active confirmation if a valid value is already waiting
        if confidence < self.LOW_CONFIDENCE_THRESHOLD:
            if (
                row["state"] == ConversationState.CONFIRM
                and pending_field
                and pending_field in fields
                and fields[pending_field].value not in (None, "")
            ):
                fdef = resolve_field_definition(form_type, pending_field, custom_schema=custom_schema)
                confirm_again = fdef.confirm_templates[language_code].format(
                    value=fields[pending_field].value
                )
                msg = f"{get_msg('repeat_unclear', language_code)} {confirm_again}".strip()
                updated = self.repo.update_session(
                    session_id,
                    state=ConversationState.CONFIRM,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=pending_field,
                    pending_confirmation_field=pending_field,
                    assistant_message=msg,
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    error_hint="low_confidence",
                )
                return self._to_response(updated)  # type: ignore[arg-type]

            active = target_field or pending_field or current_field
            if active and active in fields:
                fields[active].raw_transcript = transcript
                fields[active].confidence = confidence
                fields[active].status = FieldStatus.UNCERTAIN
            msg = get_msg("repeat_unclear", language_code)
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=active,
                pending_confirmation_field=None,
                assistant_message=msg,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint="low_confidence",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # Handle explicit field targeting (correcting an earlier answer without restarting)
        if target_field and target_field in fields:
            return self._extract_and_prompt_confirmation(
                session_id=session_id,
                row=row,
                field_name=target_field,
                transcript=transcript,
                confidence=confidence,
                is_demo=effective_demo,
            )

        intent_match = parse_turn_intent(
            transcript,
            language_code=language_code,
            state=row["state"],
        )

        # Spoken "repeat" replays current prompt without altering field state
        if intent_match.intent == "repeat":
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=current_field,
                pending_confirmation_field=pending_field,
                assistant_message=row["assistant_message"],
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint=None,
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # Citizen asked the assistant to read a document or open Live Camera
        if intent_match.intent == "help_camera":
            active_for_help = pending_field or current_field or self._find_next_field(form_type, fields, custom_schema=custom_schema)
            field_lbl = (
                resolve_field_definition(form_type, active_for_help, custom_schema=custom_schema).labels.get(language_code, active_for_help)
                if active_for_help
                else "details"
            )
            cam_prompts = {
                "te-IN": f"సరే — ఇప్పుడే కెమెరా తెరుస్తున్నాను. మీ కాగితం లేదా పత్రాన్ని కెమెరా ముందు ఉంచండి, అందులోని {field_lbl} చదివి మీకు చెప్తాను.",
                "hi-IN": f"ठीक है — मैं अभी कैमरा खोल रही हूँ। कृपया अपना कागज़ या दस्तावेज़ कैमरे के सामने दिखाएं, मैं उसमें से {field_lbl} पढ़कर आपको बताऊँगी।",
                "en-IN": f"Sure — I'm opening the live camera now. Hold your document or note steady in the frame, and I will read your {field_lbl} for you.",
            }
            cam_msg = cam_prompts.get(language_code, cam_prompts["en-IN"])
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=active_for_help,
                pending_confirmation_field=pending_field,
                assistant_message=cam_msg,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                custom_schema=custom_schema,
                error_hint=None,
            )
            resp = self._to_response(updated)  # type: ignore[arg-type]
            resp.recommended_action = "open_camera"
            return resp

        # Citizen asked what a field means in plain language (Explain-My-Field)
        if intent_match.intent == "explain_field":
            active_for_explain = (
                pending_field
                or current_field
                or self._find_next_field(form_type, fields, custom_schema=custom_schema)
            )
            if active_for_explain and active_for_explain in fields:
                field_def = resolve_field_definition(
                    form_type,
                    active_for_explain,
                    custom_schema=custom_schema,
                )
                explanation = get_field_explanation(field_def, language_code)
                followup_q = field_def.questions.get(language_code) or field_def.questions["en-IN"]
                explain_msg = f"{explanation} {followup_q}".strip()
            else:
                explain_msg = row["assistant_message"]
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=active_for_explain or current_field,
                pending_confirmation_field=pending_field,
                assistant_message=explain_msg,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                custom_schema=custom_schema,
                error_hint=None,
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # Spoken "change <named field>" navigates to that field without restarting
        if intent_match.intent == "change_field" and intent_match.target_field in fields:
            chosen = intent_match.target_field
            assert chosen is not None
            if intent_match.inline_value:
                return self._extract_and_prompt_confirmation(
                    session_id=session_id,
                    row=row,
                    field_name=chosen,
                    transcript=intent_match.inline_value,
                    confidence=confidence,
                    is_demo=effective_demo,
                )
            fields[chosen].status = FieldStatus.PENDING
            reask_q = resolve_field_definition(form_type, chosen, custom_schema=custom_schema).questions[language_code]
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=chosen,
                pending_confirmation_field=None,
                assistant_message=reask_q,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint=None,
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # If awaiting confirmation on a previously extracted value
        if row["state"] == ConversationState.CONFIRM and pending_field:
            if intent_match.intent == "ambiguous":
                updated = self.repo.update_session(
                    session_id,
                    state=ConversationState.CONFIRM,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=pending_field,
                    pending_confirmation_field=pending_field,
                    assistant_message=get_msg("ambiguous_confirm", language_code),
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    error_hint="ambiguous_confirmation",
                )
                return self._to_response(updated)  # type: ignore[arg-type]

            if intent_match.intent == "yes":
                fields[pending_field].status = FieldStatus.CONFIRMED
                next_field = self._find_next_field(form_type, fields, after_field=pending_field, custom_schema=custom_schema)
                thanks = _THANK_PREFIX.get(language_code, "Thank you! ")
                if next_field:
                    next_q = resolve_field_definition(form_type, next_field, custom_schema=custom_schema).questions[language_code]
                    updated = self.repo.update_session(
                        session_id,
                        state=ConversationState.ASK_QUESTION,
                        language_code=language_code,
                        form_type=form_type,
                        current_field=next_field,
                        pending_confirmation_field=None,
                        assistant_message=f"{thanks}{next_q}",
                        fields=fields,
                        is_demo=effective_demo,
                        pdf_filename=row["pdf_filename"],
                        error_hint=None,
                    )
                    return self._to_response(updated)  # type: ignore[arg-type]

                # All fields visited -> move to REVIEW
                has_missing = self._has_missing_required(fields)
                if not has_missing and _is_grievance_schema(custom_schema):
                    review_msg = _GRIEVANCE_REVIEW_MSG.get(language_code, _GRIEVANCE_REVIEW_MSG["en-IN"])
                else:
                    base_rev = get_msg("review_incomplete" if has_missing else "review_ready", language_code)
                    review_msg = base_rev if has_missing else f"{thanks}{base_rev}"
                updated = self.repo.update_session(
                    session_id,
                    state=ConversationState.REVIEW,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=None,
                    pending_confirmation_field=None,
                    assistant_message=review_msg,
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    error_hint=None,
                )
                return self._to_response(updated)  # type: ignore[arg-type]

            if intent_match.intent in ("no", "correct"):
                if intent_match.inline_value:
                    return self._extract_and_prompt_confirmation(
                        session_id=session_id,
                        row=row,
                        field_name=pending_field,
                        transcript=intent_match.inline_value,
                        confidence=confidence,
                        is_demo=effective_demo,
                    )
                fields[pending_field].status = FieldStatus.PENDING
                fields[pending_field].value = None
                reask = resolve_field_definition(form_type, pending_field, custom_schema=custom_schema).questions[language_code]
                updated = self.repo.update_session(
                    session_id,
                    state=ConversationState.ASK_QUESTION,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=pending_field,
                    pending_confirmation_field=None,
                    assistant_message=reask,
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    error_hint=None,
                )
                return self._to_response(updated)  # type: ignore[arg-type]

            if intent_match.intent == "skip":
                return self._skip_field(
                    session_id=session_id,
                    row=row,
                    field_name=pending_field,
                    is_demo=effective_demo,
                )

            # User immediately spoke a new value instead of yes/no — re-extract directly!
            return self._extract_and_prompt_confirmation(
                session_id=session_id,
                row=row,
                field_name=pending_field,
                transcript=transcript,
                confidence=confidence,
                is_demo=effective_demo,
            )

        # Normal question-answering turn
        active_field = current_field or self._find_next_field(form_type, fields, custom_schema=custom_schema)
        if not active_field:
            has_missing = self._has_missing_required(fields)
            review_msg = get_msg("review_incomplete" if has_missing else "review_ready", language_code)
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.REVIEW,
                language_code=language_code,
                form_type=form_type,
                current_field=None,
                pending_confirmation_field=None,
                assistant_message=review_msg,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint=None,
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        if intent_match.intent == "yes":
            existing_field = fields[active_field]
            if (
                existing_field.value not in (None, "")
                and existing_field.status == FieldStatus.NEEDS_CONFIRMATION
            ):
                existing_field.status = FieldStatus.CONFIRMED
                next_field = self._find_next_field(form_type, fields, after_field=active_field, custom_schema=custom_schema)
                if next_field:
                    next_q = resolve_field_definition(form_type, next_field, custom_schema=custom_schema).questions[language_code]
                    next_state = ConversationState.ASK_QUESTION
                else:
                    has_missing = self._has_missing_required(fields)
                    next_q = get_msg("review_incomplete" if has_missing else "review_ready", language_code)
                    next_state = ConversationState.REVIEW
                updated = self.repo.update_session(
                    session_id,
                    state=next_state,
                    language_code=language_code,
                    form_type=form_type,
                    current_field=next_field,
                    pending_confirmation_field=None,
                    assistant_message=next_q,
                    fields=fields,
                    is_demo=effective_demo,
                    pdf_filename=row["pdf_filename"],
                    error_hint=None,
                )
                return self._to_response(updated)  # type: ignore[arg-type]
            # Bare affirmative with nothing pending yet: re-ask cleanly without overwriting transcripts
            ask_q = resolve_field_definition(form_type, active_field, custom_schema=custom_schema).questions[language_code]
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=active_field,
                pending_confirmation_field=None,
                assistant_message=ask_q,
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint=None,
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        if intent_match.intent == "skip":
            return self._skip_field(
                session_id=session_id,
                row=row,
                field_name=active_field,
                is_demo=effective_demo,
            )

        if intent_match.intent == "ambiguous":
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=active_field,
                pending_confirmation_field=None,
                assistant_message=get_msg("repeat_unclear", language_code),
                fields=fields,
                is_demo=effective_demo,
                pdf_filename=row["pdf_filename"],
                error_hint="ambiguous_input",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        # Competitive TypelessForm-style One-Shot Multi-Field Voice Fill
        if hasattr(self.extractor, "extract_multi_fields"):
            kind_map = self._field_kinds_map(form_type, custom_schema, fields)
            custom_labels = {spec.name: spec.label for spec in custom_schema.fields} if custom_schema else None
            multi = self.extractor.extract_multi_fields(
                form_type=form_type,
                allowed_fields=kind_map,
                transcript=transcript,
                language_code=language_code,
                custom_labels=custom_labels,
            )
            if len(multi) >= 2:
                filled_names: list[str] = []
                summary_parts: list[str] = []
                for m_fname, ext in multi.items():
                    if m_fname not in fields:
                        continue
                    fields[m_fname].value = ext.value
                    fields[m_fname].raw_transcript = ext.preserved_transcript
                    fields[m_fname].source_span = ext.source_span
                    fields[m_fname].source_text = ext.source_text
                    fields[m_fname].confidence = min(confidence, ext.confidence)
                    fields[m_fname].validation_passed = True
                    fields[m_fname].extraction_source = "deterministic"
                    fields[m_fname].error_message = None
                    fields[m_fname].warning_message = ext.warning_message
                    fields[m_fname].status = FieldStatus.NEEDS_CONFIRMATION
                    fields[m_fname].entered_by = self._active_entered_by(row)
                    filled_names.append(m_fname)
                    summary_parts.append(f"{fields[m_fname].label}: {ext.value}")

                if len(filled_names) >= 2:
                    next_field = self._find_next_unpopulated_field(form_type, fields, custom_schema=custom_schema)
                    summary_text = ", ".join(summary_parts)
                    if next_field:
                        next_q = resolve_field_definition(form_type, next_field, custom_schema=custom_schema).questions[language_code]
                        msg = f"Filled {len(filled_names)} details ({summary_text}). {next_q}"
                        state = ConversationState.ASK_QUESTION
                    else:
                        state = ConversationState.REVIEW
                        msg = f"Filled {len(filled_names)} details ({summary_text}). {get_msg('review_ready', language_code)}"
                    updated = self.repo.update_session(
                        session_id,
                        state=state,
                        language_code=language_code,
                        form_type=form_type,
                        current_field=next_field,
                        pending_confirmation_field=None,
                        assistant_message=msg,
                        fields=fields,
                        is_demo=effective_demo,
                        pdf_filename=row["pdf_filename"],
                        custom_schema=custom_schema,
                        error_hint=None,
                    )
                    return self._to_response(updated, multi_filled_fields=filled_names)  # type: ignore[arg-type]

        return self._extract_and_prompt_confirmation(
            session_id=session_id,
            row=row,
            field_name=active_field,
            transcript=transcript,
            confidence=confidence,
            is_demo=effective_demo,
        )

    def confirm_pending_fields(self, session_id: str) -> SessionResponse:
        """Confirm all multi-filled pending fields in one explicit user action."""
        row = self._require_session(session_id)
        form_type: FormType | None = row["form_type"]
        if not form_type:
            raise ValueError("No form selected for this session.")
        fields: dict[str, FieldData] = row["fields"]
        language_code: str = row["language_code"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        for fdata in fields.values():
            if fdata.status == FieldStatus.NEEDS_CONFIRMATION and fdata.value not in (None, ""):
                fdata.status = FieldStatus.CONFIRMED

        next_field = self._find_next_field(form_type, fields, custom_schema=custom_schema)
        if next_field:
            state = ConversationState.ASK_QUESTION
            assistant_message = resolve_field_definition(form_type, next_field, custom_schema=custom_schema).questions[language_code]
        else:
            state = ConversationState.REVIEW
            has_missing = self._has_missing_required(fields)
            assistant_message = get_msg("review_incomplete" if has_missing else "review_ready", language_code)

        updated = self.repo.update_session(
            session_id,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=next_field,
            pending_confirmation_field=None,
            assistant_message=assistant_message,
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=row["pdf_filename"],
            custom_schema=custom_schema,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def update_field_manually(
        self,
        session_id: str,
        field_name: str,
        *,
        value: object,
        raw_transcript: str | None = None,
        confirm: bool = True,
    ) -> SessionResponse:
        row = self._require_session(session_id)
        form_type: FormType | None = row["form_type"]
        if not form_type:
            raise ValueError("No form selected for this session.")
        fields: dict[str, FieldData] = row["fields"]
        if field_name not in fields:
            raise KeyError(f"Field '{field_name}' does not exist in form '{form_type.value}'.")

        language_code: str = row["language_code"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        field_kind = self._field_kind(custom_schema, field_name)
        text_val = "" if value is None else str(value).strip()
        if detect_sensitive_credential(text_val):
            warn_msg = get_sensitive_warning(language_code)
            fields[field_name].error_message = warn_msg
            fields[field_name].validation_passed = False
            fields[field_name].status = FieldStatus.UNCERTAIN
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=row["current_field"],
                pending_confirmation_field=row["pending_confirmation_field"],
                assistant_message=warn_msg,
                fields=fields,
                is_demo=row["is_demo"],
                pdf_filename=row["pdf_filename"],
                custom_schema=custom_schema,
                error_hint="sensitive_credential",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        try:
            extraction = self.extractor.extract_field(
                form_type=form_type,
                field_name=field_name,
                transcript=text_val,
                language_code=language_code,
                field_kind=field_kind,
            )
        except TypeError:
            extraction = self.extractor.extract_field(
                form_type=form_type,
                field_name=field_name,
                transcript=text_val,
                language_code=language_code,
            )
        if not extraction.success:
            fields[field_name].error_message = extraction.error_message
            fields[field_name].validation_passed = False
            fields[field_name].status = FieldStatus.UNCERTAIN
            updated = self.repo.update_session(
                session_id,
                state=row["state"],
                language_code=language_code,
                form_type=form_type,
                current_field=row["current_field"],
                pending_confirmation_field=row["pending_confirmation_field"],
                assistant_message=extraction.error_message or get_msg("repeat_unclear", language_code),
                fields=fields,
                is_demo=row["is_demo"],
                pdf_filename=row["pdf_filename"],
                error_hint="validation_error",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        fields[field_name].value = extraction.value
        fields[field_name].raw_transcript = raw_transcript or text_val
        fields[field_name].source_span = extraction.source_span
        fields[field_name].source_text = extraction.source_text
        fields[field_name].confidence = 1.0
        fields[field_name].validation_passed = True
        fields[field_name].extraction_source = "manual"
        fields[field_name].error_message = None
        fields[field_name].warning_message = extraction.warning_message
        fields[field_name].status = FieldStatus.CONFIRMED if confirm else FieldStatus.NEEDS_CONFIRMATION
        fields[field_name].entered_by = self._active_entered_by(row)

        next_field = row["current_field"]
        state = ConversationState.REVIEW if row["state"] == ConversationState.COMPLETED else row["state"]
        assistant_message = row["assistant_message"]
        pending_conf = row["pending_confirmation_field"]
        pdf_filename = None if row["state"] == ConversationState.COMPLETED else row["pdf_filename"]

        # Advance smoothly if the user manually edited the active question
        if row["current_field"] == field_name or row["pending_confirmation_field"] == field_name:
            upcoming = self._find_next_field(form_type, fields, after_field=field_name, custom_schema=custom_schema)
            if upcoming:
                next_field = upcoming
                pending_conf = None
                state = ConversationState.ASK_QUESTION
                assistant_message = resolve_field_definition(form_type, upcoming, custom_schema=custom_schema).questions[language_code]
            else:
                next_field = None
                pending_conf = None
                state = ConversationState.REVIEW
                has_missing = self._has_missing_required(fields)
                assistant_message = get_msg("review_incomplete" if has_missing else "review_ready", language_code)

        updated = self.repo.update_session(
            session_id,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=next_field,
            pending_confirmation_field=pending_conf,
            assistant_message=assistant_message,
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=pdf_filename,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def move_to_review(self, session_id: str) -> SessionResponse:
        row = self._require_session(session_id)
        language_code = row["language_code"]
        fields: dict[str, FieldData] = row["fields"]
        has_missing = self._has_missing_required(fields)
        msg = get_msg("review_incomplete" if has_missing else "review_ready", language_code)
        updated = self.repo.update_session(
            session_id,
            state=ConversationState.REVIEW,
            language_code=language_code,
            form_type=row["form_type"],
            current_field=None,
            pending_confirmation_field=None,
            assistant_message=msg,
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=row["pdf_filename"],
            error_hint=None,
            extend_expiry=False,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def mark_pdf_completed(
        self,
        session_id: str,
        pdf_filename: str,
        confirmed_fields: dict[str, FieldData] | None = None,
    ) -> SessionResponse:
        row = self._require_session(session_id)
        language_code = row["language_code"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        done_msg = (
            _GRIEVANCE_DONE_MSG.get(language_code, _GRIEVANCE_DONE_MSG["en-IN"])
            if _is_grievance_schema(custom_schema)
            else f"{_THANK_PREFIX.get(language_code, 'Thank you! ')}{get_msg('pdf_completed', language_code)}"
        )
        updated = self.repo.update_session(
            session_id,
            state=ConversationState.COMPLETED,
            language_code=language_code,
            form_type=row["form_type"],
            current_field=None,
            pending_confirmation_field=None,
            assistant_message=done_msg,
            fields=confirmed_fields or row["fields"],
            is_demo=row["is_demo"],
            pdf_filename=pdf_filename,
            error_hint=None,
            extend_expiry=False,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def get_session(self, session_id: str) -> SessionResponse:
        row = self._require_session(session_id)
        return self._to_response(row)

    def apply_ocr_decisions(
        self,
        session_id: str,
        *,
        scan_id: str,
        decisions: list[dict],
    ) -> SessionResponse:
        """Validate and save ONLY explicitly confirmed or corrected server-side OCR candidates."""
        row = self._require_session(session_id)
        form_type: FormType | None = row["form_type"]
        if not form_type:
            raise ValueError("No form selected for this session.")

        scan = self.repo.get_ocr_scan(session_id, scan_id)
        if not scan:
            raise KeyError(f"OCR scan '{scan_id}' not found for this session.")
        if scan["status"] == "expired":
            raise OCRExpiredError("Temporary OCR suggestions expired. Please scan the document again or continue by voice.")
        if scan["status"] != "pending":
            raise ValueError(f"OCR scan is already '{scan['status']}' and cannot be applied.")

        by_cid = {c["candidate_id"]: c for c in scan["candidates"]}
        fields: dict[str, FieldData] = row["fields"]
        language_code: str = row["language_code"]

        conflicts: list[str] = []
        planned_updates: list[tuple[str, dict, object, float, str, str]] = []
        recorded_decisions: list[dict] = []

        for dec in decisions:
            cid = dec["candidate_id"]
            if cid not in by_cid:
                raise KeyError(f"Unknown OCR candidate '{cid}' for scan '{scan_id}'.")
            cand = by_cid[cid]
            action = dec["action"]
            fname = cand["field_name"]

            if fname not in fields:
                raise KeyError(f"Field '{fname}' does not exist in form '{form_type.value}'.")

            if action == "reject":
                recorded_decisions.append(
                    {"candidate_id": cid, "decision_status": "rejected", "decided_value": None}
                )
                continue

            existing = fields[fname]
            cand_raw = (cand["candidate_value"] or "").strip()
            same_confirmed = (
                existing.status == FieldStatus.CONFIRMED
                and existing.value is not None
                and str(existing.value).strip().lower() == cand_raw.lower()
            )
            if (
                existing.status == FieldStatus.CONFIRMED
                and not same_confirmed
                and not dec.get("overwrite_existing", False)
            ):
                conflicts.append(fname)
                continue

            if action == "correct":
                raw_input = (dec.get("corrected_value") or "").strip()
                if not raw_input:
                    raise ValueError(f"A non-empty corrected value is required for '{fname}'.")
                source_type = "manual"
                conf_val = 1.0
                source_text = raw_input
                decision_status = "corrected"
            else:
                raw_input = cand["candidate_value"]
                source_type = "ocr"
                conf_val = float(cand["confidence"])
                source_text = cand["source_snippet"]
                decision_status = "confirmed"

            field_kind = self._field_kind(row.get("custom_schema"), fname)
            try:
                extraction = self.extractor.extract_field(
                    form_type=form_type,
                    field_name=fname,
                    transcript=raw_input,
                    language_code=language_code,
                    field_kind=field_kind,
                )
            except TypeError:
                extraction = self.extractor.extract_field(
                    form_type=form_type,
                    field_name=fname,
                    transcript=raw_input,
                    language_code=language_code,
                )
            if not extraction.success:
                raise ValueError(
                    extraction.error_message
                    or f"Candidate value for '{fname}' failed form validation."
                )

            planned_updates.append(
                (fname, cand, extraction, conf_val, source_type, source_text)
            )
            recorded_decisions.append(
                {
                    "candidate_id": cid,
                    "decision_status": decision_status,
                    "decided_value": str(extraction.value),
                }
            )

        if conflicts:
            raise OCRConflictError(conflicts)

        for fname, cand, extraction, conf_val, source_type, source_text in planned_updates:
            fields[fname].value = extraction.value
            fields[fname].raw_transcript = source_text
            fields[fname].source_span = extraction.source_span
            fields[fname].source_text = extraction.source_text
            fields[fname].confidence = conf_val
            fields[fname].validation_passed = True
            fields[fname].extraction_source = source_type  # type: ignore[assignment]
            fields[fname].error_message = None
            fields[fname].warning_message = extraction.warning_message
            fields[fname].status = FieldStatus.CONFIRMED
            fields[fname].entered_by = self._active_entered_by(row)

        self.repo.record_ocr_decisions(
            session_id=session_id,
            scan_id=scan_id,
            decisions=recorded_decisions,
            mark_scan_completed=True,
        )

        # Invalidate prior PDF if confirmed fields changed after PDF completion.
        pdf_filename = None if (planned_updates and row["state"] == ConversationState.COMPLETED) else row["pdf_filename"]

        next_field = self._find_next_field(form_type, fields, custom_schema=row.get("custom_schema"))
        if next_field:
            state = ConversationState.ASK_QUESTION
            assistant_message = resolve_field_definition(form_type, next_field, custom_schema=row.get("custom_schema")).questions[language_code]
        else:
            state = ConversationState.REVIEW
            has_missing = self._has_missing_required(fields)
            assistant_message = get_msg(
                "review_incomplete" if has_missing else "review_ready",
                language_code,
            )

        updated = self.repo.update_session(
            session_id,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=next_field,
            pending_confirmation_field=None,
            assistant_message=assistant_message,
            fields=fields,
            is_demo=row["is_demo"],
            pdf_filename=pdf_filename,
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def _extract_and_prompt_confirmation(
        self,
        *,
        session_id: str,
        row: dict,
        field_name: str,
        transcript: str,
        confidence: float,
        is_demo: bool,
    ) -> SessionResponse:
        form_type: FormType = row["form_type"]
        language_code: str = row["language_code"]
        fields: dict[str, FieldData] = row["fields"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")
        field_kind = self._field_kind(custom_schema, field_name)

        try:
            extraction = self.extractor.extract_field(
                form_type=form_type,
                field_name=field_name,
                transcript=transcript,
                language_code=language_code,
                field_kind=field_kind,
            )
        except TypeError:
            extraction = self.extractor.extract_field(
                form_type=form_type,
                field_name=field_name,
                transcript=transcript,
                language_code=language_code,
            )
        if not extraction.success:
            fields[field_name].raw_transcript = transcript
            fields[field_name].source_span = extraction.source_span
            fields[field_name].source_text = extraction.source_text
            fields[field_name].confidence = min(confidence, extraction.confidence)
            fields[field_name].validation_passed = False
            fields[field_name].extraction_source = "deterministic"
            fields[field_name].status = FieldStatus.UNCERTAIN
            fields[field_name].error_message = extraction.error_message
            msg = extraction.error_message or get_msg("repeat_unclear", language_code)
            updated = self.repo.update_session(
                session_id,
                state=ConversationState.ASK_QUESTION,
                language_code=language_code,
                form_type=form_type,
                current_field=field_name,
                pending_confirmation_field=None,
                assistant_message=msg,
                fields=fields,
                is_demo=is_demo,
                pdf_filename=row["pdf_filename"],
                error_hint="validation_error",
            )
            return self._to_response(updated)  # type: ignore[arg-type]

        fields[field_name].value = extraction.value
        fields[field_name].raw_transcript = extraction.preserved_transcript
        fields[field_name].source_span = extraction.source_span
        fields[field_name].source_text = extraction.source_text
        fields[field_name].confidence = min(confidence, extraction.confidence)
        fields[field_name].validation_passed = extraction.validation_passed
        fields[field_name].extraction_source = "deterministic"
        fields[field_name].error_message = None
        fields[field_name].warning_message = extraction.warning_message
        fields[field_name].status = FieldStatus.NEEDS_CONFIRMATION
        fields[field_name].entered_by = self._active_entered_by(row)

        fdef = resolve_field_definition(form_type, field_name, custom_schema=custom_schema)
        confirm_msg = fdef.confirm_templates[language_code].format(value=extraction.value)
        if _is_name_field(field_name, fdef.labels.get(language_code, fdef.labels["en-IN"])):
            spell_hint = {
                "en-IN": " Please check the spelling shown on screen—is it spelled right?",
                "te-IN": " దయచేసి స్క్రీన్‌పై ఉన్న స్పెల్లింగ్ సరిగా ఉందో లేదో చూడండి.",
                "hi-IN": " कृपया स्क्रीन पर नाम की स्पेलिंग भी जांच लें।",
            }.get(language_code, " Please check the spelling shown on screen.")
            confirm_msg = f"{confirm_msg}{spell_hint}"

        updated = self.repo.update_session(
            session_id,
            state=ConversationState.CONFIRM,
            language_code=language_code,
            form_type=form_type,
            current_field=field_name,
            pending_confirmation_field=field_name,
            assistant_message=confirm_msg,
            fields=fields,
            is_demo=is_demo,
            pdf_filename=row["pdf_filename"],
            error_hint=None,
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    def _skip_field(
        self,
        *,
        session_id: str,
        row: dict,
        field_name: str,
        is_demo: bool,
    ) -> SessionResponse:
        form_type: FormType = row["form_type"]
        language_code: str = row["language_code"]
        fields: dict[str, FieldData] = row["fields"]
        custom_schema: CustomFormSchema | None = row.get("custom_schema")

        fields[field_name].status = FieldStatus.PENDING
        next_field = self._find_next_field(form_type, fields, after_field=field_name, custom_schema=custom_schema)
        warn = get_msg("skipped_warning", language_code)

        if next_field:
            next_q = resolve_field_definition(form_type, next_field, custom_schema=custom_schema).questions[language_code]
            msg = f"{warn} {next_q}"
            state = ConversationState.ASK_QUESTION
        else:
            msg = f"{warn} {get_msg('review_incomplete', language_code)}"
            state = ConversationState.REVIEW

        updated = self.repo.update_session(
            session_id,
            state=state,
            language_code=language_code,
            form_type=form_type,
            current_field=next_field,
            pending_confirmation_field=None,
            assistant_message=msg,
            fields=fields,
            is_demo=is_demo,
            pdf_filename=row["pdf_filename"],
            custom_schema=custom_schema,
            error_hint="skipped_required_field",
        )
        return self._to_response(updated)  # type: ignore[arg-type]

    @staticmethod
    def _field_kind(custom_schema: CustomFormSchema | None, field_name: str) -> str | None:
        if not custom_schema:
            return None
        for spec in custom_schema.fields:
            if spec.name == field_name:
                return spec.field_kind
        return None

    @staticmethod
    def _field_kinds_map(
        form_type: FormType,
        custom_schema: CustomFormSchema | None,
        fields: dict[str, FieldData],
    ) -> dict[str, str | None]:
        if custom_schema:
            return {spec.name: spec.field_kind for spec in custom_schema.fields if spec.name in fields}
        return {fname: None for fname in fields}

    @staticmethod
    def _find_next_unpopulated_field(
        form_type: FormType,
        fields: dict[str, FieldData],
        custom_schema: CustomFormSchema | None = None,
    ) -> str | None:
        ordered = [f.name for f in resolve_form_definition(form_type, custom_schema=custom_schema).fields]
        for fname in ordered:
            if fields[fname].status in (FieldStatus.EMPTY, FieldStatus.PENDING, FieldStatus.UNCERTAIN):
                return fname
        return None

    @staticmethod
    def _is_field_conditionally_skipped(field_name: str, fields: dict[str, FieldData]) -> bool:
        """Skip fields that do not apply given earlier answers (e.g. Aadhaar number on new Enrolment)."""
        fdata = fields.get(field_name)
        label_low = ((fdata.label if fdata else "") or field_name).lower()
        # Check purpose field: if 'enrolment'/'new' and not 'update', Aadhaar number is not applicable
        for fn, fd in fields.items():
            if "purpose" in fn.lower() or "purpose" in (fd.label or "").lower():
                pval = str(fd.value or "").lower()
                if ("enrol" in pval or "new" in pval) and "update" not in pval:
                    if "aadhaar" in label_low or "aadhaar" in field_name.lower():
                        return True
            if "basis" in fn.lower() or "basis" in (fd.label or "").lower():
                bval = str(fd.value or "").lower()
                if "document" in bval and "hof" not in bval and "family" not in bval:
                    if "relationship" in label_low or "hof" in label_low:
                        return True
        return False

    @classmethod
    def _find_next_field(
        cls,
        form_type: FormType,
        fields: dict[str, FieldData],
        after_field: str | None = None,
        custom_schema: CustomFormSchema | None = None,
    ) -> str | None:
        ordered = [f.name for f in resolve_form_definition(form_type, custom_schema=custom_schema).fields]
        start_idx = 0
        if after_field and after_field in ordered:
            start_idx = ordered.index(after_field) + 1

        # First look forward from after_field
        for fname in ordered[start_idx:]:
            if fields[fname].status != FieldStatus.CONFIRMED and not cls._is_field_conditionally_skipped(fname, fields):
                return fname
        # Then wrap around for any skipped/pending fields
        for fname in ordered[:start_idx]:
            if fields[fname].status != FieldStatus.CONFIRMED and not cls._is_field_conditionally_skipped(fname, fields):
                return fname
        return None

    @classmethod
    def _has_missing_required(cls, fields: dict[str, FieldData]) -> bool:
        return any(
            f.required
            and not cls._is_field_conditionally_skipped(fname, fields)
            and (f.value is None or f.value == "" or f.status in (FieldStatus.EMPTY, FieldStatus.PENDING, FieldStatus.UNCERTAIN))
            for fname, f in fields.items()
        )

    def _require_session(self, session_id: str) -> dict:
        row = self.repo.get_session(session_id)
        if not row:
            raise KeyError(f"Session '{session_id}' not found.")
        return row

    @staticmethod
    def _active_entered_by(row: dict) -> str:
        assistance = row.get("assistance")
        if assistance and getattr(assistance, "assistance_mode", "self") == "assisted":
            return "assisted_helper"
        return "citizen"

    @staticmethod
    def _to_response(row: dict, *, multi_filled_fields: list[str] | None = None) -> SessionResponse:
        fields: dict[str, FieldData] = row["fields"]
        required_fields = [f for f in fields.values() if f.required]
        total_required = len(required_fields)
        completed_count = sum(
            1
            for f in required_fields
            if f.value is not None and f.value != "" and f.status in (FieldStatus.CONFIRMED, FieldStatus.NEEDS_CONFIRMATION)
        )
        missing_fields = [
            f.field_name
            for f in fields.values()
            if f.required and (f.value is None or f.value == "" or f.status in (FieldStatus.EMPTY, FieldStatus.PENDING))
        ]
        uncertain_fields = [
            f.field_name
            for f in fields.values()
            if f.status in (FieldStatus.UNCERTAIN, FieldStatus.NEEDS_CONFIRMATION)
        ]
        progress_percent = int(round((completed_count / total_required) * 100)) if total_required else 0
        is_ready = bool(total_required > 0 and len(missing_fields) == 0 and all(f.status == FieldStatus.CONFIRMED for f in required_fields))

        return SessionResponse(
            session_id=row["session_id"],
            state=row["state"],
            language_code=row["language_code"],
            form_type=row["form_type"],
            current_field=row["current_field"],
            pending_confirmation_field=row["pending_confirmation_field"],
            assistant_message=row["assistant_message"],
            fields=fields,
            progress_percent=progress_percent,
            completed_count=completed_count,
            total_required=total_required,
            missing_fields=missing_fields,
            uncertain_fields=uncertain_fields,
            is_ready_for_pdf=is_ready,
            is_demo=row["is_demo"],
            pdf_filename=row["pdf_filename"],
            custom_schema=row.get("custom_schema"),
            multi_filled_fields=multi_filled_fields or [],
            recommended_action=row.get("recommended_action", "none"),
            assistance=row.get("assistance") or AssistanceMetadata(),
            error_hint=row["error_hint"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            expires_at=row.get("expires_at"),
        )
