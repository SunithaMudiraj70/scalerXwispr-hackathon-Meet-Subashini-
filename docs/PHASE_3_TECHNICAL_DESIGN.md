# BoloForm 2.0 — Phase 3 Technical Design: OCR-Assisted Form Filling

**Date:** 2026-11-28  
**Phase:** BoloForm 2.0 Phase 3 (Finalized Planning Baseline — No Code Modified)  
**Baseline:** Phases 1–2 Complete (`75` passing backend tests, Vite production build verified)

---

## 1. Purpose, Scope & Non-Goals

Phase 3 adds **OCR-assisted form filling** to help citizens (especially elderly users and first-time digital users) avoid manually speaking or typing details already printed on supported everyday documents.

**Core Principle:** OCR output is purely a convenience suggestion. **BoloForm is NOT an identity-verification, Aadhaar-authentication, or document-authenticity platform.**

### Explicit Exclusions (Out of Scope)
- Aadhaar authentication, Aadhaar identity verification, or UIDAI Secure QR verification
- Government database integrations or portal auto-submission
- Document authenticity verification or tamper detection
- Automatic identity matching or claiming OCR proves ownership/identity
- Transmitting Aadhaar documents to cloud OCR providers

---

## 2. Explicit Supported-Document Policy

| Category | Supported in Phase 3 MVP | Eligible Target Form Fields | Notes |
| :--- | :--- | :--- | :--- |
| **Bank Passbook Front Page** | **Yes** | `full_name`, `address`, `district`, `contact_number` (if printed) | Helps avoid dictating long residential addresses and district names |
| **Utility Bills (Electricity / Water / Gas)** | **Yes** | `full_name`, `address`, `district` | Non-government-ID household address helper |
| **Hospital OPD Slip / Clinic Prescription Header** | **Yes** | `full_name`, `age`, `contact_number`, `address` | Never auto-fills medical diagnosis or unverified symptoms |
| **Local Pension / Income Certificate Slip (Non-Aadhaar)** | **Yes** | `full_name`, `age`, `district`, `address`, `monthly_income` | Mapped through existing validators |
| **Aadhaar Card / e-Aadhaar / Aadhaar PVC** | **Excluded** | *None* | Excluded from cloud-OCR workflow; citizens enter details by voice or typing |
| **Passport / Voter ID / PAN / Driving License** | **Excluded** | *None* | Not targeted or mapped in Phase 3 MVP |

### File Formats & Resource Limits
- **Allowed Formats:** `image/jpeg`, `image/png`, `image/webp`, and `application/pdf` (bounded `<= 5` pages).
- **Hard Upload Cap:** `<= 10 MB` (configurable in `Settings`), enforced on streamed reads before OCR dispatch.
- **Image & PDF Safety Bounds:** Verified magic bytes, pixel/dimension cap (e.g., `<= 4096×4096` / `<= 25 MP` to prevent decompression bombs), rejection of encrypted or script-containing PDFs.

---

## 3. End-to-End OCR-Assisted Form-Filling Workflow

```text
1. Citizen selects Pension or Hospital form (existing authenticated session via Bearer token)
2. Citizen chooses "Scan or Upload Helper Document" (after explicit non-Aadhaar notice)
   └── Uploads JPEG/PNG/WebP/PDF or captures photo via mobile/desktop camera
3. POST /api/sessions/{session_id}/documents/scan  (Authorization: Bearer <token>)
   ├── Enforces require_session_access (ownership + expiry)
   ├── Validates upload size, MIME, magic bytes, image decoding / PDF page limits
   ├── Calls DocumentOCRProvider (MockDocumentOCRProvider or verified SarvamDocumentOCRProvider)
   ├── Runs deterministic mapping via DeterministicExtractor & existing form field definitions
   ├── Stores temporary server-side OCR candidates tied to (session_id, scan_id) in SQLite
   └── Discards raw upload bytes / closes UploadFile in finally block (no permanent document storage)
4. Frontend displays temporary OCR candidates + server confidence + source snippet
5. BoloForm reads candidate values aloud via existing TTS (useVoiceAgent.speakText)
6. Citizen explicitly confirms, corrects (by voice or typing), or rejects each candidate
7. POST /api/sessions/{session_id}/documents/confirm (or .../cancel)
   ├── Client sends ONLY { scan_id, decisions: [{ candidate_id, action, corrected_value?, overwrite_existing? }] }
   ├── Backend ignores any client-supplied confidence/raw text; resolves authoritative server candidate
   ├── Blocks silent overwrite of existing CONFIRMED fields unless overwrite_existing=True (409 Conflict)
   └── Validates via DeterministicExtractor and saves ONLY confirmed/corrected values to sessions.fields_json
8. Unfilled fields continue cleanly through existing voice conversation -> Review -> Confirmed PDF export
```

