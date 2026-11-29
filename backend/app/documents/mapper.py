"""Deterministic OCR-to-schema field mapper and conflict detector."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.documents.base import OCRExtractedCandidate, OCRResult
from app.forms.definitions import (
    resolve_field_definition,
    resolve_form_definition,
)
from app.forms.extractor import DeterministicExtractor
from app.models import CustomFormSchema, FieldData, FieldStatus, FormType
from app.security_guard import detect_sensitive_credential, get_sensitive_warning


_CORNER_WORDS = {
    "en-IN": {
        "top_left": "top-left corner",
        "top_right": "top-right corner",
        "top": "top area of your document",
        "mid_left": "left side",
        "mid_right": "right side",
        "middle": "middle of your document",
        "bottom_left": "bottom-left corner",
        "bottom_right": "bottom-right corner",
        "bottom": "bottom area of your document",
        "issued_date_label": "Issued Date",
        "id_number_label": "Certificate / ID Number",
        "authority_label": "Issuing Authority / Office Stamp",
        "issued_date_explain": "In the {where}, the date shown above the red line ({snippet}) is your Issued or Valid Date.",
        "id_number_explain": "In the {where}, the code or digits above the red line ({snippet}) show your Certificate or ID Number.",
        "authority_explain": "In the {where}, ({snippet}) indicates the Issuing Office, Verifier, or Authority stamp.",
    },
    "te-IN": {
        "top_left": "పై ఎడమ మూలలో",
        "top_right": "పై కుడి మూలలో",
        "top": "మీ పత్రం పై భాగంలో",
        "mid_left": "ఎడమ వైపున",
        "mid_right": "కుడి వైపున",
        "middle": "మీ పత్రం మధ్య భాగంలో",
        "bottom_left": "క్రింది ఎడమ మూలలో",
        "bottom_right": "క్రింది కుడి మూలలో",
        "bottom": "మీ పత్రం క్రింది భాగంలో",
        "issued_date_label": "జారీ చేసిన తేదీ (Issued Date)",
        "id_number_label": "సర్టిఫికెట్ / ఐడి నంబర్",
        "authority_label": "జారీ చేసిన అధికారి / కార్యాలయ ముద్ర",
        "issued_date_explain": "{where} ఎరుపు గీత పైభాగంలో ఉన్న తేదీ ({snippet}) మీ పత్రం జారీ చేయబడిన తేదీ.",
        "id_number_explain": "{where} ఎరుపు గీత పైభాగంలో ఉన్న నంబర్ ({snippet}) మీ సర్టిఫికెట్ లేదా ఐడి నంబర్.",
        "authority_explain": "{where} ({snippet}) ఈ పత్రాన్ని జారీ చేసిన కార్యాలయం లేదా అధికారి వివరాలు.",
    },
    "hi-IN": {
        "top_left": "ऊपरी बाएँ कोने में",
        "top_right": "ऊपरी दाएँ कोने में",
        "top": "दस्तावेज़ के ऊपरी हिस्से में",
        "mid_left": "बाईं तरफ़",
        "mid_right": "दाईं तरफ़",
        "middle": "दस्तावेज़ के बीच वाले हिस्से में",
        "bottom_left": "निचले बाएँ कोने में",
        "bottom_right": "निचले दाएँ कोने में",
        "bottom": "दस्तावेज़ के निचले हिस्से में",
        "issued_date_label": "जारी करने की तिथि (Issued Date)",
        "id_number_label": "प्रमाणपत्र / आईडी नंबर",
        "authority_label": "जारीकर्ता अधिकारी / मुहर",
        "issued_date_explain": "{where} लाल रेखा के ऊपर लिखी तिथि ({snippet}) दस्तावेज़ जारी होने की तारीख है।",
        "id_number_explain": "{where} लाल रेखा के ऊपर लिखा नंबर ({snippet}) आपका प्रमाणपत्र या आईडी नंबर है।",
        "authority_explain": "{where} ({snippet}) इस दस्तावेज़ को जारी करने वाले अधिकारी या कार्यालय का विवरण है।",
    },
}

_REGION_WORDS = {
    "en-IN": {
        "top": "near the top of your document",
        "middle": "in the middle of your document",
        "bottom": "near the bottom of your document",
        "box_explain": "In the {where}, look right above the red line: this is your {label} — {value}.",
        "nobox_explain": "Look right above the red marker: this shows your {label} — {value}.",
        "other_label": "Document Reference / Note",
        "other_box_explain": "In the {where}, the text above the red line ({snippet}) is a document reference or note.",
        "other_nobox_explain": "This line is a document reference or note ({snippet}), not needed for this form question.",
    },
    "te-IN": {
        "top": "మీ కాగితం పై భాగంలో",
        "middle": "మీ కాగితం మధ్య భాగంలో",
        "bottom": "మీ కాగితం క్రింది భాగంలో",
        "box_explain": "{where} ఎరుపు గీత పైన కనిపిస్తున్నది మీ {label}: {value}.",
        "nobox_explain": "ఎరుపు గీత పైన ఉన్న సమాచారం మీ {label}: {value}.",
        "other_label": "పత్రం రిఫరెన్స్ / గమనిక",
        "other_box_explain": "{where} ఎరుపు గీత పైన ఉన్న సమాచారం ({snippet}) పత్రం నంబర్ లేదా గమనిక.",
        "other_nobox_explain": "ఈ లైన్ ({snippet}) పత్రం రిఫరెన్స్ మాత్రమే, ఫారం ప్రశ్నకు అవసరం లేదు.",
    },
    "hi-IN": {
        "top": "आपके कागज़ के ऊपरी हिस्से में",
        "middle": "आपके कागज़ के बीच वाले हिस्से में",
        "bottom": "आपके कागज़ के निचले हिस्से में",
        "box_explain": "{where} लाल रेखा के ऊपर लिखा विवरण आपका {label} है: {value}।",
        "nobox_explain": "लाल निशान के ऊपर लिखा विवरण आपका {label} है: {value}।",
        "other_label": "दस्तावेज़ संख्या / नोट",
        "other_box_explain": "{where} लाल रेखा के ऊपर की जानकारी ({snippet}) केवल दस्तावेज़ का विवरण है।",
        "other_nobox_explain": "यह पंक्ति ({snippet}) केवल दस्तावेज़ का संदर्भ है।",
    },
    "ta-IN": {
        "top": "ஆவணத்தின் மேல் பகுதியில்",
        "middle": "ஆவணத்தின் நடுப்பகுதியில்",
        "bottom": "ஆவணத்தின் கீழ் பகுதியில்",
        "box_explain": "{where} சிவப்புக் கோட்டின் கீழ் உள்ள தகவல் உங்கள் {label}: {value}.",
        "nobox_explain": "சிவப்பு அடையாளத்தின் கீழ் உள்ள தகவல் உங்கள் {label}: {value}.",
        "other_label": "ஆவணக் குறிப்பு / எண்",
        "other_box_explain": "{where} சிவப்புப் பெட்டியில் உள்ள ({snippet}) ஆவணக் குறிப்பு மட்டுமே.",
        "other_nobox_explain": "இந்த வரி ({snippet}) ஆவணக் குறிப்பு மட்டுமே.",
    },
    "kn-IN": {
        "top": "ದಾಖಲೆಯ ಮೇಲ್ಭಾಗದಲ್ಲಿ",
        "middle": "ದಾಖಲೆಯ ಮಧ್ಯಭಾಗದಲ್ಲಿ",
        "bottom": "ದಾಖಲೆಯ ಕೆಳಭಾಗದಲ್ಲಿ",
        "box_explain": "{where} ಕೆಂಪು ಗೆರೆಯ ಕೆಳಗಿರುವ ಮಾಹಿತಿ ನಿಮ್ಮ {label}: {value}.",
        "nobox_explain": "ಕೆಂಪು ಗುರುತಿನ ಕೆಳಗಿರುವ ಮಾಹಿತಿ ನಿಮ್ಮ {label}: {value}.",
        "other_label": "ದಾಖಲೆ ಸಂಖ್ಯೆ / ಟಿಪ್ಪಣಿ",
        "other_box_explain": "{where} ಕೆಂಪು ಬಾಕ್ಸ್‌ನಲ್ಲಿರುವ ಮಾಹಿತಿ ({snippet}) ಕೇವಲ ದಾಖಲೆಯ ಉಲ್ಲೇಖವಾಗಿದೆ.",
        "other_nobox_explain": "ಈ ಸಾಲು ({snippet}) ಕೇವಲ ದಾಖಲೆಯ ಉಲ್ಲೇಖವಾಗಿದೆ.",
    },
    "ml-IN": {
        "top": "രേഖയുടെ മുകൾ ഭാഗത്ത്",
        "middle": "രേഖയുടെ നടുവിൽ",
        "bottom": "രേഖയുടെ താഴെ ഭാഗത്ത്",
        "box_explain": "{where} ചുവന്ന വരയ്ക്ക് താഴെയുള്ള വിവരം നിങ്ങളുടെ {label} ആണ്: {value}.",
        "nobox_explain": "ചുവന്ന അടയാളത്തിന് താഴെയുള്ള വിവരം നിങ്ങളുടെ {label} ആണ്: {value}.",
        "other_label": "രേഖ നമ്പർ / കുറിപ്പ്",
        "other_box_explain": "{where} ചുവന്ന ബോക്സിലെ വിവരം ({snippet}) ഒരു രേഖാ റഫറൻസ് മാത്രമാണ്.",
        "other_nobox_explain": "ഈ വരി ({snippet}) ഒരു രേഖാ റഫറൻസ് മാത്രമാണ്.",
    },
    "bn-IN": {
        "top": "কাগজের উপরের অংশে",
        "middle": "কাগজের মাঝের অংশে",
        "bottom": "কাগজের নিচের অংশে",
        "box_explain": "{where} লাল দাগের নিচে লেখা তথ্যটি হলো আপনার {label}: {value}।",
        "nobox_explain": "লাল চিহ্নের নিচে লেখা তথ্যটি হলো আপনার {label}: {value}।",
        "other_label": "নথির নম্বর / টীকা",
        "other_box_explain": "{where} লাল বক্সের লেখাটি ({snippet}) শুধুমাত্র নথির একটি তথ্য।",
        "other_nobox_explain": "এই লাইনটি ({snippet}) শুধুমাত্র নথির একটি তথ্য।",
    },
    "mr-IN": {
        "top": "कागदाच्या वरच्या भागात",
        "middle": "कागदाच्या मधल्या भागात",
        "bottom": "कागदाच्या खालच्या भागात",
        "box_explain": "{where} लाल रेषेखाली लिहिलेली माहिती तुमचे {label} आहे: {value}.",
        "nobox_explain": "लाल चिन्हाखाली लिहिलेली माहिती तुमचे {label} आहे: {value}.",
        "other_label": "कागदपत्र क्रमांक / टीप",
        "other_box_explain": "{where} लाल चौकटीतील माहिती ({snippet}) फक्त कागदपत्राचा संदर्भ आहे.",
        "other_nobox_explain": "ही ओळ ({snippet}) फक्त कागदपत्राचा संदर्भ आहे.",
    },
    "gu-IN": {
        "top": "દસ્તાવેજના ઉપરના ભાગમાં",
        "middle": "દસ્તાવેજના વચ્ચેના ભાગમાં",
        "bottom": "દસ્તાવેજના નીચેના ભાગમાં",
        "box_explain": "{where} લાલ રેખાની નીચેની માહિતી તમારું {label} છે: {value}.",
        "nobox_explain": "લાલ નિશાની નીચેની માહિતી તમારું {label} છે: {value}.",
        "other_label": "દસ્તાવેજ નંબર / નોંધ",
        "other_box_explain": "{where} લાલ બોક્સમાં ({snippet}) માત્ર દસ્તાવેજનો સંદર્ભ છે.",
        "other_nobox_explain": "આ લાઇન ({snippet}) માત્ર દસ્તાવેજનો સંદર્ભ છે.",
    },
    "pa-IN": {
        "top": "ਕਾਗਜ਼ ਦੇ ਉੱਪਰਲੇ ਹਿੱਸੇ ਵਿੱਚ",
        "middle": "ਕਾਗਜ਼ ਦੇ ਵਿਚਕਾਰ",
        "bottom": "ਕਾਗਜ਼ ਦੇ ਹੇਠਲੇ ਹਿੱਸੇ ਵਿੱਚ",
        "box_explain": "{where} ਲਾਲ ਲਕੀਰ ਦੇ ਹੇਠਾਂ ਲਿਖੀ ਜਾਣਕਾਰੀ ਤੁਹਾਡਾ {label} ਹੈ: {value}।",
        "nobox_explain": "ਲਾਲ ਨਿਸ਼ਾਨ ਦੇ ਹੇਠਾਂ ਲਿਖੀ ਜਾਣਕਾਰੀ ਤੁਹਾਡਾ {label} ਹੈ: {value}।",
        "other_label": "ਦਸਤਾਵੇਜ਼ ਨੰਬਰ / ਨੋਟ",
        "other_box_explain": "{where} ਲਾਲ ਬਕਸੇ ਵਿੱਚ ({snippet}) ਸਿਰਫ਼ ਦਸਤਾਵੇਜ਼ ਦਾ ਹਵਾਲਾ ਹੈ।",
        "other_nobox_explain": "ਇਹ ਲਾਈਨ ({snippet}) ਸਿਰਫ਼ ਦਸਤਾਵੇਜ਼ ਦਾ ਹਵਾਲਾ ਹੈ।",
    },
    "or-IN": {
        "top": "କାଗଜର ଉପର ଭାଗରେ",
        "middle": "କାଗଜର ମଝି ଭାଗରେ",
        "bottom": "କାଗଜର ତଳ ଭାଗରେ",
        "box_explain": "{where} ଲାଲ୍ ଗାର ତଳେ ଥିବା ତଥ୍ୟ ଆପଣଙ୍କର {label}: {value}।",
        "nobox_explain": "ଲାଲ୍ ଚିହ୍ନ ତଳେ ଥିବା ତଥ୍ୟ ଆପଣଙ୍କର {label}: {value}।",
        "other_label": "କାଗଜପତ୍ର ନମ୍ବର / ଟିପ୍ପଣୀ",
        "other_box_explain": "{where} ଲାଲ୍ ବାକ୍ସ ଭିତରେ ({snippet}) କେବଳ କାଗଜପତ୍ରର ସୂଚନା ଅଛି।",
        "other_nobox_explain": "ଏହି ଧାଡ଼ି ({snippet}) କେବଳ କାଗଜପତ୍ରର ସୂଚନା ଅଟେ।",
    },
    "as-IN": {
        "top": "কাগজখনৰ ওপৰৰ অংশত",
        "middle": "কাগজখনৰ মাজৰ অংশত",
        "bottom": "কাগজখনৰ তলৰ অংশত",
        "box_explain": "{where} ৰঙা ৰেখাৰ তলত থকা তথ্যটো আপোনাৰ {label}: {value}।",
        "nobox_explain": "ৰঙা চিহ্নৰ তলত থকা তথ্যটো আপোনাৰ {label}: {value}।",
        "other_label": "নথিৰ নম্বৰ / টোকা",
        "other_box_explain": "{where} ৰঙা বাকচত ({snippet}) কেৱল নথিৰ তথ্য আছে।",
        "other_nobox_explain": "এই শাৰীটো ({snippet}) কেৱল নথিৰ তথ্য।",
    },
    "ur-IN": {
        "top": "دستاویز کے اوپری حصے میں",
        "middle": "دستاویز کے درمیانی حصے میں",
        "bottom": "دستاویز کے نچلے حصے میں",
        "box_explain": "{where} سرخ لکیر کے نیچے دی گئی معلومات آپ کا {label} ہے: {value}۔",
        "nobox_explain": "سرخ نشان کے نیچے دی گئی معلومات آپ کا {label} ہے: {value}۔",
        "other_label": "دستاویز نمبر / نوٹ",
        "other_box_explain": "{where} سرخ خانے میں ({snippet}) صرف دستاویز کا حوالہ ہے۔",
        "other_nobox_explain": "یہ سطر ({snippet}) صرف دستاویز کا حوالہ ہے۔",
    },
}


def describe_bbox_location(
    bbox: tuple[float, float, float, float] | None,
    language_code: str,
) -> str | None:
    """Return a gentle 2D corner/region phrase describing where text sits above the red line."""
    if not bbox:
        return None
    corner_tbl = _CORNER_WORDS.get(language_code, _CORNER_WORDS["en-IN"])
    tpl = _REGION_WORDS.get(language_code, _REGION_WORDS["en-IN"])

    x_center = float(bbox[0]) + float(bbox[2]) * 0.5
    y_center = float(bbox[1]) + float(bbox[3]) * 0.5

    v_zone = "top" if y_center < 0.34 else ("middle" if y_center < 0.67 else "bottom")
    h_zone = "left" if x_center < 0.38 else ("right" if x_center > 0.62 else "center")

    if language_code in _CORNER_WORDS:
        if v_zone == "top" and h_zone in ("left", "right"):
            return corner_tbl[f"top_{h_zone}"]
        if v_zone == "bottom" and h_zone in ("left", "right"):
            return corner_tbl[f"bottom_{h_zone}"]
        if v_zone == "middle" and h_zone in ("left", "right"):
            return corner_tbl[f"mid_{h_zone}"]
        return corner_tbl[v_zone]

    return tpl[v_zone]


def _classify_highlight_block(
    text: str,
    where: str | None,
    language_code: str,
) -> tuple[str, str]:
    """Give citizen-friendly corner/red-line explanations for ID numbers, issued dates, and notes."""
    tpl = _REGION_WORDS.get(language_code, _REGION_WORDS["en-IN"])
    corner_tbl = _CORNER_WORDS.get(language_code, _CORNER_WORDS["en-IN"])
    low = text.lower()
    snippet = text[:90]
    place = where or corner_tbl["middle"]

    is_issued_date = bool(
        re.search(
            r"(issued\s*(?:on|date)?|issue\s*date|date\s*of\s*issue|valid\s*(?:from|till|upto|to)|dated|"
            r"doi\b|జారీ\s*తేదీ|जारी\s*(?:तिथि|दिनांक)|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b)",
            low,
        )
    )
    is_id_number = bool(
        re.search(
            r"(certificate|cert\.?|registration|reg\.?\s*no|roll\s*no|application\s*no|aadhaar|aadhar|"
            r"uidai|epic|voter|pan\b|folio|\bid\b|\bref\b|\bslip\b|\bno\.?\b|\bnumber\b|card|passbook|pb-|opd-|"
            r"సర్టిఫికెట్|నంబర్|సంఖ్య|प्रमाणपत्र|पंजीकरण|संख्या)",
            low,
        )
    )
    is_authority = bool(
        re.search(
            r"(tehsildar|tahsildar|registrar|issuing\s+authority|issued\s+by|verified\s+by|"
            r"municipal|panchayat|collector|revenue|doctor|officer|seal|stamp|signature)",
            low,
        )
    )

    if is_issued_date:
        return (
            corner_tbl["issued_date_label"],
            corner_tbl["issued_date_explain"].format(where=place, snippet=snippet),
        )
    if is_id_number:
        return (
            corner_tbl["id_number_label"],
            corner_tbl["id_number_explain"].format(where=place, snippet=snippet),
        )
    if is_authority:
        return (
            corner_tbl.get("authority_label", "Issuing Authority / Stamp"),
            corner_tbl.get("authority_explain", "{where}: {snippet}").format(where=place, snippet=snippet),
        )
    expl = (
        tpl["other_box_explain"].format(where=where, snippet=snippet)
        if where
        else tpl["other_nobox_explain"].format(snippet=snippet)
    )
    return tpl["other_label"], expl


def build_candidate_voice_explanation(
    *,
    field_label: str,
    candidate_value: str,
    bbox: tuple[float, float, float, float] | None,
    language_code: str,
) -> tuple[str | None, str]:
    """Generate a citizen-friendly red-box/line explanation in the active language."""
    tpl = _REGION_WORDS.get(language_code, _REGION_WORDS["en-IN"])
    where = describe_bbox_location(bbox, language_code)
    if where:
        return where, tpl["box_explain"].format(where=where, label=field_label, value=candidate_value)
    return None, tpl["nobox_explain"].format(label=field_label, value=candidate_value)


@dataclass(frozen=True)
class MappedHighlight:
    """Non-form reference block surfaced cleanly with red-box voice explanation."""

    highlight_id: str
    label: str
    text_snippet: str
    bbox: tuple[float, float, float, float] | None
    region_hint: str | None
    voice_explanation: str


@dataclass(frozen=True)
class MappedCandidate:
    """Server-validated OCR candidate enriched with conflict metadata."""

    field_name: str
    field_label: str
    candidate_value: str
    source_snippet: str
    confidence: float
    bbox: tuple[float, float, float, float] | None
    validation_passed: bool
    validation_error: str | None
    existing_status: FieldStatus
    existing_value: object
    existing_confirmed_conflict: bool
    region_hint: str | None = None
    voice_explanation: str = ""


@dataclass(frozen=True)
class MappedOCRPackage:
    """Result of deterministically mapping OCR output onto a form session."""

    document_kind: str
    candidates: tuple[MappedCandidate, ...]
    warnings: tuple[str, ...]
    aadhaar_marker_detected: bool = False
    sensitive_credential_detected: bool = False
    unmapped_highlights: tuple[MappedHighlight, ...] = ()


class DocumentFieldMapper:
    """Maps raw/provider OCR candidates strictly onto active Pension/Hospital schemas."""

    def __init__(self, extractor: DeterministicExtractor | None = None) -> None:
        self.extractor = extractor or DeterministicExtractor()

    def map_result(
        self,
        *,
        ocr_result: OCRResult,
        form_type: FormType,
        language_code: str,
        existing_fields: dict[str, FieldData],
        custom_schema: CustomFormSchema | None = None,
    ) -> MappedOCRPackage:
        form_def = resolve_form_definition(form_type, language_code=language_code, custom_schema=custom_schema)
        allowed_fields = {f.name for f in form_def.fields}
        warnings = list(ocr_result.warnings)

        # Flag and discard genuinely sensitive credentials (Debit/ATM/UPI PINs, CVV, OTP, passwords),
        # while allowing Aadhaar / ID cards and regular civic documents to assist form filling.
        combined_text_parts = [
            *(b.text for b in ocr_result.blocks),
            *(f"{c.source_snippet} {c.candidate_value}" for c in ocr_result.candidates),
        ]
        if any(detect_sensitive_credential(part) for part in combined_text_parts):
            return MappedOCRPackage(
                document_kind=ocr_result.document_kind,
                candidates=(),
                warnings=(get_sensitive_warning(language_code),),
                aadhaar_marker_detected=False,
                sensitive_credential_detected=True,
            )

        raw_candidates: list[OCRExtractedCandidate] = list(ocr_result.candidates)
        if not raw_candidates and ocr_result.blocks:
            raw_candidates = self._extract_from_blocks(
                blocks_text="\n".join(b.text for b in ocr_result.blocks if b.text),
                form_type=form_type,
                language_code=language_code,
                allowed_fields=allowed_fields,
            )

        mapped: list[MappedCandidate] = []
        seen_fields: set[str] = set()
        for item in raw_candidates:
            target_fname = item.field_name
            if target_fname not in allowed_fields and form_type == FormType.CUSTOM:
                if target_fname == "full_name" and "applicant_name" in allowed_fields:
                    target_fname = "applicant_name"
                elif target_fname == "contact_number":
                    for candidate_fname in allowed_fields:
                        if "phone" in candidate_fname or "mobile" in candidate_fname or "contact" in candidate_fname:
                            target_fname = candidate_fname
                            break
            if target_fname not in allowed_fields or target_fname in seen_fields:
                continue
            seen_fields.add(target_fname)

            fdef = resolve_field_definition(form_type, target_fname, custom_schema=custom_schema)
            label = fdef.labels.get(language_code, fdef.labels["en-IN"])
            field_kind = None
            if custom_schema is not None:
                for cf in custom_schema.fields:
                    if cf.name == target_fname:
                        field_kind = cf.field_kind
                        break
            validation = self.extractor.extract_field(
                form_type=form_type,
                field_name=target_fname,
                transcript=item.candidate_value,
                language_code=language_code,
                field_kind=field_kind,
            )

            existing = existing_fields.get(target_fname)
            existing_status = existing.status if existing else FieldStatus.EMPTY
            existing_value = existing.value if existing else None
            clean_val = str(validation.value) if validation.success else item.candidate_value.strip()

            conflict = bool(
                existing
                and existing.status == FieldStatus.CONFIRMED
                and existing.value is not None
                and str(existing.value).strip().lower() != clean_val.strip().lower()
            )

            region_hint, voice_explanation = build_candidate_voice_explanation(
                field_label=label,
                candidate_value=clean_val,
                bbox=item.bbox,
                language_code=language_code,
            )

            mapped.append(
                MappedCandidate(
                    field_name=target_fname,
                    field_label=label,
                    candidate_value=clean_val,
                    source_snippet=item.source_snippet[:180],
                    confidence=round(max(0.0, min(1.0, float(item.confidence))), 2),
                    bbox=item.bbox,
                    validation_passed=validation.success,
                    validation_error=validation.error_message,
                    existing_status=existing_status,
                    existing_value=existing_value,
                    existing_confirmed_conflict=conflict,
                    region_hint=region_hint,
                    voice_explanation=voice_explanation,
                )
            )

        candidate_snippets = [f"{m.candidate_value} {m.source_snippet}".lower() for m in mapped]
        highlights: list[MappedHighlight] = []
        for idx, blk in enumerate(ocr_result.blocks, start=1):
            text = (blk.text or "").strip()
            if not text or len(highlights) >= 8:
                continue
            low = text.lower()
            if any(low in snip or snip in low for snip in candidate_snippets if snip.strip()):
                continue
            where = describe_bbox_location(blk.bbox, language_code)
            hl_label, expl = _classify_highlight_block(text, where, language_code)
            highlights.append(
                MappedHighlight(
                    highlight_id=f"hl-{idx}",
                    label=hl_label,
                    text_snippet=text[:120],
                    bbox=blk.bbox,
                    region_hint=where,
                    voice_explanation=expl,
                )
            )

        if not mapped:
            warnings.append(
                "No form fields could be reliably mapped from this document. You can continue by voice or typing."
            )

        return MappedOCRPackage(
            document_kind=ocr_result.document_kind,
            candidates=tuple(mapped),
            warnings=tuple(warnings),
            aadhaar_marker_detected=False,
            unmapped_highlights=tuple(highlights),
        )

    def _extract_from_blocks(
        self,
        *,
        blocks_text: str,
        form_type: FormType,
        language_code: str,
        allowed_fields: set[str] | None = None,
    ) -> list[OCRExtractedCandidate]:
        """Fallback line-by-line deterministic key-value extraction from OCR text blocks."""
        allowed = allowed_fields if allowed_fields is not None else {f.name for f in resolve_form_definition(form_type).fields}
        results: list[OCRExtractedCandidate] = []
        lines = [line.strip() for line in blocks_text.splitlines() if line.strip()]
        patterns: list[tuple[str, tuple[str, ...]]] = [
            ("full_name", ("name", "patient name", "పేరు", "రోగి పేరు", "नाम", "रोगी का नाम")),
            ("age", ("age", "వయస్సు", "उम्र")),
            ("contact_number", ("mobile", "phone", "contact", "ఫోన్", "మొబైల్", "मोबाइल", "फोन")),
            ("district", ("district", "జిల్లా", "जिला")),
            ("address", ("address", "చిరునామా", "पता")),
            ("monthly_income", ("income", "ఆదాయం", "आय")),
        ]
        if form_type == FormType.CUSTOM:
            for custom_fname in sorted(allowed):
                if custom_fname not in {p[0] for p in patterns}:
                    tok = custom_fname.replace("_", " ")
                    patterns.append((custom_fname, (tok, custom_fname)))
        for fname, keys in patterns:
            if fname not in allowed:
                continue
            for line in lines:
                lower = line.lower()
                matched_keyword = any(k in lower for k in keys)
                unlabeled_phone = fname == "contact_number" and bool(
                    re.search(r"\b(?:\+?91[\s-]*)?0?[6-9](?:[\s-]?\d){9}\b", line)
                )
                if matched_keyword or unlabeled_phone:
                    extracted = self.extractor.extract_field(
                        form_type=form_type,
                        field_name=fname,
                        transcript=line,
                        language_code=language_code,
                    )
                    if extracted.success and extracted.value is not None:
                        results.append(
                            OCRExtractedCandidate(
                                field_name=fname,
                                candidate_value=str(extracted.value),
                                source_snippet=line[:180],
                                confidence=round(extracted.confidence * 0.9, 2),
                            )
                        )
                        break
        return results
