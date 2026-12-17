"""Deterministic field extraction, validation, source-span tracking, and spoken intent parsing."""

from __future__ import annotations

import datetime as dt
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Literal

from app.forms.locales import (
    CORRECT_PHRASES_EXTRA,
    DISTRICT_PREFIXES_EXTRA,
    DISTRICT_SUFFIX_RE_TOKENS,
    LOCALIZED_ERRORS_EXTRA,
    NAME_PREFIXES_EXTRA,
    NO_TOKENS_EXTRA,
    REPEAT_PHRASES_EXTRA,
    SKIP_TOKENS_EXTRA,
    SPOKEN_DIGIT_WORDS_ALL,
    YES_TOKENS_EXTRA,
)
from app.models import ConversationState, FormType


@dataclass
class ExtractionResult:
    """Result of extracting and validating a single field from user utterance."""

    success: bool
    value: Any = None
    confidence: float = 1.0
    validation_passed: bool = False
    error_message: str | None = None
    warning_message: str | None = None
    preserved_transcript: str = ""
    source_span: tuple[int, int] | None = None
    source_text: str | None = None


@dataclass
class IntentMatch:
    """Structured interpretation of a spoken turn in context."""

    intent: Literal[
        "yes",
        "no",
        "repeat",
        "correct",
        "change_field",
        "help_camera",
        "skip",
        "ambiguous",
        "answer",
        "empty",
    ]
    target_field: str | None = None
    inline_value: str | None = None


@dataclass(frozen=True)
class LanguageSwitchDetection:
    """Result of checking whether a spoken turn requests or exhibits another language."""

    target_language: str | None = None
    is_pure_switch: bool = False
    remainder_transcript: str = ""
    reason: Literal["none", "explicit_command", "script_detected", "stt_detected"] = "none"


_LANG_KEYWORD_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("te-IN", ("telugu", "తెలుగు", "తెలుగులో", "తెలుగులోకి", "तेलुगु", "तेलुगू")),
    ("hi-IN", ("hindi", "हिन्दी", "हिंदी", "హిందీ", "హిందీలో")),
    ("en-IN", ("english", "ఇంగ్లీష్", "ఇంగ్లీషు", "आंग्ल", "अंग्रेजी", "अंग्रेज़ी", "इंग्लिश")),
    ("ta-IN", ("tamil", "தமிழ்", "தமிழில்", "తమిళం", "तमिल")),
    ("kn-IN", ("kannada", "ಕನ್ನಡ", "ಕನ್ನಡದಲ್ಲಿ", "కన్నడ", "कन्नड़")),
    ("ml-IN", ("malayalam", "മലയാളം", "മലയാളത്തിൽ", "మలయాళం", "मलयालम")),
    ("bn-IN", ("bengali", "bangla", "বাংলা", "বাংলায়", "బెంగాలీ", "बंगाली")),
    ("mr-IN", ("marathi", "मराठी", "मराठीत", "మరాఠీ", "मराठी")),
    ("gu-IN", ("gujarati", "ગુજરાતી", "ગુજરાતીમાં", "గుజరాతీ", "गुजराती")),
    ("pa-IN", ("punjabi", "ਪੰਜਾਬੀ", "ਪੰਜਾਬੀ ਵਿੱਚ", "పంజాబీ", "पंजाबी")),
    ("or-IN", ("odia", "oriya", "ଓଡ଼ିଆ", "ଓଡ଼ିଆରେ", "ఒడియా", "ओडिया")),
    ("as-IN", ("assamese", "অসমীয়া", "অসমীয়াত", "అస్సామీ", "असमिया")),
    ("ur-IN", ("urdu", "اردو", "उर्दू", "ఉర్దూ")),
)

_SWITCH_COMMAND_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pat, re.IGNORECASE)
    for pat in (
        r"(?:switch|change|shift|move|turn|convert)\s+(?:the\s+)?(?:language\s+)?(?:to|into)\s+([^\s,.;!?]+)",
        r"(?:speak|talk|reply|answer|ask|continue)\s+(?:to\s+me\s+)?in\s+([^\s,.;!?]+)",
        r"(?:use)\s+([^\s,.;!?]+)\s+language",
        r"([^\s,.;!?]+)\s+language\s+please",
        r"(?:నాకు|దయచేసి)?\s*([^\s,.;!?]+?(?:లో|లోకి|లోనికి))\s*(?:మాట్లాడండి|మాట్లాడు|మార్చండి|మార్చు|అడగండి|చెప్పండి)",
        r"(?:कृपया)?\s*([^\s,.;!?]+)\s*(?:में|मे)\s*(?:बोलिए|बोलो|बात\s+करो|बात\s+करें|बदलें|बदल\s+दो|पूछो)",
    )
)

_SCRIPT_RANGES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("te-IN", re.compile(r"[\u0C00-\u0C7F]{2,}")),
    ("ta-IN", re.compile(r"[\u0B80-\u0BFF]{2,}")),
    ("kn-IN", re.compile(r"[\u0C80-\u0CFF]{2,}")),
    ("ml-IN", re.compile(r"[\u0D00-\u0D7F]{2,}")),
    ("gu-IN", re.compile(r"[\u0A80-\u0AFF]{2,}")),
    ("pa-IN", re.compile(r"[\u0A00-\u0A7F]{2,}")),
    ("or-IN", re.compile(r"[\u0B00-\u0B7F]{2,}")),
    ("ur-IN", re.compile(r"[\u0600-\u06FF]{2,}")),
    ("bn-IN", re.compile(r"[\u0980-\u09FF]{2,}")),
    ("hi-IN", re.compile(r"[\u0900-\u097F]{2,}")),
)


def _resolve_language_alias(token: str) -> str | None:
    cleaned = re.sub(r"[^\w\u0600-\u0DFF]+", "", (token or "").strip().lower())
    if not cleaned:
        return None
    for code, aliases in _LANG_KEYWORD_ALIASES:
        for alias in aliases:
            a_low = alias.lower()
            if cleaned == a_low or (len(a_low) >= 4 and cleaned.startswith(a_low)):
                return code
    return None


def detect_spoken_language_switch(
    transcript: str,
    *,
    current_language: str,
    detected_stt_lang: str | None = None,
    stt_confidence: float = 0.0,
) -> LanguageSwitchDetection:
    """Detect explicit voice language-switch requests or autonomous spoken language shifts."""
    raw = (transcript or "").strip()
    if not raw:
        return LanguageSwitchDetection()

    # 1. Explicit voice command ("Switch to Telugu", "తెలుగులో మాట్లాడండి", "हिंदी में बात करें", etc.)
    for pat in _SWITCH_COMMAND_PATTERNS:
        m = pat.search(raw)
        if m:
            candidate_code = _resolve_language_alias(m.group(1))
            if candidate_code:
                remainder = (raw[: m.start()] + " " + raw[m.end() :]).strip(" ,.;:!?\n\t")
                # Remove leftover filler like "please" / "and"
                remainder = re.sub(r"^(?:please|and|now|sir|madam)\b[\s,]*", "", remainder, flags=re.IGNORECASE).strip()
                is_pure = len(remainder) < 2
                return LanguageSwitchDetection(
                    target_language=candidate_code,
                    is_pure_switch=is_pure,
                    remainder_transcript="" if is_pure else remainder,
                    reason="explicit_command",
                )

    # 2. Direct Indic/Urdu Unicode script in transcript while UI is in a different script/English
    for script_lang, script_re in _SCRIPT_RANGES:
        if script_re.search(raw):
            effective_target = script_lang
            if script_lang == "hi-IN" and current_language == "mr-IN":
                effective_target = "mr-IN"
            elif script_lang == "bn-IN" and current_language == "as-IN":
                effective_target = "as-IN"
            if effective_target != current_language:
                return LanguageSwitchDetection(
                    target_language=effective_target,
                    is_pure_switch=False,
                    remainder_transcript=raw,
                    reason="script_detected",
                )
            break

    # 3. Acoustic language identification from STT provider (e.g., Sarvam Saaras 'unknown' auto-detect)
    if (
        detected_stt_lang
        and detected_stt_lang != current_language
        and stt_confidence >= 0.70
    ):
        if detected_stt_lang == "en-IN" and current_language != "en-IN":
            ascii_words = [
                w for w in re.findall(r"[A-Za-z]+", raw.lower())
                if w not in {"yes", "no", "ok", "okay", "skip", "pension", "hospital"}
            ]
            if len(ascii_words) < 3 or (ascii_words and all(len(w) == 1 for w in ascii_words)):
                return LanguageSwitchDetection()
        return LanguageSwitchDetection(
            target_language=detected_stt_lang,
            is_pure_switch=False,
            remainder_transcript=raw,
            reason="stt_detected",
        )

    return LanguageSwitchDetection()