---

## 4. Architecture & Component Boundaries

### 4.1 Backend Document Layer (`backend/app/documents/`)
| Module | Responsibility |
| :--- | :--- |
| `base.py` | `DocumentOCRProvider` ABC, `OCRInput`, `OCRBlock`, `OCRResult`, and typed errors (`UnsupportedDocumentError`, `DocumentTooLargeError`, `DocumentResourceLimitError`, `DocumentProviderError`). |
| `validators.py` | Streaming upload cap, Content-Type + magic-byte checks, safe image header/decode dimension guard, PDF page/encryption checks, and pre-upload filename Aadhaar check. |
| `mock_ocr.py` | `MockDocumentOCRProvider` returning deterministic Telugu/Hindi/English passbook, utility bill, and OP slip fixtures for zero-key Demo Mode & unit tests. |
| `sarvam_ocr.py` | Optional `SarvamDocumentOCRProvider` behind `DocumentOCRProvider` using `httpx` + `SARVAM_API_KEY` (only enabled after verifying official Sarvam Doc AI API contract). |
| `registry.py` | `DocumentProviderRegistry` mirroring [backend/app/voice/registry.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/registry.py) (`demo` vs `live_sarvam`). |
| `mapper.py` | Deterministic field extraction mapping `OCRResult` onto `PENSION_FIELDS` / `HOSPITAL_FIELDS`, reusing [backend/app/forms/extractor.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/extractor.py) validators and detecting post-OCR Aadhaar markers as defense-in-depth cleanup. |

### 4.2 OCR Provider Evaluation & Selection
Current backend dependencies ([backend/requirements.txt](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/requirements.txt)) contain `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-multipart`, `httpx`, `reportlab`, and `pytest` inside `python:3.11-slim` ([backend/Dockerfile](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/Dockerfile)).

| Option | Strengths | Trade-Offs | Recommendation |
| :--- | :--- | :--- | :--- |
| **`DocumentOCRProvider` ABC + `MockDocumentOCRProvider` + verified `SarvamDocumentOCRProvider` (`httpx`)** | Fits `VoiceProviderRegistry` pattern, zero heavy ML runtime bloat, strong multilingual (`te-IN`/`hi-IN`/`en-IN`) support expected | Requires verified Sarvam Doc AI REST contract & quota; transmits allowed helper documents over TLS | **Recommended primary architecture** |
| **Local Tesseract (`pytesseract` + `tesseract-ocr-tel`/`hin`)** | Works offline without external transmission | Weak on skewed/glare mobile camera photos & mixed Indic layouts; adds native OS packages + `Pillow` + `poppler` | Future optional offline provider behind same ABC |
| **EasyOCR / PaddleOCR** | Offline accuracy | Heavy (`1.5–2.5 GB` image size, slow CPU inference) | Rejected for Phase 3 MVP |
| **External Vision LLMs** | Flexible extraction | Extra third-party AI vendor dependency & hallucination risk | Excluded per architecture rules |

---

## 5. Temporary OCR Candidate Store & Data Lifecycle

OCR candidates **MUST NOT** be trusted from client payloads and **MUST NOT** live in `sessions.fields_json` prior to citizen confirmation.

### 5.1 Server-Side Candidate Record (`ocr_scans` / `ocr_candidates` in SQLite `SessionRepository`)
Extending existing [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py) (`SessionRepository`, preserving current SQLite architecture):
- **`scan_id`** (`UUID`): Bound strictly to `session_id`.
- **`status`**: `"pending"` | `"completed"` | `"superseded"` | `"cancelled"` | `"expired"`.
- **`provider` / `is_demo`**: Server-recorded provenance.
- **`candidates`**: List of server-owned objects containing `{ candidate_id, field_name, candidate_value, source_snippet, ocr_confidence, source_bbox, validation_passed, decision_status }`.
- **`expires_at`**: `min(created_at + OCR_CANDIDATE_TTL_MINUTES (default 30), session.expires_at)`.
- **No Raw Document Storage:** Uploaded image/PDF bytes are NEVER persisted in SQLite, `data/`, or `data/pdfs/`.

### 5.2 Lifecycle Rules (Expiration, Cancellation, Deletion, Duplicate Scans)
1. **Duplicate / Repeated Scan:** Calling `/documents/scan` again for the same `session_id` automatically marks any prior `"pending"` scan as `"superseded"`, preventing stale candidates from being confirmed later.
2. **Expiration:** Expired scans (`expires_at <= utc_now`) are purged automatically alongside `SessionRepository.purge_expired_sessions()` and return `410 Gone` / `404` if confirmed late.
3. **Cancellation:** Calling `POST /api/sessions/{session_id}/documents/scans/{scan_id}/cancel` transitions the scan to `"cancelled"` and clears candidate payloads without altering `sessions.fields_json`.
4. **Session Deletion:** `DELETE /api/sessions/{session_id}` atomically deletes all associated temporary `ocr_scans` / `ocr_candidates` records alongside the session row and generated PDFs.

