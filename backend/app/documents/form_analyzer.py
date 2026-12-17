"""Blank/printed paper form analyzer converting an uploaded form image or PDF into voice questions."""

from __future__ import annotations

import asyncio
import html
import io
import re
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image

from app.config import LANGUAGE_REGISTRY
from app.documents.base import (
    DocumentProviderError,
    MissingDocumentAPIKeyError,
    OCRBlock,
    UnsupportedDocumentError,
)
from app.documents.sarvam_ocr import SarvamDocumentOCRProvider
from app.documents.validators import DOCX_MIME, ValidatedDocument
from app.models import CustomFormFieldSpec, FormAnalyzeResponse
from app.security_guard import detect_sensitive_credential, get_sensitive_warning

_QUESTION_TEMPLATES: dict[str, str] = {
    "te-IN": "దయచేసి మీ {label} చెప్పండి.",
    "hi-IN": "कृपया अपना {label} बताएं।",
    "en-IN": "Please tell me your {label}.",
    "ta-IN": "தயவுசெய்து உங்கள் {label} சொல்லுங்கள்.",
    "kn-IN": "ದಯವಿಟ್ಟು ನಿಮ್ಮ {label} ತಿಳಿಸಿ.",
    "ml-IN": "ദയവായി നിങ്ങളുടെ {label} പറയൂ.",
    "bn-IN": "অনুগ্রহ করে আপনার {label} বলুন।",
    "mr-IN": "कृपया तुमचे {label} सांगा.",
    "gu-IN": "કૃપા કરીને તમારું {label} જણાવો.",
    "pa-IN": "ਕਿਰਪਾ ਕਰਕੇ ਆਪਣਾ {label} ਦੱਸੋ।",
    "or-IN": "ଦୟାକରି ଆପଣଙ୍କର {label} କୁହନ୍ତୁ।",
    "as-IN": "অনুগ্ৰহ কৰি আপোনাৰ {label} কওক।",
    "ur-IN": "براہ کرم اپنا {label} بتائیں۔",
}

_DEMO_FORM_TEMPLATES: dict[str, dict] = {
    "te-IN": {
        "title": "అప్‌లోడ్ చేసిన పౌర సేవా దరఖాస్తు ఫారం",
        "description": "అప్‌లోడ్ చేసిన ఫారం నుండి గుర్తించిన ప్రశ్నలు (వాయిస్ ద్వారా పూర్తి చేయండి).",
        "fields": [
            ("applicant_name", "దరఖాస్తుదారుని పూర్తి పేరు", "మీ పూర్తి పేరు ఏమిటి?", "text", (0.10, 0.16, 0.45, 0.06)),
            ("father_spouse_name", "తండ్రి / భర్త పేరు", "మీ తండ్రి లేదా జీవిత భాగస్వామి పేరు చెప్పండి.", "text", (0.10, 0.26, 0.48, 0.06)),
            ("age", "వయస్సు", "మీ వయస్సు ఎంత?", "number", (0.10, 0.36, 0.22, 0.06)),
            ("address", "పూర్తి చిరునామా", "మీ పూర్తి చిరునామా చెప్పండి.", "address", (0.10, 0.46, 0.65, 0.08)),
            ("contact_number", "మొబైల్ నంబర్", "మీ 10 అంకెల మొబైల్ నంబర్ చెప్పండి.", "phone", (0.10, 0.58, 0.40, 0.06)),
        ],
    },
    "hi-IN": {
        "title": "अपलोड किया गया नागरिक सेवा आवेदन फॉर्म",
        "description": "आपके फॉर्म से पहचाने गए प्रश्न — बोलकर एक-एक करके भरें।",
        "fields": [
            ("applicant_name", "आवेदक का पूरा नाम", "आवेदक का पूरा नाम क्या है?", "text", (0.10, 0.16, 0.45, 0.06)),
            ("father_spouse_name", "पिता / जीवनसाथी का नाम", "पिता या जीवनसाथी का नाम बताएं।", "text", (0.10, 0.26, 0.48, 0.06)),
            ("age", "उम्र", "आपकी उम्र क्या है?", "number", (0.10, 0.36, 0.22, 0.06)),
            ("address", "पूरा पता", "कृपया अपना पूरा पता बताएं।", "address", (0.10, 0.46, 0.65, 0.08)),
            ("contact_number", "मोबाइल नंबर", "अपना 10 अंकों का मोबाइल नंबर बताएं।", "phone", (0.10, 0.58, 0.40, 0.06)),
        ],
    },
    "en-IN": {
        "title": "Uploaded Citizen Service Application Form",
        "description": "Detected fields from your uploaded paper form. Answer step-by-step by voice.",
        "fields": [
            ("applicant_name", "Applicant Full Name", "What is the applicant's full name?", "text", (0.10, 0.16, 0.45, 0.06)),
            ("father_spouse_name", "Father / Spouse Name", "What is your father's or spouse's name?", "text", (0.10, 0.26, 0.48, 0.06)),
            ("age", "Age", "What is your age in years?", "number", (0.10, 0.36, 0.22, 0.06)),
            ("address", "Residential Address", "Please tell me your full residential address.", "address", (0.10, 0.46, 0.65, 0.08)),
            ("contact_number", "Mobile Number", "What is your 10-digit mobile number?", "phone", (0.10, 0.58, 0.40, 0.06)),
        ],
    },
}