class AIExtractorInterface(ABC):
    """Future-ready abstraction allowing optional LLM-backed extraction."""

    @abstractmethod
    def extract_field(
        self,
        *,
        form_type: FormType,
        field_name: str,
        transcript: str,
        language_code: str,
    ) -> ExtractionResult:
        """Extract and validate a structured value from natural speech text."""


# Support Devanagari, Telugu, Tamil, Kannada, Malayalam, Bengali/Assamese, Gujarati, Punjabi, Odia & Urdu digits.
_INDIC_DIGITS_MAP = str.maketrans(
    "०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯௦௧௨௩௪௫௬௭௮௯೦೧೨೩೪೫೬೭೮೯൦൧൨൩൪൫൬൭൮൯০১২৩৪৫৬৭৮৯૦૧૨૩૪૫૬૭૮૯੦੧੨੩੪੫੬੭੮੯୦୧୨୩୪୫୬୭୮୯۰۱۲۳۴۵۶۷۸۹",
    "0123456789" * 10,
)

_YES_TOKENS = {
    "yes", "yeah", "yep", "sure", "confirm", "ok", "okay", "right", "true", "correct",
    "అవును", "అవునండి", "సరే", "సరేనండి", "సరి", "సరిగ్గా", "కరెక్ట్", "కరెక్టే", "సరైనది", "సరైనదే", "అలాగే", "ఓకే", "ఎస్", "హా", "ఆ",
    "हाँ", "हां", "जी", "सही", "ठीक", "हा",
} | YES_TOKENS_EXTRA

_YES_PHRASES = (
    "that is correct", "thats correct", "that's correct", "it is correct", "its correct", "it's correct",
    "yes correct", "yes it is", "yes it's correct", "yes it is correct", "looks good", "is correct",
    "జీ హాँ", "जी हाँ", "जी हां", "सही है", "ठीक है", "हाँ सही है", "हां सही है",
    "బరాబర్", "సరిగ్గా ఉంది", "అవును సరైనది", "అవును సరైనదే", "ఇది సరైనది", "ఇది సరైనదే",
)

_YES_MODIFIER_WORDS = _YES_TOKENS | {
    "it", "its", "it's", "is", "that", "thats", "that's", "this", "looks", "good", "fine", "correct", "right",
    "ఇది", "అది", "అండి", "ఉంది", "सर", "जी", "है", "हैं", "बिल्कुल",
}

_NO_TOKENS = {
    "no", "nope", "wrong", "incorrect", "retry", "false",
    "కాదు", "తప్పు", "వద్దు", "లేదండి", "లేదు",
    "नहीं", "ना", "गलत",
} | NO_TOKENS_EXTRA

_NO_PHRASES = (
    "not correct", "not right", "that is wrong", "నहीं है", "सही नहीं", "సరైనది కాదు",
)

_REPEAT_PHRASES = (
    "repeat", "say again", "pardon", "once more", "read again", "didn't hear", "did not hear",
    "మళ్ళీ చెప్పండి", "మళ్ళీ అడగండి", "మరోసారి చెప్పండి", "వినిపించలేదు",
    "फिर से बोलो", "फिर से बोलिए", "दोबारा बोलो", "दोबारा बताओ", "फिर से कहिए",
    *REPEAT_PHRASES_EXTRA,
)

_CORRECT_PHRASES = (
    "change answer", "correct it", "correct this", "edit answer", "fix it", "change it", "change",
    "మార్చండి", "సవరించండి", "సరిదిద్దండి", "జవాబు మార్చండి",
    "बदलो", "बदल दो", "बदलना है", "सुधारो", "सुधारें", "सही करो",
    *CORRECT_PHRASES_EXTRA,
)

_AMBIGUOUS_PHRASES = (
    "maybe", "not sure", "don't know maybe", "i think so", "either",
    "ఏమో", "తెలియదు బహుశా", "బహుశా", "అవునో కాదో",
    "शायद", "पता नहीं शायद", "हाँ या नहीं",
)

_SKIP_TOKENS = {
    "skip", "later", "next", "pass", "don't know", "dont know",
    "తర్వాత", "స్కిప్", "తెలియదు", "వదిలేయండి",
    "छोड़ो", "बाद में", "पता नहीं", "आगे बढ़ो",
} | SKIP_TOKENS_EXTRA

_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "full_name": ("full name", "name", "పేరు", "పూర్తి పేరు", "नाम", "पूरा नाम"),
    "age": ("age", "వయస్సు", "వయసు", "उम्र", "आयु"),
    "address": ("address", "చిరునామా", "అడ్రస్", "पता"),
    "district": ("district", "జిల్లా", "जिला"),
    "mandal": ("mandal", "tehsil", "taluka", "మండలం", "మండల్", "मंडल", "तहसील"),
    "monthly_income": ("monthly income", "income", "salary", "ఆదాయం", "నెలవారీ ఆదాయం", "आय", "मासिक आय", "कमाई"),
    "contact_number": ("contact number", "phone number", "mobile number", "phone", "mobile", "నంబర్", "ఫోన్", "మొబైల్", "नंबर", "मोबाइल", "फोन"),
    "date": ("date of birth", "dob", "date", "తేదీ", "తారీఖు", "तारीख", "दिनांक"),
    "account_number": ("account number", "bank account", "account", "ఖాతా నంబర్", "అకౌంట్ నంబర్", "खाता संख्या", "खाता नंबर", "अकाउंट नंबर"),
    "reason_for_visit": ("reason for visit", "reason", "కారణం", "कारण"),
    "reported_symptoms": ("symptoms", "లక్షణాలు", "लक्षण"),
}

_CHANGE_VERBS = (
    "change", "edit", "update", "correct", "fix", "modify",
    "మార్చండి", "మార్చు", "సవరించండి",
    "बदलो", "बदल दो", "बदलना", "सुधारो", "ठीक करो",
)

_CONVERSATIONAL_LEAD_FILLERS = (
    r"^(?:uh+|um+|ah+|oh+|so|like|well|actually|basically|please|kindly|sir|madam|ji|saar|you\s+know|i\s+mean)\b[\s,]*",
    r"^(?:అంటే|ఏంటంటే|వచ్చేసి|వచ్చి|అనేది|మరి|ఇక|సరే|అయ్యా|అమ్మా|బాబూ|తల్లి|సార్|మేడం|దయచేసి|నమస్తే|నమస్కారం|ఆ|ఈ)[\s,]+",
    r"^(?:देखिए|सुनिए|सर|मैडम|भैया|बाबूजी|अम्मा|नमस्ते|कृपया|मतलब|अरे|तो|वो|ये|अच्छा|हाँ|जी)[\s,]+",
)

_CONVERSATIONAL_TRAIL_FILLERS = (
    r"(?:,?\s*(?:please\s+note(?:\s+it\s+down)?|please\s+write(?:\s+it)?|note\s+it|write\s+it|thank\s+you|thanks|please|sir|madam|saar|ji|okay|ok|only))+$",
    r"(?:[\s,]+(?:అని\s+రాయండి|అని\s+నమోదు\s+చేయండి|అని\s+పెట్టండి|రాయండి|చెప్తున్నాను|దయచేసి|వచ్చేసి|అండి|గారు|సార్|అయ్యా|బాబూ|ధన్యవాదాలు|అని|ఉంది|మాది))+$",
    r"(?:[\s,]+(?:लिख\s+लो|लिख\s+दो|लिखिए|लिखो|नोट\s+कर\s+लो|दर्ज\s+कर\s+लो|बता\s+रहा\s+हूँ|बता\s+रही\s+हूँ|कृपया|धन्यवाद|भैया|बाबूजी|जी|सर|है|हैं))+$",
)

_GENERIC_CUSTOM_PREFIXES = (
    r"^(?:(?:please\s+)?(?:put|write|enter)\s+)?(?:my|our|the)\s+[a-z0-9][a-z0-9\s/\-]{1,36}?\s+(?:is|as|are)\s+",
    r"^(?:(?:my|our|the)\s+)?(?:ward|house|building|flat|street|landmark|village|town|city|mandal|district|state|post\s*office|pin\s*code|pincode|sub[-\s]?district|email(?:\s*id)?|purpose|resident\s*status|gender|relationship|basis)\s*(?:no\.?|number|code|status)?\s*(?:is|as|:|-)\s+",
    r"^(?:it\s+is|it'?s|that\s+is|that'?s|staying\s+(?:in|at)|i\s+live\s+(?:in|at)|from)\s+",
    r"^(?:నా|మా)\s+[\u0C00-\u0C7Fa-z0-9\s]+?\s+(?:వచ్చేసి|అనేది)\s+",
    r"^(?:मेरा|मेरी|हमारा)\s+[\u0900-\u097Fa-z0-9\s]+?\s+(?:है|हैं)\s+",
)

