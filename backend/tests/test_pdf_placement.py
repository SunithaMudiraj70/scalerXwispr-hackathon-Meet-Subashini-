"""Exact answer placement on uploaded PDF forms (geometry-based, no OCR needed)."""

from __future__ import annotations

import io
import re
from types import SimpleNamespace as NS

import pdfplumber
from reportlab.pdfgen import canvas

from app.forms.pdf_generator import _overlay_uploaded_template
from app.forms.pdf_placement import place_answers
from app.models import CustomFormFieldSpec, CustomFormSchema, FieldData, FieldStatus


def _blank_form(path) -> None:
    """Synthetic form: boxed table rows, option checkboxes, digit cells, an empty text span."""
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica-Bold", 11)

    def row(y):  # table row border
        c.line(40, y, 555, y)

    row(800); row(770); row(740); row(700); row(660)
    c.drawString(46, 780, "Purpose:")
    c.rect(110, 778, 10, 10); c.setFont("Helvetica", 11); c.drawString(124, 780, "Enrolment")
    c.drawString(190, 780, "OR")
    c.rect(215, 778, 10, 10); c.drawString(229, 780, "Update")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(46, 750, "Name:")
    c.drawString(46, 715, "Mobile number:")
    for i in range(10):
        c.rect(150 + i * 14, 710, 14, 18)
    c.drawString(46, 675, "PIN code:")
    for i in range(6):
        c.rect(110 + i * 14, 670, 14, 18)
    c.setFont("Helvetica", 9)
    for y in range(600, 400, -14):  # filler body text so the page counts as a text PDF
        c.drawString(46, y, "Instructions: fill every section in capital letters and attach proof documents.")
    c.save()


def _specs():
    mk = lambda n, l, k="text": NS(name=n, label=l, field_kind=k, page_num=1)  # noqa: E731
    return [mk("purpose", "Purpose"), mk("name", "Name"), mk("mobile", "Mobile number", "phone"), mk("pin", "PIN code", "number")]


def test_places_tick_text_and_digit_cells_inside_the_real_boxes(tmp_path) -> None:
    pdf = tmp_path / "form.pdf"
    _blank_form(pdf)
    res = place_answers(
        pdf, 1, _specs(),
        {"purpose": "Update", "name": "ASHA RANI", "mobile": "+91 98480 12345", "pin": "500039"},
    )
    assert res.usable and res.handled == {"purpose", "name", "mobile", "pin"}
    ticks = [o for o in res.ops if o.kind == "tick"]
    assert len(ticks) == 1 and 214 <= ticks[0].box.x0 <= 218  # the box next to "Update", not "Enrolment"
    digits = {o.field: [d for d in res.ops if d.field == o.field and d.kind == "digit"] for o in res.ops if o.kind == "digit"}
    assert "".join(d.text for d in digits["mobile"]) == "9848012345"  # +91 prefix dropped, one digit per cell
    assert "".join(d.text for d in digits["pin"]) == "500039"
    assert all(150 <= d.x <= 150 + 10 * 14 for d in digits["mobile"])
    name_op = next(o for o in res.ops if o.kind == "text")
    assert name_op.x > 80  # starts after the "Name:" label, not on top of it


def test_choice_value_that_matches_no_option_is_not_guessed(tmp_path) -> None:
    pdf = tmp_path / "form.pdf"
    _blank_form(pdf)
    res = place_answers(pdf, 1, _specs()[:1], {"purpose": "Cancellation"})
    assert res.usable and "purpose" not in res.handled and not res.ops


def test_scanned_pdf_without_text_layer_reports_not_usable(tmp_path) -> None:
    pdf = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(595, 842))
    c.rect(40, 700, 200, 20)
    c.save()
    assert place_answers(pdf, 1, _specs(), {"name": "X"}).usable is False


def test_overlay_writes_answers_into_the_original_pdf_pages(tmp_path) -> None:
    out = tmp_path / "out"
    (out / "_templates").mkdir(parents=True)
    tid = "a" * 32
    _blank_form(out / "_templates" / f"{tid}.pdf")
    specs = [
        CustomFormFieldSpec(name="purpose", label="Purpose", question="Purpose?", bbox=(0.9, 0.9, 0.05, 0.02)),
        CustomFormFieldSpec(name="name", label="Name", question="Name?", bbox=(0.9, 0.1, 0.05, 0.02)),
        CustomFormFieldSpec(name="mobile", label="Mobile number", question="Mobile?", field_kind="phone", bbox=(0.9, 0.5, 0.05, 0.02)),
    ]
    schema = CustomFormSchema(title="Test form", fields=specs, template_id=tid)
    fd = lambda n, l, v: FieldData(field_name=n, label=l, value=v, status=FieldStatus.CONFIRMED)  # noqa: E731
    fields = {"purpose": fd("purpose", "Purpose", "Update"), "name": fd("name", "Name", "ASHA RANI"),
              "mobile": fd("mobile", "Mobile number", "9848012345")}
    summary = io.BytesIO()
    canvas.Canvas(summary).save()
    data = _overlay_uploaded_template(
        output_dir=str(out), custom_schema=schema, fields=fields, font_name="Helvetica",
        preview_mode=True, summary_pdf_bytes=summary.getvalue(),
    )
    assert data
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        words = pdf.pages[0].extract_words()
    name_words = [w for w in words if w["text"] in ("ASHA", "RANI")]
    assert name_words, "answer text must be drawn on the original page"
    label = next(w for w in words if w["text"] == "Name:")
    assert all(abs(w["top"] - label["top"]) < 8 and w["x0"] > label["x1"] for w in name_words)
    assert re.search(r"9848012345", "".join(w["text"] for w in words if w["text"].isdigit()))