def _slugify_field_name(raw_label: str, idx: int, seen: set[str]) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", raw_label.lower()).strip("_")
    if not clean or len(clean) < 2:
        clean = f"field_{idx}"
    clean = clean[:40].strip("_") or f"field_{idx}"
    base = clean
    suffix = 2
    while clean in seen:
        clean = f"{base[:34]}_{suffix}"
        suffix += 1
    seen.add(clean)
    return clean


def _infer_field_kind(label: str) -> str:
    low = label.lower()
    if re.search(r"(\[\s*\]|☐|☑|\btick\b|\bcheck\b|\bconsent\b|\bagree\b)", low):
        return "checkbox"
    if re.search(r"(\bgender\b|\bsex\b|\bcategory\b|\bmarital\b|\byes\s*/\s*no\b|\bmale\s*/\s*female\b)", low):
        return "choice"
    if re.search(r"(\bphone\b|\bmobile\b|\bcontact\b|\btel\b|ఫోన్|మొబైల్|मोबाइल|फोन|தொலைபேசி|ದೂರವಾಣಿ|ഫോൺ)", low):
        return "phone"
    if re.search(r"(\bdate\b|\bdob\b|\bbirth\b|తేదీ|తారీఖు|तारीख|जन्म|दिनांक|தேதி)", low):
        return "date"
    if re.search(r"(\baddress\b|\bvillage\b|\bmandal\b|\bward\b|\bstreet\b|\bresidential\b|చిరునామా|ఊరు|గ్రామం|మండలం|पता|गाँव)", low):
        return "address"
    if re.search(r"(\bage\b|\bincome\b|\bsalary\b|\bamount\b|\bpincode\b|\bpin\s*code\b|\byears\b|వయస్సు|ఆదాయం|उम्र|आय)", low):
        return "number"
    return "text"


def _infer_field_options(label: str, field_kind: str) -> list[str]:
    if field_kind not in ("choice", "checkbox"):
        return []
    low = label.lower()
    if "male" in low and "female" in low:
        return ["Female", "Male", "Other"]
    if "yes" in low and "no" in low:
        return ["Yes", "No"]
    if field_kind == "checkbox":
        return ["Yes", "No"]
    return []


def _make_localized_question(label: str, language_code: str) -> str:
    tpl = _QUESTION_TEMPLATES.get(language_code, _QUESTION_TEMPLATES["en-IN"])
    return tpl.format(label=label)