_NAME_PREFIXES = (
    r"^(?:(?:please\s+)?(?:put|write|enter)\s+)?my\s+full\s+name\s+(?:is|as)\s+",
    r"^(?:(?:please\s+)?(?:put|write|enter)\s+)?my\s+name\s+(?:is|as)\s+",
    r"^name\s+(?:is|as)\s+",
    r"^i\s+am\s+",
    r"^this\s+is\s+",
    r"^(?:నా|మా)\s+పూర్తి\s+పేరు\s+(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^(?:నా|మా)\s+పేరు\s+(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^పేరు\s+(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^मेरा\s+पूरा\s+नाम\s+",
    r"^मेरा\s+नाम\s+",
    r"^नाम\s+",
    *NAME_PREFIXES_EXTRA,
)

_DISTRICT_PREFIXES = (
    r"^i\s+(?:live|am)\s+(?:in|from)\s+",
    r"^my\s+(?:home\s+)?district\s+(?:is|name\s+is)\s+",
    r"^district\s+(?:name\s+)?(?:is|name\s+is)?\s*[:\-]?\s*",
    r"^from\s+",
    r"^(?:నా|మా|మాది)\s*(?:ఊరు\s+)?జిల్లా\s+(?:పేరు\s+)?(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^మాది\s+(?=[^\s,]+\s*(?:జిల్లా|తాలూకా|మండలం))",
    r"^జిల్లా\s+(?:పేరు\s+)?(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^పేరు\s+(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^मेरा\s+(?:गृह\s+)?जिला\s+(?:का\s+नाम\s+)?",
    r"^मेरे\s+जिले\s+का\s+नाम\s+",
    r"^जिला\s+(?:का\s+नाम\s+)?",
    *DISTRICT_PREFIXES_EXTRA,
)

_MANDAL_PREFIXES = (
    r"^my\s+(?:mandal|taluk|tehsil)\s+(?:is|name\s+is)\s+",
    r"^(?:mandal|taluk|tehsil)\s+(?:is|name\s+is)?\s*",
    r"^(?:నా|మా|మాది)\s*మండలం\s+(?:పేరు\s+)?(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^(?:నా|మా|మాది)\s*తాలూకా\s+(?:పేరు\s+)?(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^(?:మండలం|తాలూకా)\s+(?:పేరు\s+)?(?:వచ్చేసి\s+|అనేది\s+)?",
    r"^मेरा\s+(?:मंडल|ब्लॉक)\s+",
    r"^मेरी\s+तहसील\s+",
    r"^(?:मंडल|तहसील|ब्लॉक)\s+",
)

_ADDRESS_PREFIXES = (
    r"^(?:my|our)\s+(?:home|village|residential)?\s*address\s+(?:is|as)\s*[:\-]?\s*",
    r"^(?:my|our)\s+village\s+(?:name\s+)?(?:is|as)\s*[:\-]?\s*",
    r"^address\s*(?:is|as)?\s*[:\-]?\s*",
    r"^i\s+live\s+(?:in|at)\s+",
    r"^(?:నా|మా|మాది)\s*(?:ఇంటి\s+|ఊరి\s+|గ్రామ\s+)?(?:చిరునామా|అడ్రస్|అడ్రెస్|అడ్రెస్సు|ఊరు|పల్లె|పల్లెటూరు|గ్రామం)\s*(?:వచ్చేసి|అనేది)?\s*[:\-]?\s*",
    r"^(?:చిరునామా|అడ్రస్|అడ్రెస్|అడ్రెస్సు)\s*(?:వచ్చేసి|అనేది)?\s*[:\-]?\s*",
    r"^(?:मेरा|हमारा)\s+(?:घर\s+का\s+|गाँव\s+का\s+)?(?:पता|अड्रेस|एड्रेस)\s*[:\-]?\s*",
    r"^(?:पता|अड्रेस|एड्रेस)\s*[:\-]?\s*",
)

_EN_NUM_WORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

_HI_NUM_WORDS: dict[str, int] = {
    "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12,
    "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19,
    "बीस": 20, "पच्चीस": 25, "तीस": 30, "पैंतीस": 35, "चालीस": 40, "पैंतालीस": 45,
    "पचास": 50, "पचपन": 55, "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरसठ": 63,
    "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67, "सरसठ": 67, "अड़सठ": 68,
    "उनहत्तर": 69, "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73,
    "चौहत्तर": 74, "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78,
    "उनासी": 79, "अस्सी": 80, "पचासी": 85, "नब्बे": 90, "पचानवे": 95, "सौ": 100,
}

_TE_TENS: dict[str, int] = {
    "పది": 10, "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40,
    "యాభై": 50, "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "వంద": 100,
}

_TE_ONES: dict[str, int] = {
    "సున్నా": 0, "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5,
    "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9,
}

_MONTH_NAMES: dict[str, int] = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    "జనవరి": 1, "ఫిబ్రవరి": 2, "మార్చి": 3, "ఏప్రిల్": 4, "మే": 5, "జూన్": 6,
    "జులై": 7, "ఆగస్టు": 8, "సెప్టెంబర్": 9, "అక్టోబర్": 10, "నవంబర్": 11, "డిసెంబర్": 12,
    "जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6,
    "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "अक्टूबर": 10, "नवंबर": 11, "दिसंबर": 12,
}


def normalize_digits(text: str) -> str:
    return text.translate(_INDIC_DIGITS_MAP)


_HI_COMPOUND_WORDS: dict[str, int] = {
    **_HI_NUM_WORDS,
    "डेढ़": 1500, "ढाई": 2500, "अढ़ाई": 2500, "पातिक": 2500,
}


def parse_spoken_number(text: str) -> int | None:
    """Parse simple and rural compound spoken numbers in English, Hindi, and Telugu."""
    tokens = re.sub(r"[.!?,।-]+", " ", text.lower()).split()
    if not tokens:
        return None

    # Special Indian colloquial fractions with 'hazar' / 'వేలు' (e.g., 'अढ़ाई हजार' -> 2500, 'डेढ़ हजार' -> 1500)
    for tok in tokens:
        if tok in ("डेढ़", "ढाई", "अढ़ाई"):
            return _HI_COMPOUND_WORDS[tok]

    # Compound Hindi parser: "<n> हजार <m> सौ" / "<n> हजार" / "<m> सौ"
    hi_total = 0
    hi_current = 0
    hi_matched = False
    for tok in tokens:
        if tok in _HI_NUM_WORDS:
            hi_current += _HI_NUM_WORDS[tok]
            hi_matched = True
        elif tok in ("सौ",):
            hi_current = (hi_current or 1) * 100
            hi_matched = True
        elif tok in ("हजार", "हज़ार"):
            hi_total += (hi_current or 1) * 1000
            hi_current = 0
            hi_matched = True
        elif tok in ("लाख",):
            hi_total += (hi_current or 1) * 100000
            hi_current = 0
            hi_matched = True
    if hi_matched:
        return hi_total + hi_current

    # Compound Telugu parser: e.g., "రెండు వేల ఐదు వందలు" -> 2500, "పాతిక వందలు" -> 2500, "అరవై ఏడు" -> 67
    te_total = 0
    te_current = 0
    te_matched = False
    for tok in tokens:
        if tok in _TE_TENS:
            te_current += _TE_TENS[tok]
            te_matched = True
        elif tok in _TE_ONES:
            te_current += _TE_ONES[tok]
            te_matched = True
        elif tok == "పాతిక":
            te_current += 25
            te_matched = True
        elif tok in ("వంద", "వందలు", "వందల"):
            te_current = (te_current or 1) * 100
            te_matched = True
        elif tok in ("వెయ్యి", "వేలు", "వేల"):
            te_total += (te_current or 1) * 1000
            te_current = 0
            te_matched = True
    if te_matched:
        return te_total + te_current

    # English compound parser (up to thousands/hundreds)
    en_total = 0
    en_current = 0
    matched = False
    for tok in tokens:
        if tok in _EN_NUM_WORDS:
            en_current += _EN_NUM_WORDS[tok]
            matched = True
        elif tok == "hundred" and matched:
            en_current = (en_current or 1) * 100
        elif tok == "thousand":
            en_total += (en_current or 1) * 1000
            en_current = 0
            matched = True
    return (en_total + en_current) if matched else None


