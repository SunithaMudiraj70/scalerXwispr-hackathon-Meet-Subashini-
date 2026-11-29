# BoloForm 2.0 — Phase 3 Implementation Plan

**Date:** 2026-11-28  
**Phase:** BoloForm 2.0 Phase 3 (Finalized Scope — Planning Only, Not Started)  
**Scope:** OCR-Assisted Form Filling ONLY (No Identity Verification, No Aadhaar QR/Auth, No External Portal Submission)

---

## 1. Implementation Milestones

### Milestone 1: Upload Validation, OCR Abstraction, Mock Provider & Candidate Store
- **Scope:**
  - Extend `Settings` in [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py) with `max_document_bytes` (`10 * 1024 * 1024`), `max_pdf_pages` (`5`), `max_image_pixels` (`25_000_000`), `ocr_candidate_ttl_minutes` (`30`), `sarvam_doc_ai_url`, and `sarvam_doc_ai_timeout_seconds` (`25.0`).
  - Create `backend/app/documents/base.py` (`DocumentOCRProvider`, `OCRInput`, `OCRBlock`, `OCRResult`, typed exceptions).
  - Create `backend/app/documents/validators.py` (streaming `<= 10 MB` cap, MIME + magic-byte checks, image dimension/pixel-bomb verification, encrypted/oversized PDF guards, filename Aadhaar exclusion pre-check).
  - Create `backend/app/documents/mock_ocr.py` (`MockDocumentOCRProvider` with Telugu/Hindi/English passbook, utility bill, and OP slip sample fixtures).
  - Extend `SessionRepository` in [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py) with temporary server-side `ocr_scans` / `ocr_candidates` lifecycle methods (create/supersede pending scan, load authoritative candidate, cancel, expire with `purge_expired_sessions`, cascade delete on `delete_session`).
- **Acceptance Criteria:**
  - Oversized (`> 10 MB`), spoofed-extension, script/SVG, pixel-bomb, encrypted PDF, and `> 5`-page PDF uploads reject cleanly (`413`/`415`/`400`).
  - Zero permanent document files written to `./data/` or `./data/pdfs/`; `UploadFile` closed cleanly in `finally`.
  - Temporary candidate store isolates scans per `(session_id, scan_id)` and cascades cleanly on session expiry or `DELETE`.

### Milestone 2: Deterministic Mapper & Verified Live OCR Adapter
- **Scope:**
  - Create `backend/app/documents/mapper.py` mapping `OCRResult` onto `PENSION_FIELDS` and `HOSPITAL_FIELDS`, running `DeterministicExtractor` validators, flagging conflicts with existing `CONFIRMED` session fields, and performing post-OCR Aadhaar pattern cleanup (without claiming post-OCR prevents transmission).
  - **Dependency Gate:** Verify official Sarvam Document AI REST contract and quota before implementing `backend/app/documents/sarvam_ocr.py` behind `DocumentOCRProvider` (`httpx` + `SARVAM_API_KEY`) and `backend/app/documents/registry.py`.
  - Add Pydantic request/response schemas in [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py).
- **Acceptance Criteria:**
  - OCR output never populates confirmed fields automatically and never invents missing fields.
  - Mocked `httpx` tests verify live adapter success, timeouts, `401`/`415`/`5xx` handling, and missing-key isolation.

### Milestone 3: Authenticated Scan, Confirm & Cancel API Endpoints
- **Scope:**
  - Add `POST /api/sessions/{session_id}/documents/scan`, `POST /api/sessions/{session_id}/documents/confirm`, and `POST /api/sessions/{session_id}/documents/scans/{scan_id}/cancel` in [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py) behind `require_session_access`.
  - Add a controlled OCR-confirmation helper in [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py) that:
    - Resolves authoritative candidates strictly from server SQLite `(session_id, scan_id, candidate_id)` — ignoring any client-supplied confidence or raw text.
    - Re-validates every confirmed/corrected value with `DeterministicExtractor`.
    - Refuses silent overwrites of existing `CONFIRMED` fields (`409 Conflict` unless `overwrite_existing=True`).
    - Invalidates stale `pdf_filename` if modified post-PDF and computes next unfilled voice question.
