"""ReportLab PDF generator for Subashini completed forms."""

from __future__ import annotations

import io
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.forms.definitions import resolve_form_definition
from app.models import AssistanceMetadata, CustomFormSchema, FieldData, FieldStatus, FormType

# Candidate Unicode fonts on Windows and Debian/Ubuntu Linux so Indian regional scripts render cleanly.
_FONT_CANDIDATES: dict[str, list[str]] = {
    "telugu": [
        "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-telugu/Lohit-Telugu.ttf",
        "C:/Windows/Fonts/gautami.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "devanagari": [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
        "/usr/share/fonts/truetype/lohit-deva/Lohit-Devanagari.ttf",
        "C:/Windows/Fonts/mangal.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "tamil": [
        "/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-tamil/Lohit-Tamil.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "kannada": [
        "/usr/share/fonts/truetype/noto/NotoSansKannada-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-kannada/Lohit-Kannada.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "malayalam": [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-malayalam/Lohit-Malayalam.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "bengali": [
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf",
        "/usr/share/fonts/truetype/lohit-beng/Lohit-Bengali.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "gujarati": [
        "/usr/share/fonts/truetype/noto/NotoSansGujarati-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-gujarati/Lohit-Gujarati.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "gurmukhi": [
        "/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-punjabi/Lohit-Gurmukhi.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "odia": [
        "/usr/share/fonts/truetype/noto/NotoSansOriya-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-odia/Lohit-Odia.ttf",
        "/usr/share/fonts/truetype/lohit-orya/Lohit-Odia.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
    ],
    "urdu": [
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ],
    "latin": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ],
}

_LANGUAGE_FONT_BUCKET: dict[str, str] = {
    "te-IN": "telugu",
    "hi-IN": "devanagari",
    "mr-IN": "devanagari",
    "ta-IN": "tamil",
    "kn-IN": "kannada",
    "ml-IN": "malayalam",
    "bn-IN": "bengali",
    "as-IN": "bengali",
    "gu-IN": "gujarati",
    "pa-IN": "gurmukhi",
    "or-IN": "odia",
    "ur-IN": "urdu",
    "en-IN": "latin",
}


def _register_font_for_language(language_code: str) -> str:
    """Register a TTF/TTC font if available for the script, otherwise fall back to Helvetica."""
    bucket = _LANGUAGE_FONT_BUCKET.get(language_code, "latin")

    for group in (bucket, "latin"):
        font_alias = f"BoloFont_{group}"
        if font_alias in pdfmetrics.getRegisteredFontNames():
            return font_alias
        for path in _FONT_CANDIDATES[group]:
            if os.path.exists(path) and path.lower().endswith((".ttf", ".ttc")):
                try:
                    font = (
                        TTFont(font_alias, path, subfontIndex=0)
                        if path.lower().endswith(".ttc")
                        else TTFont(font_alias, path)
                    )
                    pdfmetrics.registerFont(font)
                    pdfmetrics.registerFontFamily(
                        font_alias,
                        normal=font_alias,
                        bold=font_alias,
                        italic=font_alias,
                        boldItalic=font_alias,
                    )
                    return font_alias
                except Exception:
                    continue
    return "Helvetica"