def _compute_span(raw_transcript: str, snippet: str) -> tuple[tuple[int, int] | None, str | None]:
    """Locate the supporting substring inside the original raw_transcript without altering raw_transcript."""
    if not snippet:
        return None, None
    idx = raw_transcript.find(snippet)
    if idx != -1:
        return (idx, idx + len(snippet)), raw_transcript[idx : idx + len(snippet)]
    lower_idx = raw_transcript.lower().find(snippet.lower())
    if lower_idx != -1:
        return (lower_idx, lower_idx + len(snippet)), raw_transcript[lower_idx : lower_idx + len(snippet)]
    return None, snippet


def _strip_conversational_wrappers(text: str, field_prefixes: tuple[str, ...]) -> str:
    """Strip field-specific conversational framing without blindly deleting words inside names/addresses."""
    out = re.sub(r"[।.!?,]+$", "", text.strip()).strip()
    for _ in range(5):
        prev = out
        for pat in _CONVERSATIONAL_LEAD_FILLERS:
            out = re.sub(pat, "", out, flags=re.IGNORECASE).strip()
        for pat in field_prefixes:
            out = re.sub(pat, "", out, flags=re.IGNORECASE).strip()
        for pat in _CONVERSATIONAL_LEAD_FILLERS:
            out = re.sub(pat, "", out, flags=re.IGNORECASE).strip()
        out = re.sub(r"^[:\-–—,]+\s*", "", out).strip()
        for pat in _CONVERSATIONAL_TRAIL_FILLERS:
            out = re.sub(pat, "", out, flags=re.IGNORECASE).strip()
        out = re.sub(r"[।.!?,]+$", "", out).strip()
        if out == prev:
            break
    return out


def _match_field_alias(cleaned: str) -> tuple[str | None, str | None]:
    """Match a named field alias in Telugu, Hindi, or English and return any trailing inline value."""
    for field_name, aliases in _FIELD_ALIASES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            # Look for alias word/phrase
            pat = re.compile(rf"(?:^|\s)({re.escape(alias)})(?:\s|$)", re.IGNORECASE)
            m = pat.search(cleaned)
            if m:
                after = cleaned[m.end() :].strip()
                after = re.sub(r"^(?:to|as|is|కో|ను|కి|का|को)\s+", "", after, flags=re.IGNORECASE).strip()
                # Remove trailing/leading change verb if user said "పేరు మార్చండి" or "उम्र बदलो"
                for verb in _CHANGE_VERBS:
                    after = re.sub(
                        rf"(?:^|\s){re.escape(verb)}(?:\s|$)",
                        " ",
                        after,
                        flags=re.IGNORECASE,
                    ).strip()
                return field_name, (after or None)
    return None, None


_CAMERA_HELP_RE = re.compile(
    r"(?:look\s+(?:in|into|at)\s+(?:this|my|the)?\s*(?:document|paper|card|note|slip)|"
    r"(?:read|check|scan|see|view)\s+(?:this|my|the)?\s*(?:document|paper|card|note|slip|id)|"
    r"(?:open|turn\s+on|switch\s+on|start|use)\s+(?:the\s+)?camera|"
    r"show\s+(?:you\s+)?(?:on|via|through)\s+(?:the\s+)?camera|"
    r"(?:document|paper|card|id|slip|certificate|పత్రం|డాక్యుమెంట్|కాగితం|పేపర్).*?(?:ఇస్తాను|చూసి|చూడు|చూడ|చదవ|చెప్ప|చూపించ|నింపు|fill|scan|read|dunga|dekh|bhar)|"
    r"(?:అది|ఇది)\s*చూసి\s*(?:fill|నింపు|చెప్పు)|కెమెరా|"
    r"कागज़|दस्तावेज़|कार्ड.*?(?:देख|पढ़|बता|भर)|कैमरा)",
    re.IGNORECASE,
)

_EXPLAIN_FIELD_RE = re.compile(
    r"(?:what\s+does\s+(?:this|that)\s+mean|what\s+(?:is|are)\s+(?:this|that|you)\s+(?:field|asking|for)|"
    r"are\s+you\s+asking|explain\s+(?:this|it|that|the\s+field|in\s+simple)?|why\s+do\s+(?:you|they)\s+need|"
    r"don'?t\s+understand|confused\s+about|rented\s+house|temporary\s+or\s+permanent|"
    r"దీని\s+అర్థం|అర్థం\s+(?:కాలేదు|చెప్పండి|ఏమిటి)|వివరించండి|ఎందుకు\s+అడుగుతున్నారు|"
    r"అడుగుతున్నావా|అడుగుతున్నారా|ఏమి\s+అడుగుతున్నావ్|అద్దె\s+ఇల్లు|"
    r"इसका\s+क्या\s+मतलब|क्या\s+मतलब|क्या\s+पूछ\s+रहे|समझा(?:ओ|इए|एं)|क्यों\s+चाहिए|किराये\s+(?:के|का)\s+घर)",
    re.IGNORECASE,
)