- **Acceptance Criteria:**
  - `scan` leaves `sessions.fields_json` completely unchanged.
  - `confirm` rejects tampered/expired/superseded `scan_id`, rejects missing/wrong Bearer tokens (`401`), enforces `409` overwrite protection, and preserves all 75+ existing tests.

### Milestone 4: Accessible Camera / Upload / Verification UI (`AssistantPage`)
- **Scope:**
  - Add API client calls in [frontend/src/api/client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js), hooks in [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js), and localized `te-IN`/`hi-IN`/`en-IN` copy in [frontend/src/i18n/uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js).
  - Build `frontend/src/components/DocumentScanner.jsx` integrated smoothly into [frontend/src/pages/AssistantPage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/AssistantPage.jsx):
    - Non-Aadhaar supported-document notice & voice/manual alternative before upload/camera.
    - Camera capture (`getUserMedia` + `capture="environment"`), file upload, and Demo sample button.
    - Candidate verification list with OCR confidence badge, TTS readback (`useVoiceAgent.speakText`), voice + typing correction, explicit overwrite prompt for confirmed fields, Cancel scan action, and `URL.revokeObjectURL` cleanup.
- **Acceptance Criteria:**
  - Voice-only completion flow remains 100% intact.
  - `npm run build` succeeds cleanly with `0` exposed backend secrets.

### Milestone 5: Integration QA, Security Verification & Phase 3 Report
- **Scope:**
  - Execute full pytest suite + Vite build + secret scan + manual browser walkthrough (camera permission grant/deny, upload validation errors, candidate confirmation/correction/cancellation, duplicate scan handling, PDF export).
  - Deliver `docs/PHASE_3_IMPLEMENTATION_REPORT.md` & integration review.

---

## 2. Test Strategy

1. **Deterministic Mock OCR Tests (`backend/tests/test_document_ocr.py`):**
   - Telugu, Hindi, and English candidate extraction & mapping for Pension and Hospital schemas in Demo Mode without `SARVAM_API_KEY`.
   - Mocked `httpx` tests for future `SarvamDocumentOCRProvider` errors/timeouts.
2. **Upload Security & Resource Limit Tests:**
   - Reject `> 10 MB` (`413`), invalid MIME/magic bytes (`415`), SVG/HTML/executables (`415`), corrupt/pixel-bomb images (`400`/`415`), encrypted or `> 5`-page PDFs (`400`/`415`).
3. **Server Candidate Integrity & Lifecycle Tests:**
   - Assert `scan` does not modify `sessions.fields_json`.
   - Assert client cannot supply/override `ocr_confidence`, `candidate_value`, or skip validation during `confirm`.
   - Assert `409 Conflict` when attempting to overwrite an already `CONFIRMED` field without `overwrite_existing=True`.
   - Assert candidate TTL expiration (`410`), explicit `/cancel`, duplicate scan superseding, and cascading cleanup on `DELETE /api/sessions/{session_id}` and `purge_expired_sessions()`.
4. **Regression Tests:**
   - Run full backend pytest suite (all Phase 0/1/2 tests) and `npm run build` + bundle secret scan.

---

## 3. Phase 3 Acceptance Criteria

- [ ] Supported non-Aadhaar photos/scans/PDFs and mobile camera uploads extract candidate fields behind `DocumentOCRProvider` in Demo Mode (zero API keys) and optional verified live adapter.
- [ ] Aadhaar documents remain explicitly excluded from cloud OCR with clear manual/voice entry fallback.
- [ ] Every candidate requires explicit citizen confirmation or voice/manual correction before touching `sessions.fields_json`.
- [ ] OCR confidence and citizen confirmation remain strictly separated; existing verified values cannot be overwritten silently.
- [ ] Candidate records are session-scoped, expire safely, support cancellation and duplicate-scan replacement, and delete cleanly with sessions.
- [ ] Upload resource limits and temporary-upload cleanup behave accurately without false "never touches disk" claims.
- [ ] All existing Phase 0/1/2 tests and new Phase 3 tests pass cleanly, and `vite build` passes with zero credential exposure.
