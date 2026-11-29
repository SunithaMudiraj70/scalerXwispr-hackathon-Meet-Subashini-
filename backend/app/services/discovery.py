"""Deterministic natural-language service discovery and optional AI classifier interface."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from app.forms.definitions import FORM_DEFINITIONS
from app.forms.locales import (
    DISCOVERY_EXAMPLES_EXTRA,
    DISCOVERY_HOSPITAL_DIRECT_EXTRA,
    DISCOVERY_MESSAGES_EXTRA,
    DISCOVERY_PENSION_EXTRA,
    DISCOVERY_UNSUPPORTED_EXTRA,
)
from app.models import FormType, ServiceDiscoverResponse, SuggestedService
from app.services.presets import build_service_intake_schema, detect_guided_workflow

_WORD_BOUNDARY_RE_CACHE: dict[str, re.Pattern[str]] = {}


@dataclass(frozen=True)
class ServiceClassification:
    """Internal outcome returned by a service classifier."""

    service: FormType | None
    confidence: float
    status: Literal["matched", "ambiguous", "unsupported", "empty"]
    matched_keywords: tuple[str, ...] = ()
    source: Literal["deterministic", "ai_adapter"] = "deterministic"
    reason: Literal["direct", "indirect_medical", "both_supported", "mixed_unsupported", "unsupported_only", "unclear", "empty"] = "direct"


class ServiceClassifierInterface(ABC):
    """Interface allowing an optional future AI classifier behind deterministic discovery."""

    @abstractmethod
    def classify(self, *, transcript: str, language_code: str) -> ServiceClassification | None:
        """Return a structured classification or None if unable to classify."""


# Multilingual phrase lists checked across Telugu, Hindi, and English (including code-mix).
_PENSION_DIRECT_KEYWORDS: tuple[str, ...] = (
    "old age pension",
    "old-age pension",
    "widow pension",
    "disability pension",
    "senior citizen pension",
    "retirement pension",
    "monthly pension",
    "pension application",
    "pension form",
    "pension",
    "వృద్ధాప్య పెన్షన్",
    "వృద్ధాప్య పింఛను",
    "వితంతు పెన్షన్",
    "వితంతు పింఛను",
    "పెన్షన్",
    "పెంషన్",
    "పింఛను",
    "పింఛన్",
    "वृद्धावस्था पेंशन",
    "बुढ़ापा पेंशन",
    "विधवा पेंशन",
    "दिव्यांग पेंशन",
    "पेंशन आवेदन",
    "पेंशन फॉर्म",
    "पेंशन",
    "पेंसन",
    *DISCOVERY_PENSION_EXTRA,
)

_HOSPITAL_DIRECT_KEYWORDS: tuple[str, ...] = (
    "hospital registration",
    "patient registration",
    "opd registration",
    "hospital opd",
    "health center",
    "health centre",
    "hospital",
    "outpatient",
    "opd",
    "ఆసుపత్రిలో నమోదు",
    "హాస్పిటల్ రిజిస్ట్రేషన్",
    "ఆసుపత్రి",
    "ఆస్పత్రి",
    "హాస్పిటల్",
    "ఓపీడీ",
    "అస్పత్రి",
    "अस्पताल में पंजीकरण",
    "अस्पताल में रजिस्ट्रेशन",
    "अस्पताल रजिस्ट्रेशन",
    "ओपीडी पंजीकरण",
    "अस्पताल",
    "हॉस्पिटल",
    "दवाखाना",
    "ओपीडी",
    *DISCOVERY_HOSPITAL_DIRECT_EXTRA,
)

_HOSPITAL_INDIRECT_KEYWORDS: tuple[str, ...] = (
    "see a doctor",
    "doctor appointment",
    "doctor",
    "clinic",
    "medical checkup",
    "checkup",
    "medical slip",
    "fever",
    "sick",
    "వైద్యుడిని",
    "వైద్యుడు",
    "డాక్టర్",
    "వైద్యం",
    "చికిత్స",
    "జ్వరం",
    "ఆరోగ్య",
    "రోగి",
    "डॉक्टर",
    "डाक्टर",
    "इलाज",
    "बुखार",
    "तबीयत",
    "पर्ची",
    "मरीज",
)

_UNSUPPORTED_SERVICE_KEYWORDS: tuple[str, ...] = (
    "driving license",
    "driving licence",
    "learner license",
    "license",
    "licence",
    "passport",
    "ration card",
    "voter id",
    "aadhaar",
    "aadhar",
    "pan card",
    "birth certificate",
    "death certificate",
    "income certificate",
    "caste certificate",
    "marriage certificate",
    "scholarship",
    "income tax",
    "tax filing",
    "bank loan",
    "loan",
    "electricity bill",
    "water bill",
    "passbook",
    "document scan",
    "scan document",
    "train ticket",
    "bus pass",
    "visa",
    "yojana",
    "certificate",
    "డ్రైవింగ్ లైసెన్స్",
    "లైసెన్స్",
    "పాస్‌పోర్ట్",
    "పాస్పోర్ట్",
    "రేషన్ కార్డు",
    "రేషన్ కార్డ్",
    "ఓటర్ ఐడి",
    "ఆధార్",
    "పాన్ కార్డు",
    "పాన్ కార్డ్",
    "పాస్‌బుక్",
    "విద్యుత్ బిల్లు",
    "కరెంట్ బిల్లు",
    "రుణం",
    "లోన్",
    "సర్టిఫికెట్",
    "పథకం",
    "కార్డు",
    "ड्राइविंग लाइसेंस",
    "लाइसेंस",
    "पासपोर्ट",
    "राशन कार्ड",
    "वोटर आईडी",
    "आधार",
    "पैन कार्ड",
    "पासबुक",
    "बिजली बिल",
    "पानी बिल",
    "लोन",
    "कर्ज",
    "टैक्स",
    "प्रमाण पत्र",
    "योजना",
    "कार्ड",
    *DISCOVERY_UNSUPPORTED_EXTRA,
)

_DISCOVERY_MESSAGES: dict[str, dict[str, str]] = {
    "te-IN": {
        "confirm_pension": (
            "మీకు పెన్షన్ దరఖాస్తు సహాయం కావాలని అర్థమైంది. "
            "మీరు పెన్షన్ దరఖాస్తు ఫారం ప్రారంభించాలనుకుంటున్నారా?"
        ),
        "confirm_hospital": (
            "మీకు ఆసుపత్రి OPD రిజిస్ట్రేషన్ సహాయం కావాలని అర్థమైంది. "
            "మీరు ఆసుపత్రి OPD రిజిస్ట్రేషన్ ఫారం ప్రారంభించాలనుకుంటున్నారా?"
        ),
        "empty": (
            "దయచేసి మీకు ఏ సేవ కావాలో చెప్పండి. ప్రస్తుతం నేను పెన్షన్ దరఖాస్తు మరియు "
            "ఆసుపత్రి OPD రిజిస్ట్రేషన్ ఫారాలకు సహాయం చేయగలను."
        ),
        "ambiguous": (
            "మీరు ఏ ఫారం పూర్తి చేయాలనుకుంటున్నారో నాకు స్పష్టంగా అర్థం కాలేదు. "
            "దయచేసి 'పెన్షన్ దరఖాస్తు' లేదా 'ఆసుపత్రి OPD రిజిస్ట్రేషన్' లో ఒకటి చెప్పండి."
        ),
        "medical_clarify": (
            "మీరు ఆరోగ్య లేదా డాక్టర్ సహాయం గురించి చెప్పారని విన్నాను. "
            "మీకు ఆసుపత్రి OPD రిజిస్ట్రేషన్ ఫారం కావాలా, లేక వేరే సహాయం కావాలా దయచేసి చెప్పండి."
        ),
        "mixed_unsupported": (
            "మీరు అడిగిన వాటిలో ఒక సేవకు Subashini లో మద్దతు లేదు. ప్రస్తుతం మేము "
            "పెన్షన్ దరఖాస్తు మరియు ఆసుపత్రి OPD రిజిస్ట్రేషన్ కు మాత్రమే సహాయం చేస్తాము. "
            "వాటిలో ఒకదానికి మాత్రమే కొనసాగాలనుకుంటే దయచేసి స్పష్టంగా చెప్పండి."
        ),
        "unsupported": (
            "క్షమించండి, ఈ సేవకు ప్రస్తుతం Subashini లో మద్దతు లేదు. "
            "ప్రస్తుతం మేము పెన్షన్ దరఖాస్తు మరియు ఆసుపత్రి OPD రిజిస్ట్రేషన్ ఫారాలకు మాత్రమే సహాయం చేస్తున్నాము."
        ),
        "doc_prep_pension": (
            "పెన్షన్ ఫారం కోసం సాధారణంగా మీ పూర్తి పేరు, వయస్సు, ప్రస్తుత చిరునామా, జిల్లా, నెలవారీ ఆదాయం మరియు ఫోన్ నంబర్ వివరాలు అవసరం; "
            "కౌంటర్‌లో సమర్పించడానికి బ్యాంక్ పాస్‌బుక్, వయస్సు/నివాస రుజువు లేదా రేషన్ కార్డు తీసుకెళ్లడం మంచిది (అధికారిక నియమాలు కార్యాలయాన్ని బట్టి మారవచ్చు). "
        ),
        "doc_prep_hospital": (
            "ఆసుపత్రి OPD రిజిస్ట్రేషన్ కోసం రోగి పేరు, వయస్సు, ఫోన్ నంబర్, చిరునామా, వచ్చిన కారణం మరియు లక్షణాలు ఉంటే సరిపోతుంది; "
            "పాత OPD చీటీ లేదా మందుల వివరాలు ఉంటే లైవ్ కెమెరాలో చూపించవచ్చు. "
        ),
    },
    "hi-IN": {
        "confirm_pension": (
            "समझ गया, आपको पेंशन आवेदन में मदद चाहिए। "
            "क्या आप पेंशन आवेदन फॉर्म शुरू करना चाहते हैं?"
        ),
        "confirm_hospital": (
            "समझ गया, आपको अस्पताल OPD पंजीकरण में मदद चाहिए। "
            "क्या आप अस्पताल OPD पंजीकरण फॉर्म शुरू करना चाहते हैं?"
        ),
        "empty": (
            "कृपया बताएं कि आपको किस सेवा की आवश्यकता है। अभी मैं पेंशन आवेदन और "
            "अस्पताल OPD पंजीकरण फॉर्म भरने में मदद कर सकता हूँ।"
        ),
        "ambiguous": (
            "मैं स्पष्ट रूप से समझ नहीं पाया कि आपको कौन सा फॉर्म भरना है। "
            "कृपया बताएं कि क्या आपको 'पेंशन आवेदन' चाहिए या 'अस्पताल OPD पंजीकरण'?"
        ),
        "medical_clarify": (
            "मैंने स्वास्थ्य या डॉक्टर से जुड़ी बात सुनी। "
            "कृपया स्पष्ट करें कि क्या आप अस्पताल OPD पंजीकरण फॉर्म शुरू करना चाहते हैं?"
        ),
        "mixed_unsupported": (
            "आपके अनुरोध में एक ऐसी सेवा शामिल है जो अभी Subashini पर उपलब्ध नहीं है। "
            "हम केवल पेंशन आवेदन और अस्पताल OPD पंजीकरण फॉर्म में मदद करते हैं। "
            "यदि आप केवल समर्थित फॉर्म भरना चाहते हैं, तो कृपया स्पष्ट नाम बताएं।"
        ),
        "unsupported": (
            "माफ़ कीजिए, यह सेवा अभी Subashini पर उपलब्ध नहीं है। "
            "अभी हम केवल पेंशन आवेदन और अस्पताल OPD पंजीकरण फॉर्म भरने में ही मदद कर सकते हैं।"
        ),
        "doc_prep_pension": (
            "पेंशन आवेदन के लिए आपको पूरा नाम, उम्र, पता, जिला, मासिक आय और मोबाइल नंबर की आवश्यकता होगी; "
            "काउंटर के लिए बैंक पासबुक और आयु/पते का प्रमाण साथ रखना उपयोगी है (अंतिम नियम सरकारी कार्यालय में जांचें)। "
        ),
        "doc_prep_hospital": (
            "अस्पताल OPD पंजीकरण के लिए रोगी का नाम, उम्र, मोबाइल नंबर, पता, आने का कारण और लक्षण काफी हैं; "
            "यदि पुरानी OPD पर्ची है तो आप उसे लाइव कैमरे से भी पढ़वा सकते हैं। "
        ),
    },
    "en-IN": {
        "confirm_pension": (
            "I understood that you need help with a Pension Application. "
            "Would you like to start the Pension Application form?"
        ),
        "confirm_hospital": (
            "I understood that you need help with Hospital OPD Registration. "
            "Would you like to start the Hospital OPD Registration form?"
        ),
        "empty": (
            "Please tell me which service you need. Right now I can help you fill out "
            "a Pension Application or Hospital OPD Registration."
        ),
        "ambiguous": (
            "I am not sure which form you want to start. Could you please clarify if you need "
            "a Pension Application or Hospital OPD Registration?"
        ),
        "medical_clarify": (
            "I noticed you mentioned a health or medical concern. Would you like to start "
            "the Hospital OPD Registration form, or do you need something else?"
        ),
        "mixed_unsupported": (
            "Part of your request asks for a service that Subashini does not support. "
            "Currently I can only help with Pension Application and Hospital OPD Registration. "
            "Please confirm if you want to start only one of those supported forms."
        ),
        "unsupported": (
            "Sorry, that service is not supported in Subashini yet. "
            "Currently I can only help with Pension Application and Hospital OPD Registration."
        ),
        "doc_prep_pension": (
            "To fill this Pension Application here, you only need your name, age, residential address, district, approximate monthly income, and 10-digit mobile number — "
            "when submitting at the office counter, commonly helpful papers include a bank passbook, age/address proof, or utility bill (official scheme rules vary, so please verify at the office). "
        ),
        "doc_prep_hospital": (
            "For Hospital OPD Registration, you only need the patient's name, age, contact number, address, visit reason, and symptoms — "
            "if you have a previous OPD slip or note, you can hold it up to the live camera. "
        ),
    },
}

DISCOVERY_EXAMPLES: dict[str, list[dict[str, str]]] = {
    "te-IN": [
        {"service": "pension", "label": "పెన్షన్ దరఖాస్తు", "transcript": "నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి."},
        {"service": "hospital", "label": "ఆసుపత్రి నమోదు", "transcript": "నాకు ఆసుపత్రిలో నమోదు చేసుకోవాలి."},
        {"service": "hospital", "label": "హాస్పిటల్ రిజిస్ట్రేషన్", "transcript": "నాకు హాస్పిటల్ రిజిస్ట్రేషన్ కావాలి."},
    ],
    "hi-IN": [
        {"service": "pension", "label": "पेंशन आवेदन", "transcript": "मुझे पेंशन के लिए आवेदन करना है।"},
        {"service": "hospital", "label": "अस्पताल पंजीकरण", "transcript": "मुझे अस्पताल में पंजीकरण कराना है।"},
    ],
    "en-IN": [
        {"service": "pension", "label": "Pension Application", "transcript": "I want to apply for a pension."},
        {"service": "hospital", "label": "Hospital Registration", "transcript": "I need hospital registration."},
    ],
}


_DISCOVERY_MESSAGES.update(DISCOVERY_MESSAGES_EXTRA)
DISCOVERY_EXAMPLES.update(DISCOVERY_EXAMPLES_EXTRA)


def _contains_keyword(normalized_text: str, keyword: str) -> bool:
    """Match ASCII keywords on word boundaries and Indic phrases at start-of-word boundaries."""
    if keyword.isascii():
        pattern = _WORD_BOUNDARY_RE_CACHE.get(keyword)
        if pattern is None:
            pattern = re.compile(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", re.IGNORECASE)
            _WORD_BOUNDARY_RE_CACHE[keyword] = pattern
        return bool(pattern.search(normalized_text))
    pattern = _WORD_BOUNDARY_RE_CACHE.get(keyword)
    if pattern is None:
        pattern = re.compile(rf"(?:^|[\s,।?!.\-\(\)\"'\u200c]){re.escape(keyword)}")
        _WORD_BOUNDARY_RE_CACHE[keyword] = pattern
    return bool(pattern.search(normalized_text))


def _find_matches(normalized_text: str, keywords: tuple[str, ...]) -> list[str]:
    return [kw for kw in keywords if _contains_keyword(normalized_text, kw)]


class DeterministicServiceClassifier(ServiceClassifierInterface):
    """Primary multilingual phrase matcher mapping citizen utterances to verified services."""

    def classify(self, *, transcript: str, language_code: str) -> ServiceClassification:
        cleaned = re.sub(r"\s+", " ", (transcript or "").strip()).lower()
        stripped_alnum = re.sub(r"[\s\.,!?;:\"'`~()\[\]{}।\-_/\\]+", "", cleaned)
        if not stripped_alnum:
            return ServiceClassification(service=None, confidence=0.0, status="empty", reason="empty")

        pension_hits = _find_matches(cleaned, _PENSION_DIRECT_KEYWORDS)
        hospital_direct_hits = _find_matches(cleaned, _HOSPITAL_DIRECT_KEYWORDS)
        hospital_indirect_hits = _find_matches(cleaned, _HOSPITAL_INDIRECT_KEYWORDS)
        any_supported_hint = bool(pension_hits or hospital_direct_hits or hospital_indirect_hits)
        unsupported_hits = _find_matches(cleaned, _UNSUPPORTED_SERVICE_KEYWORDS)

        # Unsupported-service precedence: mixed supported + unsupported requests must never auto-match.
        if unsupported_hits:
            return ServiceClassification(
                service=None,
                confidence=0.0,
                status="unsupported",
                matched_keywords=tuple(unsupported_hits),
                reason="mixed_unsupported" if any_supported_hint else "unsupported_only",
            )

        # If both pension and hospital intent appear in one sentence, ask for clarification.
        if pension_hits and (hospital_direct_hits or hospital_indirect_hits):
            return ServiceClassification(
                service=None,
                confidence=0.35,
                status="ambiguous",
                matched_keywords=tuple(pension_hits[:2] + (hospital_direct_hits or hospital_indirect_hits)[:2]),
                reason="both_supported",
            )

        if pension_hits:
            return ServiceClassification(
                service=FormType.PENSION,
                confidence=0.95,
                status="matched",
                matched_keywords=tuple(pension_hits),
                reason="direct",
            )

        if hospital_direct_hits:
            return ServiceClassification(
                service=FormType.HOSPITAL,
                confidence=0.95,
                status="matched",
                matched_keywords=tuple(hospital_direct_hits),
                reason="direct",
            )

        # Prefer clarification for indirect medical references (fever, doctor, clinic, checkup).
        if hospital_indirect_hits:
            return ServiceClassification(
                service=None,
                confidence=0.45,
                status="ambiguous",
                matched_keywords=tuple(hospital_indirect_hits),
                reason="indirect_medical",
            )

        return ServiceClassification(service=None, confidence=0.3, status="ambiguous", reason="unclear")


def _build_available_services(language_code: str) -> list[SuggestedService]:
    lang = language_code if language_code in _DISCOVERY_MESSAGES else "en-IN"
    services: list[SuggestedService] = []
    for form_type in (FormType.PENSION, FormType.HOSPITAL):
        fdef = FORM_DEFINITIONS[form_type]
        services.append(
            SuggestedService(
                service_id=form_type,
                title=fdef.titles.get(lang, fdef.titles["en-IN"]),
                description=fdef.descriptions.get(lang, fdef.descriptions["en-IN"]),
            )
        )
    return services


_DOC_PREP_RE = re.compile(
    r"(?:what\s+documents|which\s+documents|documents?\s+(?:do\s+i|are)\s+need(?:ed)?|"
    r"what\s+(?:papers|proof|details)\s+(?:do\s+i|are)\s+need|don'?t\s+know\s+what|"
    r"కాగితాలు|పత్రాలు|డాక్యుమెంట్లు|ఏమేమి\s+కావాలి|ఏ\s+వివరాలు\s+కావాలి|"
    r"कागज़|दस्तावेज़|कौन\s+से\s+(?:कागज़|डॉक्यूमेंट|दस्तावेज़)|क्या\s+(?:कागज़|चाहिए))",
    re.IGNORECASE,
)


def _wants_document_checklist(transcript: str) -> bool:
    return bool(_DOC_PREP_RE.search(transcript or ""))


class ServiceDiscoveryEngine:
    """Deterministic-first service discovery engine with explicit confirmation enforcement."""

    def __init__(
        self,
        *,
        deterministic: ServiceClassifierInterface | None = None,
        ai_classifier: ServiceClassifierInterface | None = None,
    ) -> None:
        self.deterministic = deterministic or DeterministicServiceClassifier()
        self.ai_classifier = ai_classifier

    def discover(
        self,
        *,
        transcript: str,
        language_code: str,
        is_demo: bool = True,
    ) -> ServiceDiscoverResponse:
        lang = language_code if language_code in _DISCOVERY_MESSAGES else "en-IN"
        messages = _DISCOVERY_MESSAGES[lang]
        available_services = _build_available_services(lang)

        result = self.deterministic.classify(transcript=transcript, language_code=lang)
        classification_source: Literal["deterministic", "demo_deterministic", "ai_adapter"] = (
            "demo_deterministic" if is_demo else "deterministic"
        )

        # Optional AI adapter runs only if explicitly configured, non-demo, and deterministic was ambiguous.
        if (
            not is_demo
            and self.ai_classifier is not None
            and result is not None
            and result.status == "ambiguous"
        ):
            ai_result = self.ai_classifier.classify(transcript=transcript, language_code=lang)
            if ai_result is not None and ai_result.service in (FormType.PENSION, FormType.HOSPITAL):
                result = ai_result
                classification_source = "ai_adapter"

        assert result is not None
        if result.status != "matched" and result.status != "empty":
            guided = detect_guided_workflow(transcript, lang)
            if guided and not _find_matches((transcript or "").lower(), _UNSUPPORTED_SERVICE_KEYWORDS):
                return ServiceDiscoverResponse(
                    detected_service=FormType.CUSTOM,
                    confidence=0.92,
                    assistant_message=guided["confirm_prompt"],
                    requires_confirmation=True,
                    supported=True,
                    status="matched",
                    language_code=lang,
                    is_demo=is_demo,
                    classification_source=classification_source,
                    preserved_transcript=transcript,
                    available_services=available_services,
                    workflow_tips=guided["tips"],
                    custom_schema=guided["custom_schema"],
                )

        wants_docs = _wants_document_checklist(transcript)
        if result.status == "matched" and result.service == FormType.PENSION:
            prefix = messages["doc_prep_pension"] if wants_docs else ""
            assistant_message = f"{prefix}{messages['confirm_pension']}"
            supported = True
            requires_confirmation = True
        elif result.status == "matched" and result.service == FormType.HOSPITAL:
            prefix = messages["doc_prep_hospital"] if wants_docs else ""
            assistant_message = f"{prefix}{messages['confirm_hospital']}"
            supported = True
            requires_confirmation = True
        elif result.status == "empty":
            assistant_message = messages["empty"]
            supported = False
            requires_confirmation = False
        elif result.status == "unsupported":
            intake_msgs = {
                "en-IN": (
                    "Thank you for telling us what you need. This service isn't a listed shortcut yet, "
                    "so we can collect your request under Subashini's Customer Service & Grievance Desk for our "
                    "available specialists to assist you."
                ),
                "te-IN": (
                    "ధన్యవాదాలు! మీరు అడిగిన సేవ నేరుగా జాబితాలో లేదు కాబట్టి, అందుబాటులో ఉన్న మా నిపుణులు "
                    "మీకు సహాయం చేయడానికి Subashini కస్టమర్ సర్వీస్ & ఫిర్యాదు విభాగంలో మీ వివరాలు నమోదు చేయగలము."
                ),
                "hi-IN": (
                    "धन्यवाद! यह सेवा सीधे सूची में नहीं है, इसलिए हम Subashini कस्टमर सर्विस और शिकायत श्रेणी के तहत "
                    "आपका विवरण एकत्र कर सकते हैं ताकि हमारे उपलब्ध विशेषज्ञ आपकी मदद कर सकें।"
                ),
            }
            assistant_message = (
                messages["mixed_unsupported"]
                if result.reason == "mixed_unsupported"
                else intake_msgs.get(lang, intake_msgs["en-IN"])
            )
            supported = False
            requires_confirmation = False
            return ServiceDiscoverResponse(
                detected_service=result.service,
                confidence=round(result.confidence, 2),
                assistant_message=assistant_message,
                requires_confirmation=False,
                supported=False,
                status=result.status,
                language_code=lang,
                is_demo=is_demo,
                classification_source=classification_source,
                preserved_transcript=transcript,
                available_services=available_services,
                custom_schema=build_service_intake_schema(lang, requested_topic=transcript),
            )
        else:
            intake_schema = None
            if result.reason == "indirect_medical":
                assistant_message = messages["medical_clarify"]
            elif result.reason == "both_supported":
                assistant_message = messages["ambiguous"]
            else:
                intake_schema = build_service_intake_schema(lang, requested_topic=transcript)
                fallback_intake = {
                    "en-IN": (
                        "Thank you for sharing what you need. If this service isn't listed directly, "
                        "you can submit your details under Subashini's Customer Service & Grievance Desk "
                        "and our available specialists will help ensure your service."
                    ),
                    "te-IN": (
                        "ధన్యవాదాలు! ఈ సేవ జాబితాలో లేకపోతే, Subashini కస్టమర్ సర్వీస్ & ఫిర్యాదు విభాగంలో "
                        "మీ వివరాలు నమోదు చేయండి — అందుబాటులో ఉన్న మా నిపుణులు మీకు సహాయం చేస్తారు."
                    ),
                    "hi-IN": (
                        "धन्यवाद! यदि यह सेवा सीधे सूची में नहीं है, तो आप Subashini कस्टमर सर्विस और शिकायत डेस्क "
                        "में अपना विवरण दर्ज कर सकते हैं — हमारे उपलब्ध विशेषज्ञ आपकी सहायता करेंगे।"
                    ),
                }
                assistant_message = fallback_intake.get(lang, fallback_intake["en-IN"])
            supported = False
            requires_confirmation = False
            return ServiceDiscoverResponse(
                detected_service=result.service,
                confidence=round(result.confidence, 2),
                assistant_message=assistant_message,
                requires_confirmation=False,
                supported=False,
                status=result.status,
                language_code=lang,
                is_demo=is_demo,
                classification_source=classification_source,
                preserved_transcript=transcript,
                available_services=available_services,
                custom_schema=intake_schema,
            )

        return ServiceDiscoverResponse(
            detected_service=result.service,
            confidence=round(result.confidence, 2),
            assistant_message=assistant_message,
            requires_confirmation=requires_confirmation,
            supported=supported,
            status=result.status,
            language_code=lang,
            is_demo=is_demo,
            classification_source=classification_source,
            preserved_transcript=transcript,
            available_services=available_services,
        )


def serialize_discovery_examples() -> dict[str, list[dict[str, str]]]:
    """Return non-PII localized example utterances for Demo Mode discovery."""
    return {lang: [dict(item) for item in items] for lang, items in DISCOVERY_EXAMPLES.items()}