_NON_FIELD_HEADER_RE = re.compile(
    r"^(?:form\s*[-\d]+|part\s*[-\da-z]+|section\s*[-\da-z]+|appendix|schedule|"
    r"application\s+form(?:\s+for)?|registration\s+form|declaration(?:\s+to\s+be|\b)|"
    r"instructions?(?:\s+for\s+filling)?\s*:?|notes?:?|important:?|for\s+office\s+use\s+only|official\s+use\s+only|"
    r"for\s+update(?:,|\s+additional\s+information)?|additional\s+information\s*:?|"
    r"demographic\s+information\b|for\s+document[-\s]+based\s+enrolment|for\s+hof[-\s]+based\s+enrolment|"
    r"details\s+of\s+hof\s*:?$|address\s*:?$|type\s+of\s+(?:documents|proof\s+of\s+relationship)\b|"
    r"passport\s+size\s+photo|paste\s+photo|affix\s+photo|see\s+(?:rule|paragraph|list)|"
    r"signature\s+of\s+(?:the\s+)?(?:applicant|verifier|hof|officer|authority|guardian|parent)|"
    r"applicant(?:'s)?\s+signature|verifier(?:'s)?\s+(?:signature|name|stamp|seal)|"
    r"signature\s*/\s*thumb\s+impression|thumb\s+impression|name\s+of\s+(?:the\s+)?verifier|"
    r"date\s+and\s+time\s*$|stamp\s*(?:/|and)?\s*seal|office\s+seal|"
    r"s\.?\s*no\.?$|sl\.?\s*no\.?$|sr\.?\s*no\.?$|serial\s+no\.?$|particulars$|details$|remarks$|"
    r"page\s+\d+(?:\s+of\s+\d+)?)\b",
    re.IGNORECASE,
)

_SKIP_LAYOUT_TAGS: frozenset[str] = frozenset({"header", "footer", "page_number", "footnote", "image-caption"})

_DECLARATION_OR_INFO_RE = re.compile(
    r"(?:\b(?:i\s+hereby\s+(?:confirm|declare|give\s+my\s+consent)|i\s+confirm\s+the\s+identity|"
    r"i\s+understand\s+that\s+if\s+the\s+above|please\s+follow\s+the\s+instructions|"
    r"please\s+fill\s+as\s+given|mandatory\s+or\s+optional|fee\s+for\s+enrolment|"
    r"list\s+of\s+acceptable\s+supporting\s+documents|enrolment\s+and\s+update\s+services)\b)",
    re.IGNORECASE,
)

_TABLE_INFO_HEADER_RE = re.compile(
    r"(?:<th\b[^>]*>\s*(?:instruction|mandatory\s+or|fee)\b|<td\b[^>]*>\s*enrolment\s*</td>\s*<td\b[^>]*>\s*free\s*</td>)",
    re.IGNORECASE,
)


