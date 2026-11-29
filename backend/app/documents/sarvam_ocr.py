"""Sarvam Document Intelligence REST API adapter behind DocumentOCRProvider."""

from __future__ import annotations

import asyncio
import json

import httpx

from app.config import LANGUAGE_REGISTRY
from app.documents.base import (
    DocumentOCRProvider,
    DocumentProviderError,
    OCRBlock,
    OCRExtractedCandidate,
    OCRInput,
    OCRResult,
    MissingDocumentAPIKeyError,
    UnsupportedDocumentError,
)
from app.models import CustomFormSchema, FormType


class SarvamDocumentOCRProvider(DocumentOCRProvider):
    """Async job-based adapter for Sarvam Document AI (/doc-ai/v1/job/*)."""

    provider_name = "sarvam-doc-ai"
    is_demo = False

    def __init__(
        self,
        *,
        api_key: str,
        endpoint_url: str = "https://api.sarvam.ai/doc-ai/v1/job/extract",
        timeout_seconds: float = 25.0,
        poll_interval_seconds: float = 0.8,
        max_polls: int = 30,
    ) -> None:
        self.api_key = api_key.strip()
        self.endpoint_url = endpoint_url.strip() or "https://api.sarvam.ai/doc-ai/v1/job/extract"
        self.timeout_seconds = timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.max_polls = max_polls

    def _job_base_url(self) -> str:
        for suffix in ("/extract", "/parse"):
            if self.endpoint_url.endswith(suffix):
                return self.endpoint_url[: -len(suffix)]
        return self.endpoint_url.rstrip("/")

    def _schema_for_form(
        self,
        form_type: FormType,
        custom_schema: CustomFormSchema | None = None,
    ) -> dict:
        helper_refs = {
            "document_reference_number": {
                "type": "string",
                "description": "Any printed or handwritten ID number, card number, passbook number, slip ID, or document reference code",
            },
            "issued_date": {
                "type": "string",
                "description": "Any date or issued date printed or handwritten on the document or card",
            },
        }
        if form_type == FormType.CUSTOM and custom_schema and custom_schema.fields:
            props = {
                spec.name: {
                    "type": "string",
                    "description": f"Printed or handwritten value for {spec.label}",
                }
                for spec in custom_schema.fields
            }
            for k, v in helper_refs.items():
                props.setdefault(k, v)
            return {"type": "object", "properties": props}
        if form_type == FormType.PENSION:
            props = {
                "full_name": {"type": "string", "description": "Printed or handwritten applicant full name"},
                "age": {"type": "string", "description": "Printed or handwritten applicant age in years"},
                "address": {"type": "string", "description": "Printed or handwritten residential address"},
                "district": {"type": "string", "description": "Printed or handwritten district name"},
                "monthly_income": {"type": "string", "description": "Monthly income amount in INR"},
                "contact_number": {
                    "type": "string",
                    "description": "Any 10-digit Indian mobile or phone number written or printed anywhere on the page or card",
                },
                **helper_refs,
            }
        else:
            props = {
                "full_name": {"type": "string", "description": "Printed or handwritten patient full name"},
                "age": {"type": "string", "description": "Printed or handwritten patient age in years"},
                "contact_number": {
                    "type": "string",
                    "description": "Any 10-digit Indian mobile or phone number written or printed anywhere on the page or card",
                },
                "address": {"type": "string", "description": "Printed or handwritten residential address"},
                **helper_refs,
            }
        return {"type": "object", "properties": props}

    async def extract(self, doc: OCRInput) -> OCRResult:
        if not self.api_key:
            raise MissingDocumentAPIKeyError(
                "SARVAM_API_KEY is not configured. Add it on the backend or use Demo Mode."
            )

        lang_cap = LANGUAGE_REGISTRY.get(doc.language_code)
        lang_code = lang_cap.code if lang_cap else "en-IN"
        headers = {"api-subscription-key": self.api_key}
        files = {"file": (doc.filename, doc.document_bytes, doc.content_type)}
        data = {
            "language": lang_code,
            "schema": json.dumps(self._schema_for_form(doc.form_type, doc.custom_schema)),
            "output_format": "json",
            "mode": "basic",
        }

        base_job_url = self._job_base_url()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                submit_res = await client.post(
                    self.endpoint_url,
                    headers=headers,
                    files=files,
                    data=data,
                )
                self._raise_for_http_status(submit_res, stage="submit")
                submit_payload = submit_res.json()

                job_id = submit_payload.get("job_id")
                if not job_id:
                    return self._parse_result_payload(
                        submit_payload,
                        lang_code,
                        image_size=(doc.image_width, doc.image_height),
                    )

                terminal_status = submit_payload.get("status", "pending")
                for _ in range(self.max_polls):
                    if terminal_status in ("completed", "partially_completed"):
                        break
                    if terminal_status in ("failed", "rejected"):
                        raise DocumentProviderError(
                            f"Sarvam Document AI job ended with status '{terminal_status}'."
                        )
                    await asyncio.sleep(self.poll_interval_seconds)
                    status_res = await client.get(
                        f"{base_job_url}/{job_id}/status",
                        headers=headers,
                    )
                    self._raise_for_http_status(status_res, stage="status")
                    terminal_status = status_res.json().get("status", "pending")

                if terminal_status not in ("completed", "partially_completed"):
                    raise DocumentProviderError("Sarvam Document AI job timed out before completion.")

                results_res = await client.get(
                    f"{base_job_url}/{job_id}/results",
                    headers=headers,
                )
                self._raise_for_http_status(results_res, stage="results")
                return self._parse_result_payload(
                    results_res.json(),
                    lang_code,
                    image_size=(doc.image_width, doc.image_height),
                )

        except httpx.TimeoutException as exc:
            raise DocumentProviderError(
                f"Sarvam Document AI request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.RequestError as exc:
            raise DocumentProviderError(
                f"Network error contacting Sarvam Document AI: {exc.__class__.__name__}"
            ) from exc

    def _raise_for_http_status(self, response: httpx.Response, *, stage: str) -> None:
        if response.status_code in (401, 403):
            raise DocumentProviderError("Sarvam Document AI authentication failed. Verify SARVAM_API_KEY.")
        if response.status_code == 415:
            raise UnsupportedDocumentError("Sarvam Document AI rejected the document format.")
        if response.status_code >= 400:
            raise DocumentProviderError(
                f"Sarvam Document AI ({stage}) returned HTTP {response.status_code}."
            )

    @staticmethod
    def _normalize_bbox(
        raw_box: object,
        *,
        page_w: float | None = None,
        page_h: float | None = None,
    ) -> tuple[float, float, float, float] | None:
        """Convert normalized, pixel-space, or polygon box into normalized (x, y, w, h) in [0, 1]."""
        if not raw_box:
            return None

        x = y = w = h = None
        if isinstance(raw_box, dict):
            if all(k in raw_box for k in ("x", "y", "w", "h")):
                x, y, w, h = float(raw_box["x"]), float(raw_box["y"]), float(raw_box["w"]), float(raw_box["h"])
            elif all(k in raw_box for k in ("x", "y", "width", "height")):
                x, y, w, h = (
                    float(raw_box["x"]),
                    float(raw_box["y"]),
                    float(raw_box["width"]),
                    float(raw_box["height"]),
                )
            elif all(k in raw_box for k in ("x1", "y1", "x2", "y2")):
                x, y = float(raw_box["x1"]), float(raw_box["y1"])
                w, h = float(raw_box["x2"]) - x, float(raw_box["y2"]) - y
        elif isinstance(raw_box, (list, tuple)):
            if len(raw_box) == 4 and all(isinstance(v, (int, float)) for v in raw_box):
                a, b, c, d = (float(v) for v in raw_box)
                # Treat as [x, y, w, h] when normalized or explicitly compact, else [x1, y1, x2, y2] if c > a and d > b
                if max(a, b, c, d) <= 1.0:
                    x, y, w, h = a, b, c, d
                elif c > a and d > b and c > (page_w or 0) * 0.45:
                    x, y, w, h = a, b, c - a, d - b
                else:
                    x, y, w, h = a, b, c, d
            elif len(raw_box) >= 3 and all(
                isinstance(pt, (list, tuple)) and len(pt) >= 2 for pt in raw_box
            ):
                xs = [float(pt[0]) for pt in raw_box]
                ys = [float(pt[1]) for pt in raw_box]
                x, y = min(xs), min(ys)
                w, h = max(xs) - x, max(ys) - y

        if x is None or y is None or w is None or h is None or w <= 0 or h <= 0:
            return None

        if max(x + w, y + h) > 1.0:
            if not page_w or not page_h or page_w <= 0 or page_h <= 0:
                return None
            x /= page_w
            w /= page_w
            y /= page_h
            h /= page_h

        x = max(0.0, min(0.98, x))
        y = max(0.0, min(0.98, y))
        w = max(0.02, min(1.0 - x, w))
        h = max(0.02, min(1.0 - y, h))
        return (round(x, 4), round(y, 4), round(w, 4), round(h, 4))

    def _parse_result_payload(
        self,
        payload: dict,
        lang_code: str,
        *,
        image_size: tuple[int | None, int | None] = (None, None),
    ) -> OCRResult:
        page_w = float(payload.get("page_width") or image_size[0] or 0) or None
        page_h = float(payload.get("page_height") or image_size[1] or 0) or None

        raw_block_entries: list[tuple[dict, float | None, float | None, int]] = []
        for rb in payload.get("blocks") or []:
            if isinstance(rb, dict):
                raw_block_entries.append((rb, page_w, page_h, 1))

        def _collect_pages(pages_list: object) -> None:
            if not isinstance(pages_list, list):
                return
            for page_idx, page in enumerate(pages_list, start=1):
                if not isinstance(page, dict):
                    continue
                pnum = int(page.get("page_num") or page.get("page") or page_idx)
                pw = float(page.get("image_width") or page.get("width") or page_w or 0) or None
                ph = float(page.get("image_height") or page.get("height") or page_h or 0) or None
                for rb in page.get("blocks") or []:
                    if isinstance(rb, dict):
                        raw_block_entries.append((rb, pw, ph, pnum))

        _collect_pages(payload.get("pages"))
        for doc_entry in payload.get("documents") or []:
            if isinstance(doc_entry, dict):
                _collect_pages(doc_entry.get("pages"))
                for rb in doc_entry.get("blocks") or []:
                    if isinstance(rb, dict):
                        raw_block_entries.append((rb, page_w, page_h, 1))

        blocks: list[OCRBlock] = []
        for raw_block, pw, ph, pnum in raw_block_entries:
            txt = str(raw_block.get("text") or "").strip()
            if not txt:
                continue
            bbox = None
            norm_reg = raw_block.get("bbox_norm")
            if isinstance(norm_reg, (list, tuple)) and len(norm_reg) == 4:
                x1, y1, x2, y2 = (float(v) for v in norm_reg)
                if max(x1, y1, x2, y2) <= 1.0 and x2 > x1 and y2 > y1:
                    bbox = self._normalize_bbox([x1, y1, x2 - x1, y2 - y1])
            if bbox is None:
                raw_bbox = (
                    raw_block.get("bbox")
                    or raw_block.get("bounding_box")
                    or raw_block.get("coordinates")
                    or raw_block.get("box")
                    or raw_block.get("rect")
                    or raw_block.get("polygon")
                )
                bbox = self._normalize_bbox(raw_bbox, page_w=pw, page_h=ph)
            conf = float(
                raw_block.get("ocr_confidence")
                or raw_block.get("confidence")
                or raw_block.get("layout_confidence")
                or 0.78
            )
            tag = str(raw_block.get("layout_tag") or "").strip().lower()
            blocks.append(OCRBlock(text=txt, confidence=conf, bbox=bbox, page=pnum, layout_tag=tag))

        extracted = (
            payload.get("result")
            or payload.get("extracted_fields")
            or payload.get("data")
            or {}
        )
        if isinstance(extracted, list):
            extracted = extracted[0] if extracted and isinstance(extracted[0], dict) else {}

        annotations = payload.get("annotations") or {}
        if not isinstance(annotations, dict):
            annotations = {}

        candidates: list[OCRExtractedCandidate] = []
        if isinstance(extracted, dict):
            for fname, raw_val in extracted.items():
                if raw_val is None:
                    continue
                bbox = None
                if isinstance(raw_val, dict):
                    val = str(raw_val.get("value") or "").strip()
                    conf = float(raw_val.get("confidence", 0.78))
                    snippet = str(raw_val.get("source_text") or val)[:180]
                    raw_bbox = (
                        raw_val.get("bbox")
                        or raw_val.get("bounding_box")
                        or raw_val.get("box")
                        or raw_val.get("rect")
                        or raw_val.get("polygon")
                    )
                    bbox = self._normalize_bbox(raw_bbox, page_w=page_w, page_h=page_h)
                else:
                    val = str(raw_val).strip()
                    conf = 0.78
                    snippet = val[:180]

                ann = annotations.get(fname)
                if isinstance(ann, dict):
                    if ann.get("confidence") is not None:
                        conf = float(ann["confidence"])
                    sources = ann.get("sources")
                    if not bbox and isinstance(sources, list) and sources and isinstance(sources[0], dict):
                        reg = sources[0].get("region_norm") or sources[0].get("region")
                        if isinstance(reg, (list, tuple)) and len(reg) == 4:
                            x1, y1, x2, y2 = (float(v) for v in reg)
                            if max(x1, y1, x2, y2) <= 1.0 and x2 > x1 and y2 > y1:
                                bbox = self._normalize_bbox([x1, y1, x2 - x1, y2 - y1])
                            else:
                                bbox = self._normalize_bbox(reg, page_w=page_w, page_h=page_h)

                if not bbox and val and blocks:
                    val_low = val.lower()
                    snip_low = snippet.lower()
                    for blk in blocks:
                        if blk.bbox and (val_low in blk.text.lower() or snip_low in blk.text.lower()):
                            bbox = blk.bbox
                            break
                if val:
                    if fname in ("document_reference_number", "issued_date"):
                        lbl_prefix = "Issued Date" if fname == "issued_date" else "ID / Ref No"
                        blocks.append(
                            OCRBlock(
                                text=f"{lbl_prefix}: {val}"[:180],
                                confidence=conf,
                                bbox=bbox,
                            )
                        )
                    candidates.append(
                        OCRExtractedCandidate(
                            field_name=fname,
                            candidate_value=val,
                            source_snippet=snippet,
                            confidence=conf,
                            bbox=bbox,
                        )
                    )

        return OCRResult(
            provider=self.provider_name,
            is_demo=False,
            language_code=lang_code,
            document_kind="uploaded_document",
            candidates=tuple(candidates),
            blocks=tuple(blocks),
            warnings=("Extracted OCR candidates require explicit citizen confirmation.",),
        )