def _normalize_spelled_utterance(raw_text: str, *, force_collapse: bool = False) -> str:
    """Collapse spoken letter-by-letter spelling (dots, commas, 'double X', 'A for Apple') into clean text."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    explicit_cue = bool(
        re.search(
            r"\b(?:spelling\s+(?:is|as|should\s+be|to)|spelled\s+(?:as|like)|spell\s+(?:it\s+as)?|it\s+(?:is\s+spelled|should\s+be)|"
            r"letters?\s+are|స్పెల్లింగ్|स्पेलिंग)\b",
            text,
            flags=re.IGNORECASE,
        )
    )
    text = re.sub(
        r"^(?:now\s+)?(?:please\s+)?(?:change\s+|make\s+|correct\s+|update\s+)?(?:the\s+|my\s+)?(?:name\s+)?(?:spelling\s+(?:is|as|should\s+be|to)|"
        r"spelled\s+(?:as|like)|spell\s+(?:it\s+as)?|it\s+(?:is\s+spelled|should\s+be)|make\s+it|"
        r"letters?\s+are|స్పెల్లింగ్|स्पेलिंग)\s*[:\-]?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    # Expand NATO / Indian phonetic cues only when repeated across >=2 segments (e.g. "S for Sun, U for Umbrella")
    phonetic_matches = list(
        re.finditer(
            r"(?:^|[\s,;]+)([A-Za-z])\s+(?:for|as\s+in|like)\s+[A-Za-z][A-Za-z0-9'\-]*",
            text,
            flags=re.IGNORECASE,
        )
    )
    if len(phonetic_matches) >= 2:
        covered = "".join(m.group(0) for m in phonetic_matches)
        if len(covered) >= len(text) * 0.55:
            expanded = "".join(m.group(1) for m in phonetic_matches)
            return expanded.capitalize() if expanded.isascii() else expanded

    # Handle spoken "capital X" inside letter runs
    working = re.sub(r"\bcapital\s+([A-Za-z])\b", r"\1", text, flags=re.IGNORECASE)
    # Handle spoken "double <letter>" and "triple <letter>" when spelling aloud
    working = re.sub(
        r"\bdouble[\s\-]+([A-Za-z])\b",
        lambda m: f"{m.group(1)} {m.group(1)}",
        working,
        flags=re.IGNORECASE,
    )
    working = re.sub(
        r"\btriple[\s\-]+([A-Za-z])\b",
        lambda m: f"{m.group(1)} {m.group(1)} {m.group(1)}",
        working,
        flags=re.IGNORECASE,
    )

    # Split on explicit "space" boundary or comma-separated letter runs ONLY if letters are being spelled
    word_segments = re.split(r"\bspace\b", working, flags=re.IGNORECASE)
    min_run = 2 if (explicit_cue or force_collapse) else 3
    collapsed_segments: list[str] = []
    changed_any = False

    for seg in word_segments:
        seg_clean = seg.strip()
        if not seg_clean:
            continue
        # Full utterance/segment is strictly single letters separated by spaces/dots/commas/hyphens
        # e.g. "S. U. N. I. T. H. A." or "S, U, N, I, T, H, A" or "A-K-H-I-L-A"
        letter_tokens = re.findall(r"[A-Za-z]+", seg_clean)
        if (
            len(letter_tokens) >= min_run
            and all(len(tok) == 1 for tok in letter_tokens)
            and re.fullmatch(r"(?:[A-Za-z][\s.,\-]*)+", seg_clean)
        ):
            collapsed_segments.append("".join(letter_tokens))
            changed_any = True
            continue

        # Otherwise preserve punctuation (like commas in addresses) and only collapse contiguous 3+ single-letter runs
        def _collapse_inline_run(match: re.Match[str]) -> str:
            nonlocal changed_any
            tokens = re.findall(r"[A-Za-z]", match.group(0))
            if len(tokens) >= 3:
                changed_any = True
                return "".join(tokens)
            return match.group(0)

        seg_updated = re.sub(
            r"\b[A-Za-z](?:[\s.\-,]+[A-Za-z]){2,}\.?(?=\s|,|$)",
            _collapse_inline_run,
            seg_clean,
        )
        collapsed_segments.append(seg_updated.strip())

    if not changed_any and len(word_segments) == 1 and working == text:
        return text

    joined = " ".join(part for part in collapsed_segments if part).strip()
    return joined or text


def _normalize_email_utterance(raw_text: str) -> str:
    """Normalize spoken email phrasing ('sunitha dot k at gmail dot com') into email format."""
    cleaned = _normalize_spelled_utterance(raw_text, force_collapse=True).lower()
    cleaned = re.sub(r"\s+at\s+the\s+rate(?:\s+of)?\s+", "@", cleaned)
    cleaned = re.sub(r"\s+at\s+", "@", cleaned)
    cleaned = re.sub(r"\s+dot\s+", ".", cleaned)
    cleaned = re.sub(r"\s+underscore\s+", "_", cleaned)
    cleaned = re.sub(r"\s+(?:hyphen|dash)\s+", "-", cleaned)
    if "@" in cleaned:
        local, domain = cleaned.split("@", 1)
        local = re.sub(r"\s+", "", local)
        domain = re.sub(r"\s+", "", domain)
        return f"{local}@{domain}"
    return cleaned


_REJECT_INLINE_STOPWORDS = {
    "not correct", "not right", "wrong", "incorrect", "false", "nope", "no",
    "change", "edit", "retry", "fix", "skip", "later", "cancel", "thank you",
    "thanks", "sir", "madam", "ji", "saar", "అండి", "కాదు", "తప్పు", "नहीं", "गलत",
}

_INLINE_REJECTION_RE = re.compile(
    r"^\s*(?:no|nope|wrong(?:\s+spelling)?|incorrect|not\s+(?:correct|right)|"
    r"కాదు|తప్పు|సరైనది\s+కాదు|नहीं|गलत|सही\s+नहीं)\s*[,.:;\-]+\s*(.+)$",
    re.IGNORECASE,
)


def parse_turn_intent(
    transcript: str,
    *,
    language_code: str = "en-IN",
    state: ConversationState = ConversationState.ASK_QUESTION,
) -> IntentMatch:
    """Interpret spoken confirmation, repeat, explain-field, correction, camera-help, skip, and field-change intents safely."""
    cleaned = re.sub(r"[.!?,।]+", " ", transcript.strip().lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return IntentMatch(intent="empty")

    words = set(cleaned.split())

    # Spoken request to inspect a document / open Live Camera ("I don't know, can you look into this document and tell me")
    if _CAMERA_HELP_RE.search(cleaned):
        return IntentMatch(intent="help_camera")

    # Plain-language Explain-My-Field request ("What does this mean?", "I live in a rented house...")
    if _EXPLAIN_FIELD_RE.search(cleaned):
        return IntentMatch(intent="explain_field")

    # Ambiguous uncertainty phrases must NEVER confirm a field
    if any(p in cleaned for p in _AMBIGUOUS_PHRASES):
        return IntentMatch(intent="ambiguous")

    # Skip intent
    if cleaned in _SKIP_TOKENS or any(tok in cleaned for tok in _SKIP_TOKENS if len(tok) > 3):
        return IntentMatch(intent="skip")

    # Repeat intent
    if any(p in cleaned for p in _REPEAT_PHRASES):
        return IntentMatch(intent="repeat")

    # Named-field change command (e.g., "change age", "పేరు మార్చండి", "उम्र बदलो")
    has_change_verb = any(
        re.search(rf"(?:^|\s){re.escape(v)}(?:\s|$)", cleaned) for v in _CHANGE_VERBS
    )
    if has_change_verb:
        target_field, inline_value = _match_field_alias(cleaned)
        if target_field:
            return IntentMatch(
                intent="change_field",
                target_field=target_field,
                inline_value=inline_value,
            )

    # Generic correction intent during confirmation
    if any(p in cleaned for p in _CORRECT_PHRASES):
        return IntentMatch(intent="correct")

    has_yes = cleaned in _YES_TOKENS or bool(words & _YES_TOKENS) or any(p in cleaned for p in _YES_PHRASES)
    has_no = cleaned in _NO_TOKENS or bool(words & _NO_TOKENS) or any(p in cleaned for p in _NO_PHRASES)

    # Conflicting yes + no signals in the same response are ambiguous — never auto-confirm
    if has_yes and has_no:
        return IntentMatch(intent="ambiguous")

    if has_no:
        if state == ConversationState.CONFIRM:
            m_rej = _INLINE_REJECTION_RE.match(transcript.strip())
            if m_rej:
                remainder = re.sub(
                    r"^(?:it(?:'s|\s+is)?|that(?:'s|\s+is)?|write|put|enter|spelling(?:\s+is)?|"
                    r"spelled\s+as|correct\s+(?:it\s+to|spelling\s+is)|"
                    r"నా\s+(?:పేరు\s+)?|అది\s+|मेरा\s+(?:नाम\s+)?|वह\s+)\s+",
                    "",
                    m_rej.group(1).strip(),
                    flags=re.IGNORECASE,
                ).strip(" .,!?।")
                if remainder and remainder.lower() not in _REJECT_INLINE_STOPWORDS and len(remainder) >= 2:
                    return IntentMatch(intent="no", inline_value=remainder)
        return IntentMatch(intent="no")
    if has_yes:
        if state == ConversationState.CONFIRM:
            return IntentMatch(intent="yes")
        # Outside CONFIRM, bare affirmative or pure confirmation phrase (with no digits/payload) confirms cleanly
        no_digits = not re.search(r"[\d\u0C66-\u0C6F\u0966-\u096F]", cleaned)
        pure_confirm_words = no_digits and len(words) <= 5 and all(
            w in _YES_MODIFIER_WORDS for w in words
        )
        pure_confirm_phrase = no_digits and len(words) <= 5 and any(p in cleaned for p in _YES_PHRASES)
        if cleaned in _YES_TOKENS or pure_confirm_words or pure_confirm_phrase:
            return IntentMatch(intent="yes")

    return IntentMatch(intent="answer")


def detect_intent(transcript: str) -> str:
    """Backward-compatible wrapper returning the intent string."""
    return parse_turn_intent(transcript).intent


_REASON_PREFIXES = (
    r"^(?:my\s+reason(?:\s+for\s+visit)?\s+is(?:\s+that)?|reason(?:\s+is)?|i\s+came(?:\s+here)?\s+(?:because|for)|i\s+am\s+here\s+(?:because|for)|my\s+symptoms?\s+(?:are|is))\s+",
    r"^(?:నాకు|నా|మాకు|నేను)?\s*(?:వచ్చిన\s+కారణం|ఆసుపత్రికి\s+వచ్చిన\s+కారణం|కారణం|సమస్య|బాధ)\s*(?:వచ్చేసి|ఏంటంటే|అంటే)?\s*[:\-]?\s*",
    r"^(?:నా|నాకు)\s+(?=కడుపు|తల|ఛాతీ|జ్వరం|దగ్గు|నొప్పి|వాంతులు|నీరసం|సమస్య|ఇబ్బంది)",
    r"^(?:వచ్చేసి|నాకు\s+వచ్చేసి|నేను\s+వచ్చేసి)\s+",
    r"^(?:मेरे\s+आने\s+का\s+कारण|मेरा\s+कारण|आने\s+का\s+कारण|समस्या)\s*(?:यह\s+है\s+कि|है\s+कि|है)?\s*[:\-]?\s*",
    r"^(?:मुझे|मेरा|मेरे)\s+(?=पेट|सिर|बुखार|खांसी|दर्द|उल्टी|कमजोरी|समस्या)",
)

_REASON_TRAIL_RE = re.compile(
    r"(?:,?\s*(?:అందుకే\s+వచ్చాను|అందుకని\s+వచ్చాను|అందువలన\s+వచ్చాను|అని\s+వచ్చాను|కోసం\s+వచ్చాను|కాబట్టి\s+వచ్చాను|ఇదే\s+(?:నా\s+)?కారణం|"
    r"इसलिए\s+(?:आया|आई)\s+हूँ|इसी\s+वजह\s+से\s+(?:आया|आई)\s+हूँ|के\s+लिए\s+(?:आया|आई)\s+हूँ|यही\s+कारण\s+है|"
    r"that(?:'s|\s+is)\s+why\s+i\s+came(?:\s+here)?|so\s+i\s+came(?:\s+here)?|for\s+that\s+i\s+came(?:\s+here)?))\s*[।.!?,]*$",
    re.IGNORECASE,
)


def _clean_reason_or_symptom_text(raw: str) -> str:
    """Strip native conversational visit framing while keeping the core clinical reason intact."""
    cleaned = _strip_conversational_wrappers(raw, _REASON_PREFIXES)
    for _ in range(3):
        prev = cleaned
        cleaned = _REASON_TRAIL_RE.sub("", cleaned).strip(" ,.;:!?।")
        cleaned = _strip_conversational_wrappers(cleaned, _REASON_PREFIXES)
        if cleaned == prev:
            break
    return cleaned


class DeterministicExtractor(AIExtractorInterface):
    """Deterministic field-specific parser & validator for Indian citizen forms."""

    def extract_field(
        self,
        *,
        form_type: FormType,
        field_name: str,
        transcript: str,
        language_code: str,
        field_kind: str | None = None,
    ) -> ExtractionResult:
        raw = transcript.strip()
        if not raw:
            return ExtractionResult(
                success=False,
                confidence=0.0,
                validation_passed=False,
                error_message=self._localized_error("empty", language_code),
                preserved_transcript=transcript,
            )

        if field_name == "full_name":
            return self._extract_name(raw, language_code)
        if field_name == "age":
            return self._extract_age(raw, form_type, language_code)
        if field_name == "contact_number" or field_kind == "phone":
            return self._extract_phone(raw, language_code)
        if field_name == "monthly_income":
            return self._extract_income(raw, language_code)
        if field_name == "district":
            return self._extract_district(raw, language_code)
        if field_name == "mandal":
            return self._extract_mandal(raw, language_code)
        if field_name == "address" or field_kind == "address":
            return self._extract_address(raw, language_code)
        if field_name == "date" or field_kind == "date":
            date_res = self._extract_date(raw, language_code)
            if not date_res.success and "age" in field_name.lower():
                age_res = self._extract_age(raw, form_type, language_code)
                if age_res.success:
                    return age_res
            return date_res
        if field_name == "account_number":
            return self._extract_account_number(raw, language_code)
        if field_name in ("reason_for_visit", "reported_symptoms"):
            return self._extract_free_text(raw, field_name, language_code)
        if field_kind == "number":
            if "age" in field_name.lower():
                return self._extract_age(raw, form_type, language_code)
            return self._extract_generic_number(raw, language_code)
        if "name" in field_name.lower():
            return self._extract_name(raw, language_code)

        if "mail" in field_name.lower() or field_kind == "email":
            cleaned_email = _normalize_email_utterance(_strip_conversational_wrappers(raw, _GENERIC_CUSTOM_PREFIXES))
            span, stext = _compute_span(raw, cleaned_email or raw)
            return ExtractionResult(
                success=True,
                value=cleaned_email or raw,
                confidence=0.92,
                validation_passed=True,
                preserved_transcript=raw,
                source_span=span,
                source_text=stext,
            )

        cleaned = _strip_conversational_wrappers(raw, _GENERIC_CUSTOM_PREFIXES)
        cleaned = _normalize_spelled_utterance(cleaned)
        if cleaned and cleaned.isascii() and len(cleaned.split()) <= 4 and cleaned.isupper() and any(c.isalpha() for c in cleaned):
            cleaned = " ".join(part.capitalize() for part in cleaned.split())
        span, stext = _compute_span(raw, cleaned or raw)
        return ExtractionResult(
            success=True,
            value=cleaned or raw,
            confidence=0.9,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def extract_multi_fields(
        self,
        *,
        form_type: FormType,
        allowed_fields: dict[str, str | None],
        transcript: str,
        language_code: str,
        custom_labels: dict[str, str] | None = None,
    ) -> dict[str, ExtractionResult]:
        """One-shot extraction for utterances containing 2+ explicitly cued fields."""
        raw = (transcript or "").strip()
        if not raw:
            return {}

        # Split only around explicit field cues or strong separators so single addresses aren't broken up.
        segments = re.split(
            r"\s*[,;।|\n]+\s*|"
            r"\s+(?=(?:my\s+)?(?:full\s+name|applicant\s+name|father(?:'s)?\s+name|name|age|district|address|"
            r"phone|mobile|contact(?:\s+number)?|monthly\s+income|income|salary|reason|symptoms|"
            r"నా\s+పేరు|పేరు|వయస్సు|జిల్లా|చిరునామా|ఫోన్|మొబైల్|ఆదాయం|"
            r"मेरा\s+नाम|नाम|उम्र|जिला|पता|मोबाइल|फोन|आय)\b)",
            raw,
            flags=re.IGNORECASE,
        )
        segments = [s.strip() for s in segments if s and s.strip()]
        if len(segments) < 2:
            return {}

        cue_rules: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
            (("full_name", "applicant_name"), ("my name is", "full name", "applicant name", "name is", "name:", "నా పేరు", "పేరు", "मेरा नाम", "नाम")),
            (("age",), ("age", "years old", "yrs", "వయస్సు", "వయసు", "उम्र", "साल", "आयु")),
            (("contact_number", "mobile_number", "phone"), ("phone", "mobile", "contact", "ఫోన్", "మొబైల్", "నంబర్", "मोबाइल", "फोन", "नंबर")),
            (("district",), ("district", "జిల్లా", "जिला")),
            (("monthly_income",), ("monthly income", "income", "salary", "rupees", "ఆదాయం", "నెలవారీ ఆదాయం", "आय", "मासिक आय")),
            (("address",), ("address", "house no", "colony", "చిరునామా", "ప్రాంతం", "पता", "मकान")),
            (("reason_for_visit",), ("reason", "problem", "visit", "కారణం", "कारण")),
            (("reported_symptoms",), ("symptom", "fever", "pain", "cough", "లక్షణ", "ज्वर", "बुखार", "लक्षण")),
        ]

        results: dict[str, ExtractionResult] = {}
        for seg in segments:
            seg_low = seg.lower()
            matched_target: str | None = None

            # Match custom field labels explicitly first if provided
            if custom_labels:
                for fname, lbl in custom_labels.items():
                    if fname in allowed_fields and lbl and lbl.lower() in seg_low:
                        matched_target = fname
                        break

            if not matched_target:
                for candidate_names, cues in cue_rules:
                    if any(cue in seg_low for cue in cues):
                        for cname in candidate_names:
                            if cname in allowed_fields:
                                matched_target = cname
                                break
                        if not matched_target:
                            # Match suffix/custom field names like *_name or *_phone
                            for fname, kind in allowed_fields.items():
                                if candidate_names[0] == "contact_number" and kind == "phone":
                                    matched_target = fname
                                    break
                                if candidate_names[0] == "age" and (kind == "number" or "age" in fname):
                                    matched_target = fname
                                    break
                        break

            if not matched_target or matched_target in results:
                continue

            cleaned_seg = seg
            if custom_labels and matched_target in custom_labels:
                lbl = custom_labels[matched_target]
                cleaned_seg = re.sub(rf"^{re.escape(lbl)}\s*[:\-]?\s*", "", cleaned_seg, flags=re.IGNORECASE).strip()
            if matched_target == "district":
                cleaned_seg = re.sub(
                    r"^(?:district|dist\.?|జిల్లా|जिला)\s*[:\-]?\s*",
                    "",
                    cleaned_seg,
                    flags=re.IGNORECASE,
                ).strip()
            elif matched_target == "address":
                cleaned_seg = re.sub(
                    r"^(?:address|చిరునామా|पता)\s*[:\-]?\s*",
                    "",
                    cleaned_seg,
                    flags=re.IGNORECASE,
                ).strip()

            ext = self.extract_field(
                form_type=form_type,
                field_name=matched_target,
                transcript=cleaned_seg,
                language_code=language_code,
                field_kind=allowed_fields.get(matched_target),
            )
            if ext.success and ext.validation_passed:
                results[matched_target] = ext

        return results if len(results) >= 2 else {}

    def _extract_name(self, raw: str, language_code: str) -> ExtractionResult:
        cleaned = _normalize_spelled_utterance(raw.strip())
        name = _strip_conversational_wrappers(cleaned, _NAME_PREFIXES)
        name = _normalize_spelled_utterance(name)
        # Clean Latin casing into proper Title Case when spoken all-lower or all-upper
        if name.isascii() and (name.islower() or name.isupper()):
            name = " ".join(part.capitalize() for part in name.split())
        if len(name) < 2 or re.fullmatch(r"[\d\W_]+", name):
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("name", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, name)
        return ExtractionResult(
            success=True,
            value=name,
            confidence=0.95,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_age(
        self, raw: str, form_type: FormType, language_code: str
    ) -> ExtractionResult:
        normalized = normalize_digits(raw)
        match = re.search(r"\b(\d{1,3})\b", normalized)
        if match:
            age = int(match.group(1))
            span: tuple[int, int] | None = (match.start(1), match.end(1))
            stext: str | None = raw[match.start(1) : match.end(1)] if len(raw) == len(normalized) else match.group(1)
        else:
            age = parse_spoken_number(raw)
            span, stext = _compute_span(raw, raw)

        if age is None:
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("age", language_code),
                preserved_transcript=raw,
            )
        min_age = 18 if form_type == FormType.PENSION else 0
        if age < min_age or age > 120:
            return ExtractionResult(
                success=False,
                confidence=0.4,
                validation_passed=False,
                error_message=self._localized_error("age_range", language_code),
                preserved_transcript=raw,
                source_span=span,
                source_text=stext,
            )
        warning = None
        if form_type == FormType.PENSION and age < 60:
            warning = self._localized_warning("pension_age_under_60", language_code)
        return ExtractionResult(
            success=True,
            value=age,
            confidence=0.95,
            validation_passed=True,
            warning_message=warning,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_phone(self, raw: str, language_code: str) -> ExtractionResult:
        normalized = normalize_digits(raw)
        # Match distinct phone span (optional +91/0 followed by 10 digits with optional spaces/dashes)
        # so unrelated numbers elsewhere in the sentence (e.g. age) are never concatenated.
        phone_match = re.search(
            r"(?:(?:\+?91[\s-]*)?0?([6-9](?:[\s-]?\d){9}))\b",
            normalized,
        )
        if phone_match:
            digits = re.sub(r"\D", "", phone_match.group(1))
            span: tuple[int, int] | None = (phone_match.start(1), phone_match.end(1))
            stext: str | None = phone_match.group(1)
        else:
            digits = re.sub(r"\D", "", normalized)
            if len(digits) == 12 and digits.startswith("91"):
                digits = digits[2:]
            elif len(digits) == 11 and digits.startswith("0"):
                digits = digits[1:]
            span, stext = None, None
            # Spoken 10-digit word fallback when user dictates single digits or "double X" / "triple X"
            if not digits:
                spoken_digits: list[str] = []
                repeat_mult = 1
                for tok in re.sub(r"[,.\-।?!]+", " ", raw.lower()).split():
                    if tok in ("double", "డబుల్", "डबल"):
                        repeat_mult = 2
                        continue
                    if tok in ("triple", "ట్రిపుల్", "ट्रिपल"):
                        repeat_mult = 3
                        continue
                    digit_char: str | None = None
                    if tok in SPOKEN_DIGIT_WORDS_ALL:
                        digit_char = SPOKEN_DIGIT_WORDS_ALL[tok]
                    elif len(tok) == 1 and tok.isdigit():
                        digit_char = tok
                    if digit_char is not None:
                        spoken_digits.extend([digit_char] * repeat_mult)
                    repeat_mult = 1
                if len(spoken_digits) == 10:
                    digits = "".join(spoken_digits)
                    span, stext = _compute_span(raw, raw)

        if len(digits) != 10 or digits[0] not in ("6", "7", "8", "9"):
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("phone", language_code),
                preserved_transcript=raw,
            )
        return ExtractionResult(
            success=True,
            value=digits,
            confidence=0.97,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_income(self, raw: str, language_code: str) -> ExtractionResult:
        normalized = normalize_digits(raw).lower().replace(",", "")
        if any(word in normalized for word in ("zero", "nil", "none", "సున్నా", "शून्य")):
            span, stext = _compute_span(raw, raw)
            return ExtractionResult(
                success=True,
                value=0,
                confidence=0.95,
                validation_passed=True,
                preserved_transcript=raw,
                source_span=span,
                source_text=stext,
            )

        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|వేలు|వెయ్యి|हजार|लाख)?",
            normalized,
        )
        if not match:
            spoken = parse_spoken_number(raw)
            if spoken is not None:
                span, stext = _compute_span(raw, raw)
                return ExtractionResult(
                    success=True,
                    value=spoken,
                    confidence=0.9,
                    validation_passed=True,
                    preserved_transcript=raw,
                    source_span=span,
                    source_text=stext,
                )
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("income", language_code),
                preserved_transcript=raw,
            )
        base = float(match.group(1))
        unit = match.group(2) or ""
        multiplier = 1
        if unit in ("k", "thousand", "వేలు", "వెయ్యి", "हजार"):
            multiplier = 1000
        elif unit in ("lakh", "lakhs", "लाख"):
            multiplier = 100000

        amount = int(round(base * multiplier))
        if amount < 0 or amount > 10_000_000:
            return ExtractionResult(
                success=False,
                confidence=0.3,
                validation_passed=False,
                error_message=self._localized_error("income", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, match.group(0).strip())
        return ExtractionResult(
            success=True,
            value=amount,
            confidence=0.95,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_district(self, raw: str, language_code: str) -> ExtractionResult:
        cleaned = _strip_conversational_wrappers(raw, _DISTRICT_PREFIXES)
        # If user included "Warangal district, Telangana" or "Rangareddy district, Uppal mandal", isolate district name
        explicit = re.search(
            rf"(?:^|,\s*|\s)([^\d,]{{2,40}}?)\s+(?:district|జిల్లా|जिला|{DISTRICT_SUFFIX_RE_TOKENS})(?:\b|,|$)",
            cleaned,
            flags=re.IGNORECASE,
        )
        if explicit:
            district = _strip_conversational_wrappers(explicit.group(1), _DISTRICT_PREFIXES)
        else:
            district = re.sub(
                rf"\s+(?:district|జిల్లా|जिला|{DISTRICT_SUFFIX_RE_TOKENS})$",
                "",
                cleaned,
                flags=re.IGNORECASE,
            ).strip()
            if "," in district:
                district = district.split(",", 1)[0].strip()
            district = _strip_conversational_wrappers(district, _DISTRICT_PREFIXES)
        district = _normalize_spelled_utterance(district)
        if district.isascii() and (district.islower() or district.isupper()):
            district = " ".join(part.capitalize() for part in district.split())

        if len(district) < 2 or re.fullmatch(r"[\d\W_]+", district):
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("district", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, district)
        return ExtractionResult(
            success=True,
            value=district,
            confidence=0.93,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_mandal(self, raw: str, language_code: str) -> ExtractionResult:
        cleaned = _strip_conversational_wrappers(raw, _MANDAL_PREFIXES)
        explicit = re.search(
            r"(?:^|,\s*|\s)([A-Za-z\u0900-\u097F\u0C00-\u0C7F.\s]{2,40}?)\s+(?:mandal|tehsil|taluka|మండలం|మండల్|मंडल|तहसील)(?:\b|,|$)",
            cleaned,
            flags=re.IGNORECASE,
        )
        if explicit:
            mandal = explicit.group(1).strip()
            for pat in _MANDAL_PREFIXES:
                mandal = re.sub(pat, "", mandal, flags=re.IGNORECASE).strip()
        else:
            mandal = re.sub(
                r"\s+(?:mandal|tehsil|taluka|మండలం|మండల్|मंडल|तहसील)$",
                "",
                cleaned,
                flags=re.IGNORECASE,
            ).strip()
            if "," in mandal:
                mandal = mandal.split(",", 1)[0].strip()
        mandal = _normalize_spelled_utterance(mandal)
        if mandal.isascii() and (mandal.islower() or mandal.isupper()):
            mandal = " ".join(part.capitalize() for part in mandal.split())

        if len(mandal) < 2 or re.fullmatch(r"[\d\W_]+", mandal):
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("mandal", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, mandal)
        return ExtractionResult(
            success=True,
            value=mandal,
            confidence=0.93,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_address(self, raw: str, language_code: str) -> ExtractionResult:
        address = _strip_conversational_wrappers(raw, _ADDRESS_PREFIXES)
        address = _normalize_spelled_utterance(address)
        if len(address) < 4:
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("address", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, address)
        return ExtractionResult(
            success=True,
            value=address,
            confidence=0.92,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_date(self, raw: str, language_code: str) -> ExtractionResult:
        normalized = normalize_digits(raw).strip()
        parsed_date: dt.date | None = None
        matched_str = ""

        # ISO YYYY-MM-DD or YYYY.MM.DD
        m_iso = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", normalized)
        # Numeric DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, or DD MM YYYY
        m_dmy = re.search(r"\b(\d{1,2})[-/.\s](\d{1,2})[-/.\s](\d{4})\b", normalized)
        # Named month e.g. 15 August 1958 / 15 ఆగస్టు 1958
        m_named = re.search(
            r"\b(\d{1,2})\s+([A-Za-z\u0900-\u097F\u0C00-\u0C7F]+),?\s+(\d{4})\b",
            normalized,
        )

        try:
            if m_iso:
                y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
                parsed_date = dt.date(y, m, d)
                matched_str = m_iso.group(0)
            elif m_dmy:
                d, m, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
                parsed_date = dt.date(y, m, d)
                matched_str = m_dmy.group(0)
            elif m_named:
                d = int(m_named.group(1))
                month_tok = m_named.group(2).lower()
                m = _MONTH_NAMES.get(month_tok, 0)
                y = int(m_named.group(3))
                if m:
                    parsed_date = dt.date(y, m, d)
                    matched_str = m_named.group(0)
        except ValueError:
            parsed_date = None

        if parsed_date is None or parsed_date.year < 1900 or parsed_date.year > 2100:
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("date", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, matched_str)
        return ExtractionResult(
            success=True,
            value=parsed_date.isoformat(),
            confidence=0.96,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_generic_number(self, raw: str, language_code: str) -> ExtractionResult:
        """Extract any non-age numeric value cleanly (PIN codes, ward numbers, counts, amounts)."""
        normalized = normalize_digits(raw).strip()
        match = re.search(r"\b(\d+(?:[\s,-]\d+)*)\b", normalized)
        if match:
            clean_num = re.sub(r"[\s,]", "", match.group(1))
            span, stext = _compute_span(raw, match.group(0))
            return ExtractionResult(
                success=True,
                value=clean_num,
                confidence=0.95,
                validation_passed=True,
                preserved_transcript=raw,
                source_span=span,
                source_text=stext,
            )
        spoken = parse_spoken_number(raw)
        if spoken is not None:
            span, stext = _compute_span(raw, raw)
            return ExtractionResult(
                success=True,
                value=str(spoken),
                confidence=0.9,
                validation_passed=True,
                preserved_transcript=raw,
                source_span=span,
                source_text=stext,
            )
        return ExtractionResult(
            success=False,
            confidence=0.2,
            validation_passed=False,
            error_message=self._localized_error("empty", language_code),
            preserved_transcript=raw,
        )

    def _extract_account_number(self, raw: str, language_code: str) -> ExtractionResult:
        """Extract 9-18 digit numeric identifier strictly as a string, preserving leading zeros."""
        normalized = normalize_digits(raw)
        # Match digit sequences possibly separated by spaces/dashes (e.g. "0004 5129 876")
        match = re.search(r"\b(\d(?:[\s-]?\d){8,17})\b", normalized)
        if not match:
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("account_number", language_code),
                preserved_transcript=raw,
            )
        acct_str = re.sub(r"[\s-]", "", match.group(1))
        if not (9 <= len(acct_str) <= 18):
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("account_number", language_code),
                preserved_transcript=raw,
            )
        span, stext = _compute_span(raw, match.group(1))
        return ExtractionResult(
            success=True,
            value=acct_str,
            confidence=0.97,
            validation_passed=True,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    def _extract_free_text(
        self, raw: str, field_name: str, language_code: str
    ) -> ExtractionResult:
        cleaned = (
            _clean_reason_or_symptom_text(raw)
            if field_name in ("reason_for_visit", "reported_symptoms")
            else _strip_conversational_wrappers(raw, ())
        )
        if len(cleaned) < 2:
            return ExtractionResult(
                success=False,
                confidence=0.2,
                validation_passed=False,
                error_message=self._localized_error("empty", language_code),
                preserved_transcript=raw,
            )
        warning = None
        if field_name == "reported_symptoms":
            warning = self._localized_warning("symptom_unverified", language_code)
        span, stext = _compute_span(raw, cleaned)
        return ExtractionResult(
            success=True,
            value=cleaned,
            confidence=0.92,
            validation_passed=True,
            warning_message=warning,
            preserved_transcript=raw,
            source_span=span,
            source_text=stext,
        )

    @staticmethod
    def _localized_error(kind: str, language_code: str) -> str:
        extra_map = LOCALIZED_ERRORS_EXTRA.get(kind, {})
        if language_code in extra_map:
            return extra_map[language_code]
        lang = language_code if language_code in ("te-IN", "hi-IN", "en-IN") else "en-IN"
        messages = {
            "empty": {
                "te-IN": "స్పష్టమైన సమాధానం అందలేదు. దయచేసి మళ్ళీ చెప్పండి.",
                "hi-IN": "स्पष्ट उत्तर नहीं मिला। कृपया फिर से बोलें।",
                "en-IN": "Could not detect a clear answer. Please repeat.",
            },
            "name": {
                "te-IN": "దయచేసి సరైన పూర్తి పేరు చెప్పండి.",
                "hi-IN": "कृपया सही पूरा नाम बताएं।",
                "en-IN": "Please provide a valid full name.",
            },
            "age": {
                "te-IN": "వయస్సు అంకెలలో స్పష్టంగా చెప్పండి (ఉదాహరణకు: 65).",
                "hi-IN": "कृपया उम्र संख्या में बताएं (जैसे: 65)।",
                "en-IN": "Please say your age as a number (for example: 65).",
            },
            "age_range": {
                "te-IN": "దయచేసి సరైన వయస్సు (పెన్షన్‌కు 18–120 మధ్య) చెప్పండి.",
                "hi-IN": "कृपया सही उम्र बताएं (पेंशन के लिए 18 से 120 के बीच)।",
                "en-IN": "Please enter a valid age (18–120 for pension, 0–120 for hospital).",
            },
            "phone": {
                "te-IN": "దయచేసి 6, 7, 8 లేదా 9తో మొదలయ్యే 10 అంకెల మొబైల్ నంబర్ చెప్పండి.",
                "hi-IN": "कृपया 6, 7, 8 या 9 से शुरू होने वाला 10 अंकों का मोबाइल नंबर बताएं।",
                "en-IN": "Please provide a valid 10-digit Indian mobile number starting with 6–9.",
            },
            "income": {
                "te-IN": "దయచేసి నెలవారీ ఆదాయాన్ని రూపాయలలో చెప్పండి (ఉదా: 2500).",
                "hi-IN": "कृपया मासिक आय रुपये में बताएं (जैसे: 2500)।",
                "en-IN": "Please provide monthly income in rupees (for example: 2500).",
            },
            "district": {
                "te-IN": "దయచేసి మీ జిల్లా పేరు స్పష్టంగా చెప్పండి.",
                "hi-IN": "कृपया अपने जिले का नाम स्पष्ट बताएं।",
                "en-IN": "Please provide a valid district name.",
            },
            "mandal": {
                "te-IN": "దయచేసి మీ మండలం పేరు స్పష్టంగా చెప్పండి.",
                "hi-IN": "कृपया अपने मंडल या तहसील का नाम स्पष्ट बताएं।",
                "en-IN": "Please provide a valid mandal or tehsil name.",
            },
            "address": {
                "te-IN": "దయచేసి ఇంటి నంబర్ లేదా కాలనీతో కూడిన పూర్తి చిరునామా చెప్పండి.",
                "hi-IN": "कृपया घर नंबर या क्षेत्र सहित पूरा पता बताएं।",
                "en-IN": "Please provide a complete address.",
            },
            "date": {
                "te-IN": "దయచేసి సరైన తేదీని చెప్పండి (ఉదాహరణకు: 15-08-1958).",
                "hi-IN": "कृपया सही तारीख बताएं (जैसे: 15-08-1958)।",
                "en-IN": "Please provide a valid calendar date (for example: 15-08-1958).",
            },
            "account_number": {
                "te-IN": "దయచేసి 9 నుండి 18 అంకెల బ్యాంక్ ఖాతా నంబర్ చెప్పండి.",
                "hi-IN": "कृपया 9 से 18 अंकों की सही बैंक खाता संख्या बताएं।",
                "en-IN": "Please provide a valid 9 to 18 digit account number.",
            },
        }
        return messages[kind][lang]

    @staticmethod
    def _localized_warning(kind: str, language_code: str) -> str:
        lang = language_code if language_code in ("te-IN", "hi-IN", "en-IN") else "en-IN"
        warnings = {
            "pension_age_under_60": {
                "te-IN": "గమనిక: వృద్ధాప్య పెన్షన్‌కు సాధారణంగా 60+ వయస్సు ఉండాలి.",
                "hi-IN": "नोट: वृद्धावस्था पेंशन के लिए सामान्यतः 60+ वर्ष आयु आवश्यक होती है।",
                "en-IN": "Note: Old-age pension schemes typically require age 60 or above.",
            },
            "symptom_unverified": {
                "te-IN": "రోగి చెప్పిన లక్షణాలు మాత్రమే — డాక్టర్ నిర్ధారణ కాదు.",
                "hi-IN": "केवल रोगी द्वारा बताए गए लक्षण — चिकित्सकीय पुष्टि नहीं।",
                "en-IN": "User-reported symptoms only (not a verified medical observation).",
            },
        }
        return warnings[kind][lang]
