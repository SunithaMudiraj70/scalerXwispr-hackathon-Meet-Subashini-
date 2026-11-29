# BoloForm 2.0 — Phase 3 Security & Privacy Review

**Date:** 2026-11-28  
**Phase:** BoloForm 2.0 Phase 3 (Finalized Scope Architecture Review)  
**Scope:** Threat analysis, FastAPI multipart upload behavior, Aadhaar cloud-OCR exclusion, tamper-proof candidate integrity, and PII lifecycle.

---

## 1. Security & Privacy Decision Register

| Decision ID | Decision | Rationale & Guardrails |
| :--- | :--- | :--- |
| **SEC-01** | **Server-Owned OCR Candidate Store (`(session_id, scan_id, candidate_id)`)** | Client requests to `/documents/confirm` carry only IDs and user actions (`confirm` / `correct` / `reject`). Backend never trusts client-supplied confidence, raw OCR text, or candidate values. |
| **SEC-02** | **Strict Exclusion of Aadhaar from Cloud-OCR Workflow** | BoloForm performs form-filling assistance only—not Aadhaar auth, identity matching, or document verification. Citizens are warned upfront not to upload Aadhaar and routed to voice/manual entry. **Important Honesty Rule:** We do NOT claim post-OCR text inspection prevents cloud transmission—once an image reaches a cloud OCR API, transmission has already happened. |
| **SEC-03** | **Accurate Temporary-Upload Lifecycle (FastAPI `UploadFile` Reality)** | Inspection of `starlette.formparsers.MultiPartParser` confirms multipart parsing uses `tempfile.SpooledTemporaryFile(max_size=self.max_file_size)`, which spills uploads above the spool threshold (`1 MiB` default) to OS temporary files before handler code runs. Therefore we accurately enforce **no permanent document storage** (never saving to `data/`, `data/pdfs/`, or SQLite; closing `UploadFile` in `finally`; applying `Content-Length`/streaming caps; recommending encrypted ephemeral OS `/tmp` or `tmpfs` in production) rather than falsely claiming bytes never touch disk. |
| **SEC-04** | **Mandatory Overwrite Protection (`409 Conflict`)** | Confirmed voice/manual answers (`FieldStatus.CONFIRMED`) cannot be overwritten by OCR candidates unless `overwrite_existing: true` is explicitly sent per field. |
| **SEC-05** | **Authenticated Session Isolation (`require_session_access`)** | Scanning, confirming, and cancelling require a valid session `Bearer` token (`SHA-256` constant-time verification). Document scanning is unavailable on pre-session `HomePage` so zero PII enters unauthenticated endpoints. |
| **SEC-06** | **Response & Log PII Minimization** | Scan responses return only mapped field candidates and minimal field-level snippets (no unnecessary full-document text dumps). Server logs emit only metadata (status, byte count class, provider name, latency, exception class)—never raw bytes, OCR text, extracted values, tokens, or `SARVAM_API_KEY`. |

---

## 2. Threat Matrix & Upload Hardening Controls

| Threat | Mitigation |
| :--- | :--- |
| **Malicious File / Polyglot / XSS (`<svg>`, `.html`, `.exe` renamed `.jpg`)** | Allowlist `image/jpeg`, `image/png`, `image/webp`, `application/pdf` checked via BOTH MIME header and **magic-byte signatures**. Never serve uploaded bytes back from any backend URL; frontend renders strictly via `Blob` `ObjectURL`. |
| **Memory / CPU DoS (Giant Upload, Pixel Bomb, Huge/Encrypted PDF)** | Reject `Content-Length` / streamed read `> 10 MB` (`413`); verify decoded image dimensions/pixels (`<= 4096×4096`, `<= 25 MP`); cap PDF pages (`<= 5`), reject encrypted or JavaScript-action PDFs (`400`/`415`); enforce `25s` provider timeout. |
| **Client Tampering with Confidence or OCR Provenance** | `confirm` endpoint loads server-stored `ocr_confidence` and `candidate_value` from SQLite `(session_id, scan_id, candidate_id)`. Any corrected value entered by the citizen is re-validated by `DeterministicExtractor` and recorded as `extraction_source="manual"` (not `"ocr"`). |
| **Stale / Duplicate Scan Confusion** | New scan marks previous `"pending"` scan for that `session_id` as `"superseded"`; expired scans (`> 30 min` or past `session.expires_at`) reject confirmation (`410`). |
| **Residual PII After Completion or Cancellation** | `/cancel` purges pending candidates immediately; `DELETE /api/sessions/{id}` and `purge_expired_sessions()` cascade-delete all session `ocr_scans` / `ocr_candidates` rows alongside `sessions` and PDFs. |
| **Credential Leakage to Frontend** | `SARVAM_API_KEY` remains backend-only (`Settings`); upstream HTTP error bodies stripped before client response; `vite build` scanned for zero credential strings. |

---

## 3. Document & OCR Candidate Lifecycle Diagram

```text
Browser Camera / File Picker (local Blob; ObjectURL revoked on close/confirm/unmount)
  │ Non-Aadhaar notice acknowledged; filename hints checked pre-upload
  ▼
POST /api/sessions/{id}/documents/scan (Bearer Token)
  ├── Starlette SpooledTemporaryFile unlinked in finally block (no permanent file saved)
  ├── Magic bytes + <= 10 MB + Pixel/PDF bounds validated
  ├── OCR extraction (MockDocumentOCRProvider or verified live adapter)
  ├── Post-OCR defense-in-depth: if accidental Aadhaar text appears, discard candidates & warn
  └── Stores temporary server-side candidates (TTL <= 30 min, bound to session_id + scan_id)
        │
        ├── Cancelled (/cancel) or Superseded (new scan) or Session Expired/Deleted ──► Purged from SQLite
        │
        ▼ Citizen hears TTS readback & submits explicit action per candidate_id
POST /api/sessions/{id}/documents/confirm (Bearer Token)
  ├── Resolves authoritative candidate from SQLite (never trusts client confidence/values)
  ├── Runs DeterministicExtractor validation; checks CONFIRMED overwrite approval (409)
  └── Persists ONLY explicitly confirmed/corrected values into sessions.fields_json
```

---

## 4. Security Sign-Off Checklist (Required Before Phase 3 Completion)

- [ ] `require_session_access` enforced on `/scan`, `/confirm`, and `/scans/{scan_id}/cancel` (`401` tests).
- [ ] Size (`<= 10 MB`), magic bytes, pixel bounds, PDF page limit (`<= 5`), and encrypted PDF rejection tested.
- [ ] Confirmed `SpooledTemporaryFile` / `UploadFile` closure in `finally` with zero files created in `./data/` or `./data/pdfs/`.
- [ ] Confirmed client cannot spoof `ocr_confidence`, `candidate_value`, or bypass `DeterministicExtractor` during `/confirm`.
- [ ] Confirmed `409 Conflict` when overwriting `FieldStatus.CONFIRMED` without `overwrite_existing=True`.
- [ ] Confirmed cascade deletion and TTL purge of `ocr_scans` / `ocr_candidates` on session deletion/expiry.
- [ ] Confirmed frontend bundle secret scan passes (`0` key matches).