def _safe_pdf_text(text: str, font_name: str) -> str:
    """Escape XML entities and ensure text won't crash Helvetica if Unicode TTF is absent."""
    escaped = (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    if font_name == "Helvetica":
        # Replace non-latin1 characters gracefully only when no TTF font was available.
        return escaped.encode("latin-1", "replace").decode("latin-1")
    return escaped


def _draw_stamps_on_rect(
    cv: rl_canvas.Canvas,
    *,
    rect_x: float,
    rect_y: float,
    rect_w: float,
    rect_h: float,
    specs: list,
    fields: dict[str, FieldData],
    font_name: str,
    preview_mode: bool,
) -> None:
    """Draw confirmed/draft field answers cleanly beside each form label without covering printed text."""
    for fspec in specs:
        fname_low = (getattr(fspec, "name", "") or "").lower()
        if "signature" in fname_low:
            continue
        bbox = getattr(fspec, "bbox", None)
        fdata = fields.get(fspec.name)
        if not bbox or not fdata or fdata.value is None:
            continue

        raw_val = fdata.value
        if isinstance(raw_val, dict) and "value" in raw_val:
            raw_val = raw_val["value"]
        val_str = str(raw_val).strip()
        if not val_str:
            continue

        # If this field has per-option checkbox coordinates, draw a crisp tick inside the matching option box
        opt_bboxes = getattr(fspec, "option_bboxes", None) or {}
        if opt_bboxes:
            val_low = val_str.lower()
            matched_box = None
            for opt_label, obbox in opt_bboxes.items():
                if opt_label.lower() == val_low or val_low in opt_label.lower() or opt_label.lower() in val_low:
                    matched_box = obbox
                    break
            if matched_box:
                ox, oy, ow, oh = (float(matched_box[0]), float(matched_box[1]), float(matched_box[2]), float(matched_box[3]))
                tx = rect_x + ox * rect_w
                th = max(10.0, min(18.0, oh * rect_h))
                ty = max(rect_y + 4.0, rect_y + rect_h - (oy * rect_h) - th)
                cv.saveState()
                cv.setFont(font_name, 10.0)
                cv.setFillColor(colors.HexColor("#123B3A"))
                cv.drawString(tx, ty + 2.0, "✓")
                cv.restoreState()
                continue

        bx, by, bw, bh = (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
        # Place answer to the right of the label; only place inside right half if it's a wide full-row cell
        if bw >= 0.48:
            stamp_x_norm = min(0.82, bx + min(bw * 0.56, 0.42))
            stamp_w_norm = max(0.16, (bx + bw) - stamp_x_norm)
        else:
            stamp_x_norm = min(0.84, bx + bw + 0.012)
            stamp_w_norm = max(0.14, 0.96 - stamp_x_norm)

        x_pt = rect_x + stamp_x_norm * rect_w
        w_pt = max(48.0, min(rect_w - (x_pt - rect_x) - 4.0, stamp_w_norm * rect_w))
        h_pt = max(11.0, min(20.0, bh * rect_h))
        y_top_pt = rect_y + rect_h - (by * rect_h)
        y_bot_pt = max(rect_y + 4.0, y_top_pt - h_pt)

        cv.saveState()
        if preview_mode:
            cv.setStrokeColor(colors.HexColor("#17665C"))
            cv.setLineWidth(0.5)
            cv.line(x_pt, y_bot_pt + 1.5, x_pt + min(w_pt, 110.0), y_bot_pt + 1.5)

        if font_name == "Helvetica":
            val_str = val_str.encode("latin-1", "replace").decode("latin-1")

        fkind = getattr(fspec, "field_kind", "text")
        if fkind == "checkbox" and val_str.lower() in ("yes", "true", "1", "checked", "tick"):
            val_str = "✓"

        font_size = 8.2 if h_pt >= 14.0 else 7.4
        cv.setFont(font_name, font_size)
        cv.setFillColor(colors.HexColor("#0F172A"))
        max_chars = max(8, int(w_pt / (font_size * 0.52)))
        clipped = val_str if len(val_str) <= max_chars else val_str[: max_chars - 1] + "…"
        cv.drawString(x_pt + 2.0, y_bot_pt + max(2.5, (h_pt - font_size) * 0.4), clipped)
        cv.restoreState()


def _geometry_placement(pdf_path: Path, page_idx: int, page_specs: list, fields: dict[str, FieldData], font_name: str):
    """Try exact placement from the original PDF's own geometry; None when unavailable."""
    try:
        from app.forms.pdf_placement import place_answers
    except Exception:  # pragma: no cover - module/dependency missing
        return None
    values: dict[str, str] = {}
    for fspec in page_specs:
        fdata = fields.get(fspec.name)
        if not fdata or fdata.value is None or str(fdata.value).strip() == "":
            continue
        val = str(fdata.value).strip()
        if font_name == "Helvetica":
            val = val.encode("latin-1", "replace").decode("latin-1")
        values[fspec.name] = val
    try:
        return place_answers(pdf_path, page_idx, page_specs, values, font_name=font_name)
    except Exception:  # never break PDF export because of a placement problem
        return None


def _overlay_uploaded_template(
    *,
    output_dir: str,
    custom_schema: CustomFormSchema,
    fields: dict[str, FieldData],
    font_name: str,
    preview_mode: bool,
    summary_pdf_bytes: bytes,
) -> bytes | None:
    """If the uploaded blank form template exists on disk, fill it in-place and append summary."""
    tid = getattr(custom_schema, "template_id", None)
    if not tid or not re.fullmatch(r"[a-f0-9]{16,40}", tid):
        return None
    tpl_dir = (Path(output_dir) / "_templates").resolve()
    pdf_tpl = (tpl_dir / f"{tid}.pdf").resolve()
    img_tpl = (tpl_dir / f"{tid}.png").resolve()

    writer = PdfWriter()
    if pdf_tpl.parent == tpl_dir and pdf_tpl.exists():
        orig_reader = PdfReader(str(pdf_tpl))
        for page_idx, orig_page in enumerate(orig_reader.pages, start=1):
            pw = float(orig_page.mediabox.width)
            ph = float(orig_page.mediabox.height)
            page_specs = [f for f in custom_schema.fields if (getattr(f, "page_num", 1) or 1) == page_idx]
            if page_specs:
                ov_buf = io.BytesIO()
                cv = rl_canvas.Canvas(ov_buf, pagesize=(pw, ph))
                geo = _geometry_placement(pdf_tpl, page_idx, page_specs, fields, font_name)
                if geo is not None and geo.usable:
                    # Exact placement from the PDF's own boxes/cells. Answers we cannot place with
                    # confidence are skipped (they still appear on the appended summary page)
                    # because a wrong position is worse than a missing one.
                    from app.forms.pdf_placement import draw_ops

                    draw_ops(cv, ph, geo.ops, font_name, preview_mode=preview_mode)
                else:
                    # Scanned / text-less PDF: fall back to the approximate label bbox stamps.
                    _draw_stamps_on_rect(
                        cv,
                        rect_x=0.0,
                        rect_y=0.0,
                        rect_w=pw,
                        rect_h=ph,
                        specs=page_specs,
                        fields=fields,
                        font_name=font_name,
                        preview_mode=preview_mode,
                    )
                cv.showPage()
                cv.save()
                ov_buf.seek(0)
                ov_reader = PdfReader(ov_buf)
                orig_page.merge_page(ov_reader.pages[0])
            writer.add_page(orig_page)
    elif img_tpl.parent == tpl_dir and img_tpl.exists():
        page_w, page_h = A4
        margin = 18.0
        max_w = page_w - 2 * margin
        max_h = page_h - 2 * margin
        with Image.open(img_tpl) as im:
            iw, ih = im.size
        scale = min(max_w / max(1, iw), max_h / max(1, ih))
        draw_w = iw * scale
        draw_h = ih * scale
        draw_x = (page_w - draw_w) * 0.5
        draw_y = (page_h - draw_h) * 0.5

        bg_buf = io.BytesIO()
        cv = rl_canvas.Canvas(bg_buf, pagesize=A4)
        cv.drawImage(ImageReader(str(img_tpl)), draw_x, draw_y, width=draw_w, height=draw_h)
        _draw_stamps_on_rect(
            cv,
            rect_x=draw_x,
            rect_y=draw_y,
            rect_w=draw_w,
            rect_h=draw_h,
            specs=list(custom_schema.fields),
            fields=fields,
            font_name=font_name,
            preview_mode=preview_mode,
        )
        cv.showPage()
        cv.save()
        bg_buf.seek(0)
        bg_reader = PdfReader(bg_buf)
        for p in bg_reader.pages:
            writer.add_page(p)
    else:
        return None

    sum_reader = PdfReader(io.BytesIO(summary_pdf_bytes))
    for p in sum_reader.pages:
        writer.add_page(p)

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def generate_form_pdf(
    *,
    output_dir: str,
    session_id: str,
    form_type: FormType,
    language_code: str,
    fields: dict[str, FieldData],
    is_demo: bool,
    custom_schema: CustomFormSchema | None = None,
    assistance: AssistanceMetadata | None = None,
    output_stream: io.BytesIO | None = None,
    preview_mode: bool = False,
) -> Path | None:
    """Generate a structured, accessible PDF summarizing form fields (to disk or memory stream)."""
    filename = f"subashini_{form_type.value}_{session_id[:8]}.pdf"
    pdf_path: Path | None = None
    if output_stream is None:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        pdf_path = Path(output_dir) / filename

    font_name = _register_font_for_language(language_code)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BoloTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=18,
        textColor=colors.HexColor("#17665C"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "BoloSubtitle",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        textColor=colors.HexColor("#334155"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle(
        "BoloCell",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=16,
        textColor=colors.HexColor("#202B32"),
    )
    label_style = ParagraphStyle(
        "BoloLabel",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=16,
        textColor=colors.HexColor("#17665C"),
    )

    form_def = resolve_form_definition(form_type, language_code=language_code, custom_schema=custom_schema)
    english_title = form_def.titles["en-IN"]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    target_sink: object = io.BytesIO()
    doc = SimpleDocTemplate(
        target_sink,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Subashini - {english_title}",
    )

    story = []
    if is_demo or preview_mode:
        banner_parts = []
        if is_demo:
            banner_parts.append("DEMO MODE DOCUMENT - SAMPLE / PROTOTYPE OUTPUT")
        if preview_mode:
            banner_parts.append("DRAFT PREVIEW - AWAITING FINAL CITIZEN CONFIRMATION")
        banner = Table(
            [[Paragraph(f"<b>{' | '.join(banner_parts)}</b>", cell_style)]],
            colWidths=[174 * mm],
        )
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF3C7")),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#D97706")),
                    ("PADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(banner)
        story.append(Spacer(1, 8))

    story.append(Paragraph(_safe_pdf_text(f"Subashini - {english_title}", font_name), title_style))
    assistance_line = ""
    if assistance and assistance.assistance_mode == "assisted":
        helper_who = assistance.helper_name or "Family / Community Helper"
        if assistance.helper_role:
            helper_who += f" ({assistance.helper_role})"
        assistance_line = f" | Assistance: Assisted by {helper_who} [Citizen Consent Confirmed]"
    story.append(
        Paragraph(
            _safe_pdf_text(
                f"Session ID: {session_id} | Language: {language_code} | Generated: {generated_at}{assistance_line}",
                font_name,
            ),
            subtitle_style,
        )
    )

    is_custom = form_type == FormType.CUSTOM
    if is_custom:
        table_rows = [
            [
                Paragraph("<b>Form Field</b>", label_style),
                Paragraph("<b>Entered Value</b>" if preview_mode else "<b>Confirmed Value</b>", label_style),
            ]
        ]
        for idx, fdef in enumerate(form_def.fields, start=1):
            fdata = fields.get(fdef.name)
            english_label = fdef.labels["en-IN"]
            native_label = fdef.labels.get(language_code)
            display_label = (
                f"{idx}. {native_label} ({english_label})"
                if native_label and language_code != "en-IN" and native_label != english_label
                else f"{idx}. {english_label}"
            )
            val_text = str(fdata.value).strip() if fdata and fdata.value is not None else "—"
            table_rows.append(
                [
                    Paragraph(_safe_pdf_text(display_label, font_name), label_style),
                    Paragraph(_safe_pdf_text(val_text, font_name), cell_style),
                ]
            )
        table = Table(table_rows, colWidths=[76 * mm, 98 * mm], repeatRows=1)
    else:
        table_rows = [
            [
                Paragraph("<b>Field</b>", label_style),
                Paragraph("<b>Draft Value</b>" if preview_mode else "<b>Confirmed Value</b>", label_style),
                Paragraph("<b>Original Spoken Transcript</b>", label_style),
            ]
        ]

        for fdef in form_def.fields:
            fdata = fields.get(fdef.name)
            english_label = fdef.labels["en-IN"]
            native_label = fdef.labels.get(language_code)
            display_label = (
                f"{native_label} ({english_label})"
                if native_label and language_code != "en-IN"
                else english_label
            )
            if fdata and fdata.is_user_reported_symptom:
                display_label += " [User-Reported Only; Not Verified Medical Observation]"

            val_text = str(fdata.value) if fdata and fdata.value is not None else "Not Provided"
            if fdef.name == "monthly_income" and fdata and fdata.value is not None:
                val_text = f"INR {fdata.value}"
            if preview_mode and fdata and fdata.value is not None:
                if fdata.status == FieldStatus.CONFIRMED:
                    val_text += " [Confirmed]"
                elif fdata.status == FieldStatus.UNCERTAIN:
                    val_text += " [Needs Correction]"
                else:
                    val_text += " [Awaiting Confirmation]"
            raw_text = (fdata.raw_transcript or "-") if fdata else "-"
            if (
                assistance
                and assistance.assistance_mode == "assisted"
                and fdata
                and fdata.value is not None
            ):
                attr_note = "[Assisted w/ Consent]" if fdata.entered_by == "assisted_helper" else "[Citizen Direct]"
                raw_text = f"{raw_text} {attr_note}".strip()

            table_rows.append(
                [
                    Paragraph(_safe_pdf_text(display_label, font_name), label_style),
                    Paragraph(_safe_pdf_text(val_text, font_name), cell_style),
                    Paragraph(_safe_pdf_text(raw_text, font_name), cell_style),
                ]
            )

        table = Table(table_rows, colWidths=[54 * mm, 60 * mm, 60 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7F5EF")),
                ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 14))

    disclaimer = (
        "Draft Preview Notice: Values marked 'Awaiting Confirmation' have not yet been finalized by the citizen."
        if preview_mode
        else (
            "Verification Notice: This document was reviewed and explicitly confirmed by the citizen in Subashini. "
            "Subashini does NOT automatically submit forms to government portals or hospital systems. "
            "Please submit this printed or downloaded PDF at the authorized office or counter."
        )
    )
    if form_type == FormType.HOSPITAL:
        disclaimer += (
            " Medical Disclaimer: Reported symptoms reflect patient-stated inputs only and are not a "
            "verified clinical observation or diagnosis."
        )

    story.append(Paragraph(_safe_pdf_text(disclaimer, font_name), subtitle_style))

    doc.build(story)
    final_bytes = target_sink.getvalue()  # type: ignore[attr-defined]

    if (
        form_type == FormType.CUSTOM
        and custom_schema is not None
        and getattr(custom_schema, "template_id", None)
    ):
        overlaid = _overlay_uploaded_template(
            output_dir=output_dir,
            custom_schema=custom_schema,
            fields=fields,
            font_name=font_name,
            preview_mode=preview_mode,
            summary_pdf_bytes=final_bytes,
        )
        if overlaid:
            final_bytes = overlaid

    if output_stream is not None:
        output_stream.write(final_bytes)
    elif pdf_path is not None:
        pdf_path.write_bytes(final_bytes)
    return pdf_path
