"""Place confirmed answers onto the ORIGINAL uploaded PDF form using the PDF's own geometry.

Why this exists
---------------
Label bounding boxes from OCR/text parsing say where a *label* is, not where the empty
answer box is. Stamping next to the label puts values in the wrong cell (for example a name
inside the date-of-birth cells). For text-based (vector) PDFs the file itself contains every
word position and every checkbox / digit-cell rectangle, so we can:

* find each field's label by its text,
* tick the checkbox that sits next to the matching option word,
* write one character per digit cell (mobile, PIN, Aadhaar, DOB),
* write free text into the empty span right of the label, stopping at the next label/cell border.

Anything we cannot place with confidence is skipped rather than guessed, because a wrong
position is worse than a missing one (the generated summary page still lists every answer).
Scanned PDFs (no text layer) report ``usable=False`` so the caller can fall back to bbox stamps.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from reportlab.pdfbase import pdfmetrics

try:  # pdfplumber is optional at import time so the app still boots without it
    import pdfplumber
except Exception:  # pragma: no cover - exercised only when the dependency is missing
    pdfplumber = None

logger = logging.getLogger(__name__)

MIN_WORDS_FOR_GEOMETRY = 20
_NON_WORD = re.compile(r"[\W_]+", re.UNICODE)
_ENUM_PREFIX = re.compile(r"^\s*(?:\(?[A-Za-z0-9]{1,3}[\).]\s+)+")
_ENUM_MARKER = re.compile(r"^\(?(?:[a-z]|[ivx]{1,4})\)$", re.IGNORECASE)
_OPTION_SPLIT = re.compile(r"\s*(?:,|;|&|\band\b)\s*", re.IGNORECASE)
_DIGIT_HINT = re.compile(r"mobile|phone|pin|aadhaar|aadhar|account|number|no\b|birth|dob|age|ward", re.IGNORECASE)


def _norm(text: str) -> str:
    return _NON_WORD.sub("", (text or "").lower())


@dataclass(frozen=True)
class Box:
    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def h(self) -> float:
        return self.bottom - self.top

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass
class Op:
    kind: str  # "text" | "digit" | "tick"
    x: float = 0.0
    y: float = 0.0  # top-origin baseline (text/digit) or unused (tick)
    text: str = ""
    size: float = 9.0
    box: Box | None = None
    field: str = ""


@dataclass
class PagePlacement:
    ops: list[Op] = field(default_factory=list)
    handled: set[str] = field(default_factory=set)  # placed
    located: set[str] = field(default_factory=set)  # label found (placed or not)
    usable: bool = False


@dataclass
class _Page:
    width: float
    height: float
    words: list[dict[str, Any]]
    lines: list[list[int]]
    boxes: list[Box]
    vrules: list[tuple[float, float, float]]  # x, top, bottom
    hrules: list[tuple[float, float, float]]  # y, x0, x1


# --------------------------------------------------------------------------- page model
def _dedupe_boxes(boxes: list[Box]) -> list[Box]:
    seen: set[tuple[int, int, int, int]] = set()
    out: list[Box] = []
    for b in boxes:
        key = (round(b.x0 / 1.2), round(b.top / 1.2), round(b.x1 / 1.2), round(b.bottom / 1.2))
        if key not in seen:
            seen.add(key)
            out.append(b)
    return out


@lru_cache(maxsize=16)
def _load_page(path: str, mtime: float, page_number: int) -> _Page | None:
    if pdfplumber is None:
        return None
    with pdfplumber.open(path) as pdf:
        if page_number < 1 or page_number > len(pdf.pages):
            return None
        pg = pdf.pages[page_number - 1]
        words = pg.extract_words(x_tolerance=1.5, y_tolerance=2.5, keep_blank_chars=False, use_text_flow=False)
        boxes: list[Box] = []
        vr: list[tuple[float, float, float]] = []
        hr: list[tuple[float, float, float]] = []
        shapes = list(pg.rects) + list(getattr(pg, "curves", []))
        for r in shapes:
            x0, x1, top, bot = float(r["x0"]), float(r["x1"]), float(r["top"]), float(r["bottom"])
            w, h = x1 - x0, bot - top
            if w <= 1.6 and h > 3:
                vr.append(((x0 + x1) / 2, top, bot))
            elif h <= 1.6 and w > 3:
                hr.append(((top + bot) / 2, x0, x1))
            elif 6.5 <= w <= 26 and 6.5 <= h <= 28 and abs(w - h) <= 10:
                boxes.append(Box(x0, top, x1, bot))
            elif w > 26 or h > 28:  # stroked cell / table rectangles -> their edges are rules
                vr.extend([(x0, top, bot), (x1, top, bot)])
                hr.extend([(top, x0, x1), (bot, x0, x1)])
        for ln in pg.lines:
            x0, x1, top, bot = float(ln["x0"]), float(ln["x1"]), float(ln["top"]), float(ln["bottom"])
            if abs(x1 - x0) <= 1.6:
                vr.append(((x0 + x1) / 2, top, bot))
            elif abs(bot - top) <= 1.6:
                hr.append(((top + bot) / 2, x0, x1))
        for i, w in enumerate(words):
            w["i"] = i
        order = sorted(range(len(words)), key=lambda i: (words[i]["top"], words[i]["x0"]))
        lines: list[list[int]] = []
        ref_top: float | None = None
        for i in order:
            if ref_top is None or abs(words[i]["top"] - ref_top) > 3.5:
                lines.append([i])
                ref_top = words[i]["top"]
            else:
                lines[-1].append(i)
        for ln_ in lines:
            ln_.sort(key=lambda i: words[i]["x0"])
        return _Page(float(pg.width), float(pg.height), words, lines, _dedupe_boxes(boxes), vr, hr)


# --------------------------------------------------------------------------- helpers
def _same_band(a_top: float, a_bot: float, b_top: float, b_bot: float, tol: float = 3.0) -> bool:
    overlap = min(a_bot, b_bot) - max(a_top, b_top)
    return overlap > -tol and overlap > 0.35 * min(a_bot - a_top, b_bot - b_top) - tol


def _clean_label(label: str) -> list[str]:
    s = _ENUM_PREFIX.sub("", label or "").strip().rstrip(":*").strip()
    return re.findall(r"\w+", s, flags=re.UNICODE)


class _Engine:
    def __init__(self, page: _Page) -> None:
        self.p = page
        self.used: set[int] = set()

    # ---- boxes classification
    def _neighbour_box(self, b: Box, bs: list[Box]) -> bool:
        for o in bs:
            if o is b or abs(o.cy - b.cy) > 5:
                continue
            gap = min(abs(o.x0 - b.x1), abs(b.x0 - o.x1))
            if gap <= 3.5:
                return True
        return False

    def _is_checkbox(self, b: Box) -> bool:
        if self._neighbour_box(b, self.p.boxes):
            return False
        for w in self.p.words:
            if _same_band(b.top, b.bottom, w["top"], w["bottom"], 4) and 1.0 <= w["x0"] - b.x1 <= 16:
                return True
        return False

    def _covered(self, w: dict[str, Any]) -> bool:
        cx = (w["x0"] + w["x1"]) / 2
        return any(
            b.x0 - 1 <= cx <= b.x1 + 1 and _same_band(b.top, b.bottom, w["top"], w["bottom"], 2)
            for b in self.p.boxes
        )

    # ---- label search
    def find_label(self, label: str) -> tuple[int, int] | None:
        toks = _clean_label(label)
        if not toks:
            return None
        prefixes: list[tuple[str, bool]] = []
        for k in range(len(toks), 0, -1):
            p = _norm("".join(toks[:k]))
            if p and (k == len(toks) or len(p) >= 4):
                prefixes.append((p, k == len(toks)))
        best: tuple[float, float, float, tuple[int, int]] | None = None
        for line in self.p.lines:
            for s_pos, wi in enumerate(line):
                first = self.p.words[wi]
                if wi in self.used or not _norm(first["text"]):
                    continue
                if self._has_checkbox_left(first):
                    continue
                acc = ""
                for e_pos in range(s_pos, min(s_pos + 12, len(line))):
                    acc += _norm(self.p.words[line[e_pos]]["text"])
                    hit = next(((p, full) for p, full in prefixes if p == acc), None)
                    if hit:
                        p, full = hit
                        last = self.p.words[line[e_pos]]
                        score = len(p) * 3 + (4 if full else 0) + (8 if last["text"].rstrip().endswith(":") else 0)
                        cand = (score, -first["top"], -first["x0"], (wi, line[e_pos]))
                        if best is None or cand[:3] > best[:3]:
                            best = cand
                    if not any(p.startswith(acc) for p, _ in prefixes):
                        break
        if best is None:
            return None
        return best[3]

    def _has_checkbox_left(self, w: dict[str, Any]) -> bool:
        for b in self.p.boxes:
            if _same_band(b.top, b.bottom, w["top"], w["bottom"], 4) and 0 <= w["x0"] - b.x1 <= 14:
                if not self._neighbour_box(b, self.p.boxes):
                    return True
        return False

    def _extend_label(self, wi: int, we: int) -> dict[str, Any]:
        """Return the last word that belongs to the label (adds '(mandatory):' style tails)."""
        line = next(ln for ln in self.p.lines if we in ln)
        pos = line.index(we)
        last = self.p.words[we]
        if last["text"].rstrip().endswith(":"):
            return last
        for nxt in line[pos + 1 : pos + 5]:
            w = self.p.words[nxt]
            if w["x0"] - last["x1"] > 12:
                break
            if w["text"].startswith("(") or w["text"].rstrip().endswith(":"):
                last = w
                if w["text"].rstrip().endswith(":"):
                    break
            else:
                break
        return last

    # ---- placement strategies
    def _obstacle_x(self, x_start: float, band: tuple[float, float], exclude: set[int]) -> float:
        xs = [self.p.width - 24]
        for w in self.p.words:
            if w["i"] in exclude or w["x0"] <= x_start - 1 or self._covered(w):
                continue
            if _same_band(band[0], band[1], w["top"], w["bottom"], 1.5):
                xs.append(w["x0"])
        mid = (band[0] + band[1]) / 2
        for x, top, bot in self.p.vrules:
            if x > x_start + 2 and top - 1 <= mid <= bot + 1:
                xs.append(x)
        for b in self.p.boxes:
            if b.x0 > x_start - 1 and b.top - 3 <= mid <= b.bottom + 3:
                xs.append(b.x0)
        return min(xs)

    def _cell_sets(self, x_start: float, band: tuple[float, float], stop_x: float | None = None) -> list[Box]:
        mid = (band[0] + band[1]) / 2
        cand = [
            b
            for b in self.p.boxes
            if b.x0 >= x_start - 2 and abs(b.cy - mid) <= max(7.0, (band[1] - band[0]))
            and self._neighbour_box(b, self.p.boxes)
        ]
        cand.sort(key=lambda b: b.x0)
        if not cand:
            return []
        first_word_x = None
        for w in self.p.words:
            if w["x0"] >= x_start - 1 and not self._covered(w) \
                    and _same_band(band[0], band[1], w["top"], w["bottom"], 1.5):
                if first_word_x is None or w["x0"] < first_word_x:
                    first_word_x = w["x0"]
        out: list[Box] = []
        for b in cand:
            if first_word_x is not None and b.x0 > first_word_x:
                break
            if stop_x is not None and b.x0 >= stop_x:
                break
            if out:
                gap = b.x0 - out[-1].x1
                blocked = any(
                    out[-1].x1 - 1 <= w["x0"] <= b.x0 and not self._covered(w)
                    and _same_band(band[0], band[1], w["top"], w["bottom"], 1.5)
                    for w in self.p.words
                )
                if gap > 26 or blocked:
                    break
            out.append(b)
        return out

    def _options(self, lab_first: dict[str, Any], lab_last: dict[str, Any]) -> list[tuple[Box, str]]:
        band = (lab_first["top"], lab_first["bottom"])
        mid_y = (band[0] + band[1]) / 2
        left_rules = [x for x, top, bot in self.p.vrules if x <= lab_first["x0"] and top - 1 <= mid_y <= bot + 1]
        x_lo = (max(left_rules) + 1) if left_rules else lab_first["x0"] - 4
        x_hi = self.p.width
        for w in self.p.words:  # enumeration marker of the next cell on this row, e.g. "(c)"
            if _same_band(band[0], band[1], w["top"], w["bottom"], 1.5) and w["x0"] > lab_last["x1"] + 40 \
                    and _ENUM_MARKER.match(w["text"]):
                x_hi = min(x_hi, w["x0"] - 2)
        y_lo = lab_first["top"] - 3
        y_hi = lab_first["bottom"] + 46
        for y, hx0, hx1 in self.p.hrules:
            if y > lab_first["bottom"] + 0.5 and hx0 <= x_lo_cover(x_lo) and hx1 >= x_lo + 30:
                y_hi = min(y_hi, y)
        found: list[tuple[Box, str]] = []
        for b in self.p.boxes:
            if not (x_lo <= b.x0 < x_hi and y_lo <= b.cy <= y_hi):
                continue
            if b.x0 < lab_last["x1"] - 1 and abs(b.cy - (band[0] + band[1]) / 2) <= 6:
                continue  # left of / inside the label itself
            if not self._is_checkbox(b):
                continue
            text = self._option_text(b)
            if text:
                found.append((b, text))
        found.sort(key=lambda t: (round(t[0].cy / 4), t[0].x0))
        return found

    def _option_text(self, b: Box) -> str:
        right = [
            w for w in self.p.words
            if _same_band(b.top, b.bottom, w["top"], w["bottom"], 4) and 0.5 <= w["x0"] - b.x1 <= 16
        ]
        if not right:
            return ""
        right.sort(key=lambda w: w["x0"])
        parts = [right[0]]
        line = next(ln for ln in self.p.lines if right[0]["i"] in ln)
        pos = line.index(right[0]["i"])
        for nxt in line[pos + 1 : pos + 8]:
            w = self.p.words[nxt]
            if w["x0"] - parts[-1]["x1"] > 9 or w["text"].startswith("{"):
                break
            if _norm(w["text"]) == "or":
                break
            if any(b2.x0 > parts[-1]["x1"] - 1 and b2.x1 < w["x0"] + 1 and abs(b2.cy - b.cy) < 6 for b2 in self.p.boxes):
                break
            parts.append(w)
        return " ".join(w["text"] for w in parts).strip()


def x_lo_cover(x_lo: float) -> float:
    return x_lo + 6


# --------------------------------------------------------------------------- value helpers
def _parse_dob_digits(value: str) -> str | None:
    s = value.strip()
    digits = re.sub(r"\D", "", s)
    if len(digits) == 8 and re.fullmatch(r"[\d\s./-]+", s):
        if re.match(r"^(19|20)\d{2}", digits):  # yyyymmdd
            return digits[6:8] + digits[4:6] + digits[0:4]
        return digits
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y", "%d-%m-%y"):
        try:
            return datetime.strptime(s.replace(",", ""), fmt).strftime("%d%m%Y")
        except ValueError:
            continue
    return None


def _match_options(value: str, options: list[tuple[Box, str]]) -> list[Box]:
    v = _norm(value)
    if not v:
        return []

    def score(opt_text: str, val: str) -> float:
        o, vv = _norm(opt_text), _norm(val)
        if not o or not vv:
            return 0.0
        if o == vv:
            return 1.0
        if vv in o or o in vv:
            return 0.9
        o_t, v_t = set(re.findall(r"\w+", opt_text.lower())), set(re.findall(r"\w+", val.lower()))
        if v_t and v_t <= o_t:
            return 0.85
        return SequenceMatcher(None, o, vv).ratio()

    whole = [(score(t, value), b) for b, t in options]
    top = max(whole, key=lambda x: x[0], default=(0.0, None))
    if top[0] >= 0.9 and top[1] is not None:
        return [top[1]]
    chosen: list[Box] = []
    parts = [p for p in _OPTION_SPLIT.split(value) if p.strip()]
    for part in parts if len(parts) > 1 else [value]:
        sc = [(score(t, part), b) for b, t in options]
        best = max(sc, key=lambda x: x[0], default=(0.0, None))
        if best[0] >= 0.72 and best[1] is not None and best[1] not in chosen:
            chosen.append(best[1])
    return chosen


def _fit_text(text: str, font: str, size: float, width: float) -> tuple[str, float]:
    s = size
    while s > 6.5 and pdfmetrics.stringWidth(text, font, s) > width:
        s -= 0.5
    if pdfmetrics.stringWidth(text, font, s) <= width:
        return text, s
    t = text
    while len(t) > 3 and pdfmetrics.stringWidth(t + "…", font, s) > width:
        t = t[:-1]
    return t.rstrip() + "…", s


# --------------------------------------------------------------------------- public API
def place_answers(
    pdf_path: str | Path,
    page_number: int,
    specs: Sequence[Any],
    values: dict[str, Any],
    *,
    font_name: str = "Helvetica",
) -> PagePlacement:
    """Compute where each confirmed/draft answer belongs on one page of the original PDF."""
    result = PagePlacement()
    p = Path(pdf_path)
    try:
        page = _load_page(str(p), p.stat().st_mtime, page_number)
    except Exception as exc:  # unreadable / encrypted / corrupt
        logger.warning("pdf_placement: could not read %s page %s: %s", p.name, page_number, exc)
        return result
    if page is None or len(page.words) < MIN_WORDS_FOR_GEOMETRY:
        return result  # scanned PDF: caller should fall back to bbox/OCR stamping
    result.usable = True
    eng = _Engine(page)

    for spec in specs:
        name = getattr(spec, "name", "")
        raw = values.get(name)
        if raw is None or str(raw).strip() == "":
            continue
        value = str(raw).strip()
        label = getattr(spec, "label", "") or name
        kind = getattr(spec, "field_kind", "text")

        loc = eng.find_label(label)
        if loc is None:
            continue
        wi, we = loc
        eng.used.add(wi)
        result.located.add(name)
        first = page.words[wi]
        last = eng._extend_label(wi, we)
        band = (min(first["top"], last["top"]), max(first["bottom"], last["bottom"]))
        label_ids = {w["i"] for w in page.words if first["x0"] - 1 <= w["x0"] <= last["x1"] + 1
                     and _same_band(band[0], band[1], w["top"], w["bottom"], 1.5)}
        x_start = last["x1"] + 3
        digitish = kind in ("phone", "number", "date") or bool(_DIGIT_HINT.search(label))

        # 1) checkbox / choice groups
        options = eng._options(first, last)
        mid_y = (band[0] + band[1]) / 2
        # A real choice group has at least one option on the label's own line (Purpose, Gender, ...).
        # Options that only appear on lines below belong to another row (never to this field).
        if len(options) >= 2 and any(abs(b.cy - mid_y) <= 6 for b, _ in options):
            hits = _match_options(value, options)
            if hits:
                for b in hits:
                    result.ops.append(Op("tick", box=b, field=name))
                result.handled.add(name)
            # No option matched: do not write free text over a checkbox row; leave it for review.
            continue

        # 2) digit cells (mobile, PIN, Aadhaar, date of birth, age)
        cells = eng._cell_sets(x_start, band)
        if digitish and len(cells) >= 2:
            chars = _digit_chars(value, label, kind, len(cells))
            if chars is not None and len(chars) <= len(cells):
                if len(chars) < len(cells) and re.search(r"\bage\b", label, re.IGNORECASE):
                    cells = cells[len(cells) - len(chars):]
                for ch, b in zip(chars, cells):
                    result.ops.append(Op("digit", x=(b.x0 + b.x1) / 2, y=b.bottom - 3.2, text=ch,
                                         size=min(11.0, b.h * 0.7), field=name))
                result.handled.add(name)
                continue
        if digitish and re.search(r"birth|dob|\bage\b", label, re.IGNORECASE) and re.fullmatch(r"\d{1,3}", value):
            age_w = next((w for w in page.words if _norm(w["text"]) == "age" and w["x0"] > x_start
                          and _same_band(band[0], band[1], w["top"], w["bottom"], 3)), None)
            if age_w is not None:
                age_cells = eng._cell_sets(age_w["x1"], band)
                if len(age_cells) >= len(value):
                    use = age_cells[len(age_cells) - len(value):]
                    for ch, b in zip(value, use):
                        result.ops.append(Op("digit", x=(b.x0 + b.x1) / 2, y=b.bottom - 3.2, text=ch,
                                             size=min(11.0, b.h * 0.7), field=name))
                    result.handled.add(name)
                    continue

        # 3) free text in the empty span right of the label (or on the line below it)
        right = eng._obstacle_x(x_start, band, label_ids) - 3
        width = right - x_start
        base = max(7.5, min(10.5, (band[1] - band[0]) * 0.95))
        y_base = band[1] - 2.0
        x_text = x_start + 2
        txt, size = _fit_text(value, font_name, base, max(6.0, width - 2))
        if width < 12 or (txt.endswith("…") and width < 60):
            below_top, below_bot = band[1] + 0.5, band[1] + 13
            clash = any(w["bottom"] > below_top and w["top"] < below_bot and w["x1"] > first["x0"] - 2
                        and w["x0"] < first["x0"] + 220 for w in page.words)
            if clash:
                continue
            x_text = first["x0"] + 2
            width = min(260.0, page.width - x_text - 30)
            y_base = band[1] + 11
            txt, size = _fit_text(value, font_name, base, max(10.0, width - 2))
        result.ops.append(Op("text", x=x_text, y=y_base, text=txt, size=size, field=name))
        result.handled.add(name)
    return result


def _digit_chars(value: str, label: str, kind: str, n_cells: int) -> list[str] | None:
    s = value.strip()
    if kind == "date" or re.search(r"birth|dob", label, re.IGNORECASE):
        d = _parse_dob_digits(s)
        if d is not None:
            return list(d)
        if re.fullmatch(r"\d{1,3}", s):
            return None  # age handled by the age-cell path
    chars = [c for c in s if c.isalnum()]
    if kind == "phone" or re.search(r"mobile|phone", label, re.IGNORECASE):
        digits = [c for c in chars if c.isdigit()]
        if len(digits) == 12 and digits[:2] == ["9", "1"]:
            digits = digits[2:]
        if len(digits) == n_cells + 1 and digits[0] == "0":
            digits = digits[1:]
        return digits
    return chars


def draw_ops(cv: Any, page_height: float, ops: Sequence[Op], font_name: str, *, preview_mode: bool) -> None:
    """Draw placements onto a ReportLab canvas whose page size equals the PDF page."""
    from reportlab.lib import colors

    ink = colors.HexColor("#0B5F57") if preview_mode else colors.HexColor("#0B1F3A")
    cv.saveState()
    cv.setFillColor(ink)
    cv.setStrokeColor(ink)
    for op in ops:
        if op.kind == "tick" and op.box is not None:
            b = op.box
            cv.setLineWidth(max(1.3, b.w * 0.14))
            x0, x1 = b.x0 + b.w * 0.2, b.x1 - b.w * 0.14
            ym, yb, yt = page_height - b.cy, page_height - b.bottom + b.h * 0.2, page_height - b.top - b.h * 0.12
            cv.line(x0, ym, b.x0 + b.w * 0.42, yb)
            cv.line(b.x0 + b.w * 0.42, yb, x1, yt)
        elif op.kind == "digit":
            cv.setFont(font_name, op.size)
            cv.drawCentredString(op.x, page_height - op.y, op.text)
        elif op.kind == "text":
            cv.setFont(font_name, op.size)
            cv.drawString(op.x, page_height - op.y, op.text)
    cv.restoreState()
