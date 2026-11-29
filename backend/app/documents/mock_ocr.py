"""Deterministic Demo/Mock OCR provider returning minimized form-field fixtures."""

from __future__ import annotations

from app.documents.base import (
    DocumentOCRProvider,
    OCRBlock,
    OCRExtractedCandidate,
    OCRInput,
    OCRResult,
)
from app.forms.locales import MOCK_OCR_EXTRA, REGIONAL_LANGUAGES
from app.models import FormType

# Strictly minimized form-field fixtures (never bank account numbers, balances, or diagnoses).
_MOCK_FIXTURES: dict[tuple[FormType, str], dict] = {
    (FormType.PENSION, "te-IN"): {
        "document_kind": "utility_bill",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="లక్ష్మి దేవి",
                source_snippet="పేరు: లక్ష్మి దేవి",
                confidence=0.94,
                bbox=(0.12, 0.18, 0.42, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="ఇంటి నంబర్ 4-12, గాంధీ నగర్, వరంగల్",
                source_snippet="చిరునామా: ఇంటి నంబర్ 4-12, గాంధీ నగర్, వరంగల్",
                confidence=0.91,
                bbox=(0.12, 0.28, 0.65, 0.08),
            ),
            OCRExtractedCandidate(
                field_name="district",
                candidate_value="వరంగల్",
                source_snippet="జిల్లా: వరంగల్",
                confidence=0.95,
                bbox=(0.12, 0.39, 0.30, 0.05),
            ),
        ),
    },
    (FormType.PENSION, "hi-IN"): {
        "document_kind": "utility_bill",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="लक्ष्मी देवी",
                source_snippet="नाम: लक्ष्मी देवी",
                confidence=0.94,
                bbox=(0.12, 0.18, 0.42, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="मकान नंबर 4-12, गांधी नगर, वारंगल",
                source_snippet="पता: मकान नंबर 4-12, गांधी नगर, वारंगल",
                confidence=0.90,
                bbox=(0.12, 0.28, 0.65, 0.08),
            ),
            OCRExtractedCandidate(
                field_name="district",
                candidate_value="वारंगल",
                source_snippet="जिला: वारंगल",
                confidence=0.95,
                bbox=(0.12, 0.39, 0.30, 0.05),
            ),
        ),
    },
    (FormType.PENSION, "en-IN"): {
        "document_kind": "passbook",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="Lakshmi Devi",
                source_snippet="Name: Lakshmi Devi",
                confidence=0.94,
                bbox=(0.12, 0.18, 0.42, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="House No 4-12, Gandhi Nagar, Warangal",
                source_snippet="Address: House No 4-12, Gandhi Nagar, Warangal",
                confidence=0.89,
                bbox=(0.12, 0.28, 0.65, 0.08),
            ),
            OCRExtractedCandidate(
                field_name="district",
                candidate_value="Warangal",
                source_snippet="District: Warangal",
                confidence=0.95,
                bbox=(0.12, 0.39, 0.30, 0.05),
            ),
            OCRExtractedCandidate(
                field_name="contact_number",
                candidate_value="9848012345",
                source_snippet="Mobile: 9848012345",
                confidence=0.82,
                bbox=(0.12, 0.48, 0.36, 0.05),
            ),
        ),
    },
    (FormType.HOSPITAL, "te-IN"): {
        "document_kind": "opd_slip",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="రాము నాయక్",
                source_snippet="రోగి పేరు: రాము నాయక్",
                confidence=0.93,
                bbox=(0.10, 0.20, 0.44, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="age",
                candidate_value="62",
                source_snippet="వయస్సు: 62",
                confidence=0.90,
                bbox=(0.60, 0.20, 0.20, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="contact_number",
                candidate_value="9876543210",
                source_snippet="ఫోన్: 9876543210",
                confidence=0.88,
                bbox=(0.10, 0.30, 0.38, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="రామనగర్ కాలనీ, నల్గొండ",
                source_snippet="చిరునామా: రామనగర్ కాలనీ, నల్గొండ",
                confidence=0.86,
                bbox=(0.10, 0.40, 0.62, 0.07),
            ),
        ),
    },
    (FormType.HOSPITAL, "hi-IN"): {
        "document_kind": "opd_slip",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="रामू नायक",
                source_snippet="रोगी का नाम: रामू नायक",
                confidence=0.93,
                bbox=(0.10, 0.20, 0.44, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="age",
                candidate_value="62",
                source_snippet="उम्र: 62",
                confidence=0.91,
                bbox=(0.60, 0.20, 0.20, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="contact_number",
                candidate_value="9876543210",
                source_snippet="मोबाइल: 9876543210",
                confidence=0.88,
                bbox=(0.10, 0.30, 0.38, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="रामनगर कॉलोनी, नलगोंडा",
                source_snippet="पता: रामनगर कॉलोनी, नलगोंडा",
                confidence=0.86,
                bbox=(0.10, 0.40, 0.62, 0.07),
            ),
        ),
    },
    (FormType.HOSPITAL, "en-IN"): {
        "document_kind": "opd_slip",
        "candidates": (
            OCRExtractedCandidate(
                field_name="full_name",
                candidate_value="Ramu Naik",
                source_snippet="Patient Name: Ramu Naik",
                confidence=0.93,
                bbox=(0.10, 0.20, 0.44, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="age",
                candidate_value="62",
                source_snippet="Age: 62",
                confidence=0.91,
                bbox=(0.60, 0.20, 0.20, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="contact_number",
                candidate_value="9876543210",
                source_snippet="Phone: 9876543210",
                confidence=0.88,
                bbox=(0.10, 0.30, 0.38, 0.06),
            ),
            OCRExtractedCandidate(
                field_name="address",
                candidate_value="Ramnagar Colony, Nalgonda",
                source_snippet="Address: Ramnagar Colony, Nalgonda",
                confidence=0.86,
                bbox=(0.10, 0.40, 0.62, 0.07),
            ),
        ),
    },
}


class MockDocumentOCRProvider(DocumentOCRProvider):
    """Offline deterministic OCR mock returning only form-relevant helper suggestions."""

    provider_name = "demo-mock-ocr"
    is_demo = True

    async def extract(self, doc: OCRInput) -> OCRResult:
        supported_langs = ("te-IN", "hi-IN", "en-IN", *REGIONAL_LANGUAGES)
        lang = doc.language_code if doc.language_code in supported_langs else "en-IN"
        if (doc.form_type, lang) in _MOCK_FIXTURES:
            fixture = _MOCK_FIXTURES[(doc.form_type, lang)]
            candidates = fixture["candidates"]
            doc_kind = doc.demo_sample_id or fixture["document_kind"]
        elif (doc.form_type, lang) in MOCK_OCR_EXTRA:
            extra = MOCK_OCR_EXTRA[(doc.form_type, lang)]
            candidates = tuple(OCRExtractedCandidate(**item) for item in extra["candidates"])
            doc_kind = doc.demo_sample_id or extra["document_kind"]
        else:
            fixture = _MOCK_FIXTURES[(FormType.PENSION, "en-IN")]
            candidates = fixture["candidates"]
            doc_kind = doc.demo_sample_id or fixture["document_kind"]

        demo_ref_block = OCRBlock(
            text=(
                "Slip ID: OPD-2026-4418"
                if doc.form_type == FormType.HOSPITAL
                else "ID / Ref No: PB-2026-0418"
            ),
            confidence=0.96,
            bbox=(0.56, 0.08, 0.36, 0.06),
        )
        demo_issued_block = OCRBlock(
            text="Issued Date: 14-05-2023",
            confidence=0.94,
            bbox=(0.08, 0.72, 0.36, 0.06),
        )

        return OCRResult(
            provider=self.provider_name,
            is_demo=True,
            language_code=lang,
            document_kind=doc_kind,
            candidates=candidates,
            blocks=(demo_ref_block, demo_issued_block),
            warnings=(
                "Demo OCR suggestions require explicit citizen confirmation before saving.",
            ),
        )