---

## 6. Authoritative API Contracts

All endpoints enforce `require_session_access` (`Authorization: Bearer <token>`, matching `main.py`).

### 6.1 `POST /api/sessions/{session_id}/documents/scan`
- **Input:** `multipart/form-data` (`file`, optional `use_demo`, optional `demo_sample_id`).
- **Behavior:** Validates file -> OCR -> maps fields -> saves temporary server-side candidates -> closes upload handles. Never mutates `sessions.fields_json`.
- **Response (`200 OK`):** Returns `scan_id`, `expires_at`, `provider`, `is_demo`, `raw_document_retained: false`, minimized `candidates[]` (`candidate_id`, `field_name`, `field_label`, `candidate_value`, `ocr_confidence`, `validation_passed`, `validation_error`, `existing_status`, `existing_confirmed_conflict`), and localized guidance warnings. (Omits unrelated full raw OCR dumps to minimize PII exposure in responses.)

### 6.2 `POST /api/sessions/{session_id}/documents/confirm`
- **Input (`application/json`):**
```json
{
  "scan_id": "uuid",
  "decisions": [
    {
      "candidate_id": "cand-1",
      "action": "confirm",
      "overwrite_existing": false
    },
    {
      "candidate_id": "cand-2",
      "action": "correct",
      "corrected_value": "9848012345",
      "overwrite_existing": true
    },
    {
      "candidate_id": "cand-3",
      "action": "reject"
    }
  ]
}
```
- **Server Rules:**
  - Rejects unknown/expired/superseded/cancelled `scan_id` (`404` / `410`) or mismatched `session_id` (`404` / `401`).
  - **Never trusts client confidence or candidate values:** For `action="confirm"`, reads authoritative `candidate_value`, `source_snippet`, and `ocr_confidence` from SQLite `(session_id, scan_id, candidate_id)`.
  - Validates every confirmed or corrected value through existing `DeterministicExtractor.extract_field()`.
  - Checks existing `sessions.fields[field_name]`: if `status == CONFIRMED` and `overwrite_existing` is `False`, rejects overwrite with `409 Conflict` (`conflict_fields`).
  - Only updates `sessions.fields_json` for valid `"confirm"` (`extraction_source="ocr"`) and `"correct"` (`extraction_source="manual"`) decisions; invalidates any prior `pdf_filename`; advances `current_field` to the next unfilled field (or `REVIEW`).

### 6.3 `POST /api/sessions/{session_id}/documents/scans/{scan_id}/cancel`
- Cancels pending temporary candidates for `(session_id, scan_id)` cleanly (`200 OK`) with zero changes to `sessions.fields_json`.

---

## 7. Frontend Workflow (`AssistantPage` Secondary Flow)

- Triggered from a secondary button inside `AssistantPage.jsx` (`"Scan or Upload Document"`) once a Pension or Hospital session is active—preserving the voice-first primary flow.
- Shows plain-language non-Aadhaar document guidance and temporary-processing notice before opening `<input type="file" capture="environment">` / `getUserMedia`.
- Pre-checks filename hints (`aadhaar`, `aadhar`, `uidai`) locally to block accidental Aadhaar uploads before network upload and offers immediate voice/manual fallback.
- Renders each returned candidate one at a time or in a calm checklist with OCR confidence badge (`High Confidence` vs `Check Carefully`), conflict warning if the field is already confirmed, TTS readback (`useVoiceAgent.speakText`), and **Confirm**, **Edit by Voice / Type**, or **Reject** actions.
- Revokes local `URL.createObjectURL` immediately upon confirm, cancel, or unmount.

---

## 8. Remaining Implementation Dependencies & Unresolved Questions

1. **Sarvam Document AI Live Contract Verification (Blocking Milestone 2 Live Adapter):** Verify exact REST endpoint path, multipart vs base64 payload format, supported formats (images vs PDF), polling semantics, and error codes from official Sarvam AI documentation before coding `SarvamDocumentOCRProvider`.
2. **Minimal Validation Libraries (`Pillow` / `pypdf`) Approval:** Decide whether Milestone 1 may add `Pillow` (safe image decode + pixel-bomb bounds) and `pypdf` (PDF page count + encrypted PDF detection) to [backend/requirements.txt](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/requirements.txt), or begin Milestone 1 with pure-stdlib image header parsing for JPEG/PNG/WebP first and gate PDF uploads on `pypdf`.
3. **Candidate TTL Confirmation:** Confirm default `30`-minute pending candidate TTL (bounded by `session.expires_at`).