def _strip_verbose_notes(text: str) -> str:
    """Remove parenthetical instructions/footnotes from labels while keeping short semantic acronyms like (POI)."""
    cleaned = re.sub(r"\{[^}]*\}", "", text)
    cleaned = re.sub(r"\((?:see|please|for\s+declared|for\s+update|only\s+for|in\s+case|omitting)[^)]*\)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\((?:mandatory|optional)\)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bdate\s+of\s+birth\s*:?\s*\(ddmmyyyy\)\s*or\s+age\s*:?\s*years", "Date of Birth / Age", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_cell_text(raw_html: str) -> str:
    """Convert one HTML cell or line fragment into clean plain text while marking checkboxes as '[ ] '."""
    text = re.sub(r"<input[^>]*type=['\"]?checkbox['\"]?[^>]*>", "[ ] ", raw_html, flags=re.IGNORECASE)
    text = re.sub(r"<input[^>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<br\s*/?>\s*(?=(?:\([a-z0-9]{1,3}\)|[0-9]{1,2}[.)]))", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    out_lines: list[str] = []
    for part in text.splitlines():
        p = re.sub(r"^[\s*#>-]+", "", part)
        p = re.sub(r"\*{2,}", "", p)
        p = re.sub(r"\s+", " ", p).strip()
        if p:
            out_lines.append(p)
    return "\n".join(out_lines)


def _extract_lines_with_cell_boxes(
    raw_text: str,
    block_bbox: tuple[float, float, float, float] | None,
) -> list[tuple[str, tuple[float, float, float, float] | None]]:
    """Extract clean field candidate lines plus approximate 2D row/col cell boxes for HTML tables."""
    if not raw_text:
        return []
    if "<tr" not in raw_text.lower():
        if "<" in raw_text and ">" in raw_text:
            clean_txt = re.sub(r"<br\s*/?>", "\n", raw_text, flags=re.IGNORECASE)
            clean_txt = re.sub(r"</(?:p|div|li|h[1-6])>", "\n", clean_txt, flags=re.IGNORECASE)
            results: list[tuple[str, tuple[float, float, float, float] | None]] = []
            for part in clean_txt.splitlines():
                line = _clean_cell_text(part)
                if line and not re.fullmatch(r"[\d.\-/:()]+", line):
                    results.append((line, block_bbox))
            return results
        return [
            (re.sub(r"\s+", " ", ln).strip(), block_bbox)
            for ln in raw_text.splitlines()
            if ln.strip() and not re.fullmatch(r"[\d.\-/:()]+", ln.strip())
        ]

    if _TABLE_INFO_HEADER_RE.search(raw_text):
        return []

    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw_text, flags=re.IGNORECASE | re.DOTALL)
    if not rows:
        return []
    total_rows = max(1, len(rows))
    out: list[tuple[str, tuple[float, float, float, float] | None]] = []
    for r_idx, row_html in enumerate(rows):
        cells = re.findall(r"<(t[dh])\b([^>]*)>(.*?)</\1>", row_html, flags=re.IGNORECASE | re.DOTALL)
        spans: list[int] = []
        for tag, attrs, _ in cells:
            m = re.search(r'colspan=["\']?(\d+)', attrs, flags=re.IGNORECASE)
            spans.append(max(1, int(m.group(1)) if m else 1))
        total_cols = max(1, sum(spans))
        col_cursor = 0
        for (tag, _attrs, cell_inner), c_span in zip(cells, spans):
            if tag.lower() == "th":
                col_cursor += c_span
                continue
            cell_txt = _clean_cell_text(cell_inner)
            for sub_line in cell_txt.splitlines():
                if sub_line and not re.fullmatch(r"[\d.\-/:()]+", sub_line):
                    cell_bbox = block_bbox
                    if block_bbox is not None:
                        bx, by, bw, bh = block_bbox
                        cx = bx + bw * (col_cursor / total_cols)
                        cw = bw * (c_span / total_cols)
                        cy = by + bh * (r_idx / total_rows)
                        ch = bh / total_rows
                        cell_bbox = (round(cx, 4), round(cy, 4), round(cw, 4), round(ch, 4))
                    out.append((sub_line, cell_bbox))
            col_cursor += c_span
    return out


def _extract_checkbox_options(text: str) -> str | None:
    """Detect inline Yes/No or option lists such as '( ) Yes ( ) No' or '[ ] Male [ ] Female'."""
    opts = re.findall(r"(?:\[\s*\]|\(\s*\)|☐|□)\s*([A-Za-z0-9\u0900-\u0DFF/]+)", text)
    clean_opts = [o.strip() for o in opts if o.strip()]
    if len(clean_opts) >= 2:
        return ", ".join(clean_opts[:5])
    if re.search(r"\b(?:yes\s*/\s*no|yes\s+or\s+no)\b", text, re.IGNORECASE):
        return "Yes / No"
    return None


@dataclass
class BlankFormAnalyzer:
    """Extracts structured voice-fillable field definitions from any blank paper form upload."""

    sarvam_api_key: str = ""
    sarvam_endpoint_url: str = "https://api.sarvam.ai/doc-ai/v1/job/extract"
    default_demo_mode: bool = True
    template_storage_dir: str = ""

    def _save_template_asset(self, validated: ValidatedDocument) -> str | None:
        """Persist a safe normalized copy of the uploaded blank form for in-place PDF filling."""
        if not self.template_storage_dir or len(validated.document_bytes) < 64:
            return None
        try:
            dest_dir = Path(self.template_storage_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            template_id = uuid.uuid4().hex
            if validated.is_pdf:
                (dest_dir / f"{template_id}.pdf").write_bytes(validated.document_bytes)
                return template_id
            with Image.open(io.BytesIO(validated.document_bytes)) as img:
                rgb = img.convert("RGB")
                max_w = 1600
                if rgb.width > max_w:
                    new_h = max(1, int(rgb.height * (max_w / rgb.width)))
                    rgb = rgb.resize((max_w, new_h), Image.Resampling.LANCZOS)
                rgb.save(dest_dir / f"{template_id}.png", format="PNG")
            return template_id
        except Exception:
            return None

    def _build_demo_fields(self, language_code: str, filename: str) -> FormAnalyzeResponse:
        lang = language_code if language_code in LANGUAGE_REGISTRY else "en-IN"
        tpl = _DEMO_FORM_TEMPLATES.get(lang)
        if not tpl:
            # Generate localized questions using regional template & clear English-compatible base labels
            base_fields = _DEMO_FORM_TEMPLATES["en-IN"]["fields"]
            specs = [
                CustomFormFieldSpec(
                    name=name,
                    label=label,
                    question=_make_localized_question(label, lang),
                    field_kind=kind,  # type: ignore[arg-type]
                    required=True,
                    bbox=bbox,
                )
                for name, label, _q, kind, bbox in base_fields
            ]
            title = f"{_DEMO_FORM_TEMPLATES['en-IN']['title']}"
            desc = _DEMO_FORM_TEMPLATES["en-IN"]["description"]
        else:
            specs = [
                CustomFormFieldSpec(
                    name=name,
                    label=label,
                    question=question,
                    field_kind=kind,  # type: ignore[arg-type]
                    required=True,
                    bbox=bbox,
                )
                for name, label, question, kind, bbox in tpl["fields"]
            ]
            title = tpl["title"]
            desc = tpl["description"]

        clean_stem = re.sub(r"\.[a-z0-9]{2,5}$", "", filename or "", flags=re.IGNORECASE)
        clean_stem = re.sub(r"[_-]+", " ", clean_stem).strip()
        if clean_stem and not clean_stem.lower().startswith("demo"):
            title = f"{title} ({clean_stem[:42]})"

        return FormAnalyzeResponse(
            title=title,
            description=desc,
            language_code=lang,
            provider="demo-form-analyzer",
            is_demo=True,
            fields=specs,
            warnings=[
                "Review detected questions below — you can edit, add, or remove any question before starting voice fill."
            ],
        )

    def parse_blocks_to_fields(
        self,
        *,
        blocks: list[OCRBlock],
        language_code: str,
        filename: str,
        skipped_sensitive: list[str] | None = None,
    ) -> list[CustomFormFieldSpec]:
        """Identify ALL real form prompts cleanly from parsed OCR blocks across pages."""
        seen_names: set[str] = set()
        seen_labels: set[str] = set()
        specs: list[CustomFormFieldSpec] = []

        label_hint_re = re.compile(
            r"(name|applicant|candidate|patient|beneficiary|student|father|mother|spouse|husband|wife|guardian|"
            r"age|dob|birth|gender|sex|blood|category|caste|religion|nationality|marital|widow|"
            r"address|permanent|present|correspondence|house|street|locality|city|town|village|district|"
            r"mandal|taluk|tehsil|state|pincode|pin\s*code|mobile|phone|email|telephone|"
            r"account|bank|branch|ifsc|income|salary|occupation|pension|ration|ward|school|class|"
            r"date|place|reason|symptoms|declaration|defect|vision|hearing|medical|epilepsy|"
            r"peculiarity|spectacles|glasses|disability|nominee|department|id|no\.?|number|"
            r"[\u0900-\u0DFF]{2,}|^\s*\(?[a-z0-9]{1,3}\)?\s*[.)]|:|\?|_{2,}|\.{3,})",
            re.IGNORECASE,
        )

        for block in blocks:
            if getattr(block, "layout_tag", "") in _SKIP_LAYOUT_TAGS:
                continue
            for line, line_bbox in _extract_lines_with_cell_boxes(block.text or "", block.bbox):
                if len(line) < 2 or len(line) > 360:
                    continue
                line = _strip_verbose_notes(line)
                if _DECLARATION_OR_INFO_RE.search(line):
                    continue
                if detect_sensitive_credential(line):
                    if skipped_sensitive is not None:
                        skipped_sensitive.append(line[:60])
                    continue
                if _NON_FIELD_HEADER_RE.search(line):
                    continue
                if line.isupper() and "_" not in line and ":" not in line and len(line.split()) <= 6:
                    continue
                if not label_hint_re.search(line):
                    continue

                options_hint = _extract_checkbox_options(line)

                # Strip numbering prefix "(a)", "1.", "(i)", "1)" & verbose notes/checkboxes
                cleaned = re.sub(
                    r"^\s*(?:\([a-z0-9]{1,3}\)|[0-9]{1,2}[.)-])\s*",
                    "",
                    line,
                    flags=re.IGNORECASE,
                )
                cleaned = re.sub(r"(?:\[\s*\]|\(\s*\)|☐|□)\s*[A-Za-z0-9\u0900-\u0DFF/]+(?:\s+OR\s+)?", "", cleaned, flags=re.IGNORECASE)
                cleaned = _strip_verbose_notes(cleaned)
                cleaned = re.sub(r"[_.\s:：\-/*]{2,}$", "", cleaned).rstrip(":").rstrip("*").strip()

                # Split "Label : _____" without chopping longer questions before ':' unless RHS looks blank or choice-only
                if ":" in cleaned:
                    left, right = cleaned.split(":", 1)
                    if 2 <= len(left.strip()) <= 85 and (
                        not right.strip()
                        or options_hint is not None
                        or len(right.strip()) <= 25
                        or "_" in right
                        or "." in right
                    ):
                        cleaned = left.strip()

                cleaned = _strip_verbose_notes(cleaned).rstrip(":").rstrip("*").strip()
                if len(cleaned) < 2 or len(cleaned) > 100:
                    continue
                if _NON_FIELD_HEADER_RE.search(cleaned) or _DECLARATION_OR_INFO_RE.search(cleaned):
                    continue
                low_key = re.sub(r"\s+", " ", cleaned.lower())
                if low_key in seen_labels:
                    continue
                seen_labels.add(low_key)

                field_name = _slugify_field_name(cleaned, len(specs) + 1, seen_names)
                kind = _infer_field_kind(cleaned)
                opts = (
                    [o.strip() for o in re.split(r"[,/|]+", options_hint) if o.strip()]
                    if options_hint
                    else _infer_field_options(cleaned, kind)
                )
                conf = round(max(0.0, min(1.0, float(getattr(block, "confidence", 0.88) or 0.88))), 2)
                opt_bboxes: dict[str, tuple[float, float, float, float]] = {}
                if opts and line_bbox and len(line) > 0:
                    bx, by, bw, bh = line_bbox
                    line_len = max(1, len(line))
                    for opt in opts:
                        pos = line.lower().find(opt.lower())
                        if pos >= 0:
                            # Place tick slightly before the option text where the [ ] box sits
                            frac = max(0.0, (pos - 2) / line_len)
                            ox = min(0.95, bx + frac * bw)
                            opt_bboxes[opt] = (round(ox, 4), by, 0.025, bh)
                if cleaned.endswith("?"):
                    q_text = f"{cleaned} ({options_hint})" if options_hint else cleaned
                else:
                    q_text = _make_localized_question(cleaned, language_code)
                    if options_hint:
                        q_text = f"{q_text} ({options_hint})"

                specs.append(
                    CustomFormFieldSpec(
                        name=field_name,
                        label=cleaned,
                        question=q_text,
                        field_kind=kind,  # type: ignore[arg-type]
                        required=True,
                        options=opts,
                        option_bboxes=opt_bboxes,
                        bbox=line_bbox,
                        page_num=getattr(block, "page", 1) or 1,
                        confidence=conf,
                        needs_review=conf < 0.75,
                    )
                )
                if len(specs) >= 25:
                    return specs
        return specs

    def _extract_docx_blocks(self, data: bytes) -> list[OCRBlock]:
        """Parse paragraphs and table rows natively from Word .docx files."""
        blocks: list[OCRBlock] = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        lines: list[str] = []
        for elem in root.iter():
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag in ("p", "tr"):
                texts = [t.text for t in elem.iter() if t.tag.rsplit("}", 1)[-1] == "t" and t.text]
                joined = re.sub(r"\s+", " ", "".join(texts)).strip()
                if joined:
                    lines.append(joined)
        if lines:
            blocks.append(OCRBlock(text="\n".join(lines), confidence=0.92, page=1))
        return blocks

    async def analyze(
        self,
        *,
        validated: ValidatedDocument,
        filename: str,
        language_code: str,
        force_live: bool | None = None,
    ) -> FormAnalyzeResponse:
        lang = language_code if language_code in LANGUAGE_REGISTRY else "en-IN"
        use_live = (not self.default_demo_mode) if force_live is None else force_live
        template_id = self._save_template_asset(validated)

        if validated.content_type == DOCX_MIME:
            blocks = self._extract_docx_blocks(validated.document_bytes)
            skipped_sensitive: list[str] = []
            specs = self.parse_blocks_to_fields(
                blocks=blocks,
                language_code=lang,
                filename=filename,
                skipped_sensitive=skipped_sensitive,
            )
            warnings: list[str] = []
            if skipped_sensitive:
                if not specs:
                    return FormAnalyzeResponse(
                        title="Sensitive Credential Document Flagged",
                        description="",
                        language_code=lang,
                        provider="word-docx-parser",
                        is_demo=False,
                        fields=[],
                        advisory_filename_warning=validated.advisory_filename_warning,
                        warnings=[get_sensitive_warning(lang)],
                    )
                warnings.append(
                    f"Flagged and excluded sensitive credential field(s): {', '.join(skipped_sensitive[:4])}. "
                    f"{get_sensitive_warning(lang)}"
                )
            if not specs:
                fallback = self._build_demo_fields(lang, filename)
                specs = fallback.fields
                warnings.append("Could not find clear form labels in this Word document; loaded standard editable questions.")
            clean_stem = re.sub(r"\.[a-z0-9]{2,5}$", "", filename or "", flags=re.IGNORECASE)
            clean_stem = re.sub(r"[_-]+", " ", clean_stem).strip()
            return FormAnalyzeResponse(
                title=f"Uploaded Form — {clean_stem[:42]}" if clean_stem else "Uploaded Word Form",
                description="Converted to an editable digital form. Review fields and answer by voice.",
                language_code=lang,
                provider="word-docx-parser",
                is_demo=False,
                fields=specs,
                template_id=template_id,
                advisory_filename_warning=validated.advisory_filename_warning,
                warnings=warnings,
            )

        if not use_live:
            resp = self._build_demo_fields(lang, filename)
            resp.template_id = template_id
            resp.advisory_filename_warning = validated.advisory_filename_warning
            return resp

        if not self.sarvam_api_key.strip():
            raise MissingDocumentAPIKeyError(
                "SARVAM_API_KEY is not configured. Add it on the backend or use Demo Mode."
            )

        parse_url = self.sarvam_endpoint_url.strip()
        if parse_url.endswith("/extract"):
            parse_url = parse_url[: -len("/extract")] + "/parse"
        elif not parse_url.endswith("/parse"):
            parse_url = parse_url.rstrip("/") + "/parse"

        helper = SarvamDocumentOCRProvider(
            api_key=self.sarvam_api_key,
            endpoint_url=parse_url,
            timeout_seconds=25.0,
            poll_interval_seconds=0.8,
            max_polls=20,
        )
        base_job_url = helper._job_base_url()
        headers = {"api-subscription-key": helper.api_key}
        files = {"file": (filename or "form.jpg", validated.document_bytes, validated.content_type)}
        data = {"language": lang, "output_format": "json", "mode": "basic"}

        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                submit_res = await client.post(parse_url, headers=headers, files=files, data=data)
                helper._raise_for_http_status(submit_res, stage="submit")
                payload = submit_res.json()

                job_id = payload.get("job_id")
                if job_id:
                    status_val = payload.get("status", "pending")
                    for _ in range(helper.max_polls):
                        if status_val in ("completed", "partially_completed"):
                            break
                        if status_val in ("failed", "rejected"):
                            raise DocumentProviderError(
                                f"Sarvam Document AI parse job ended with status '{status_val}'."
                            )
                        await asyncio.sleep(helper.poll_interval_seconds)
                        status_res = await client.get(f"{base_job_url}/{job_id}/status", headers=headers)
                        helper._raise_for_http_status(status_res, stage="status")
                        status_val = status_res.json().get("status", "pending")
                    if status_val not in ("completed", "partially_completed"):
                        raise DocumentProviderError("Sarvam Document AI form analysis timed out.")
                    results_res = await client.get(f"{base_job_url}/{job_id}/results", headers=headers)
                    helper._raise_for_http_status(results_res, stage="results")
                    payload = results_res.json()

            parsed = helper._parse_result_payload(
                payload,
                lang,
                image_size=(validated.width, validated.height),
            )
            blocks = list(parsed.blocks)
            if not blocks and isinstance(payload, dict):
                raw_text = str(payload.get("text") or payload.get("markdown") or "").strip()
                if raw_text:
                    blocks = [OCRBlock(text=raw_text, confidence=0.8)]

            skipped_sensitive: list[str] = []
            specs = self.parse_blocks_to_fields(
                blocks=blocks,
                language_code=lang,
                filename=filename,
                skipped_sensitive=skipped_sensitive,
            )
            warnings: list[str] = []
            if skipped_sensitive:
                if not specs:
                    return FormAnalyzeResponse(
                        title="Sensitive Credential Document Flagged",
                        description="",
                        language_code=lang,
                        provider="sarvam-doc-ai",
                        is_demo=False,
                        fields=[],
                        advisory_filename_warning=validated.advisory_filename_warning,
                        warnings=[get_sensitive_warning(lang)],
                    )
                warnings.append(
                    f"Flagged and excluded sensitive credential field(s): {', '.join(skipped_sensitive[:4])}. "
                    f"{get_sensitive_warning(lang)}"
                )
            if not specs:
                fallback = self._build_demo_fields(lang, filename)
                specs = fallback.fields
                warnings.append(
                    "Could not clearly read printed field labels from this image; loaded standard editable civic questions so you can customize and fill by voice."
                )

            clean_stem = re.sub(r"\.[a-z0-9]{2,5}$", "", filename or "", flags=re.IGNORECASE)
            clean_stem = re.sub(r"[_-]+", " ", clean_stem).strip()
            title = f"Uploaded Form — {clean_stem[:42]}" if clean_stem else "Uploaded Custom Form"

            return FormAnalyzeResponse(
                title=title,
                description="Review or customize detected fields, then answer each question by voice.",
                language_code=lang,
                provider="sarvam-doc-ai",
                is_demo=False,
                fields=specs,
                template_id=template_id,
                advisory_filename_warning=validated.advisory_filename_warning,
                warnings=warnings,
            )
        except httpx.TimeoutException as exc:
            raise DocumentProviderError("Sarvam Document AI request timed out.") from exc
        except httpx.RequestError as exc:
            raise DocumentProviderError(
                f"Network error contacting Sarvam Document AI: {exc.__class__.__name__}"
            ) from exc
        except UnsupportedDocumentError:
            raise
