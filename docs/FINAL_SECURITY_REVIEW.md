# BoloForm — Final Security Integration Review

**Date:** 2026-11-28  
**Reviewer Role:** Senior Application Security & Full-Stack QA Engineer  
**Status Legend:** `PASS` | `FAIL` | `PARTIAL` | `NOT TESTED`

---

## 1. Files Inspected

- **Backend:**
  - [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py)
  - [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py)
  - [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py)
  - [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py)
  - [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py)
- **Frontend:**
  - [frontend/src/api/client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js)
  - [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js)
  - [frontend/src/App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx)
  - [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx)
  - [frontend/src/pages/ReviewPage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/ReviewPage.jsx)
- **Configuration & Build Artifacts:**
  - [.gitignore](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/.gitignore), [.env.example](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/.env.example), `frontend/dist/assets/index-B7oP9ulY.js`
- **Test Suites:**
  - [backend/tests/test_session_security.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_session_security.py) and all modules under `backend/tests/`

---

## 2. Security Checks Executed & Actual Results

### 2.1 Session Expiry Policy
| Check | Result | Findings |
| :--- | :--- | :--- |
| Operations extending expiry | `PASS` | Active edits (`select_language`, `select_form`, `process_turn`, `update_field_manually`) extend `expires_at` (`now + SESSION_RETENTION_HOURS`), **capped** at `created_at + 2 * SESSION_RETENTION_HOURS` (`48h` max with default `24h`). |
| Read-only & completion operations | `PASS` | `GET /api/sessions/{id}`, `/pdf`, `/export.json`, `move_to_review`, and `mark_pdf_completed` pass `extend_expiry=False` and never extend retention. |
| Expired session access | `PASS` | `require_session_access` purges expired records and returns `401 Unauthorized`; SQLite row + PDFs are removed. |
| Consistency across restart | `PASS` | `created_at` and `expires_at` persist in SQLite; `create_app()` purges expired sessions on startup. |

### 2.2 Session & PDF Deletion
| Check | Result | Findings |
| :--- | :--- | :--- |
| PDF absent on deletion | `PASS` | `DELETE /api/sessions/{id}` succeeds (`200`) when no PDF exists. |
| PDF present on deletion | `PASS` | Removes the generated PDF and SQLite row; subsequent `GET` returns `401`. |
| Multiple generated PDFs per session | `PASS` | Added `pdf_files_json` tracking in SQLite; switching forms (`pension` → `hospital`) and regenerating cleans **all** PDFs created for that session. |
| File deletion failure (`OSError`/`PermissionError`) | `PASS` | Surfaces HTTP `500` via `SessionCleanupError` and **preserves** the SQLite row so the user can retry without orphaning disk PII. |
| SQLite deletion failure (`sqlite3.Error`) | `PASS` | Surfaces HTTP `500` instead of falsely returning `{"deleted": true}`. |
| Concurrent PDF download & deletion | `PASS` | Replaced Starlette `FileResponse` with atomic `pdf_path.read_bytes()` + `Response` (`404` if deleted before read), eliminating `FileResponse` TOCTOU `RuntimeError`. |
| Path traversal attempts | `PASS` | `_validate_pdf_filename` rejects `/`, `\`, `..`, and non-basename paths (`SessionCleanupError` → `500`); outside files remain untouched. |
| Cross-session file isolation | `PASS` | Verified unrelated PDFs inside `pdf_output_dir` remain intact after deletion. |

### 2.3 Frontend Token Lifecycle
| Check | Result | Findings |
| :--- | :--- | :--- |
| Refresh preserves current tab session | `PASS` (Code + Build) | `window.sessionStorage` (`boloform_active_session`) restores via `GET /api/sessions/{id}` on reload. |
| New session replaces active session | `PASS` (Code + Build) | `setStoredSessionAuth` overwrites tab storage; `resetSession()` clears it before starting fresh. |
| `401` clears invalid credentials & recovers UI | `PASS` (Code + Build) | `handleAuthFailure` clears `sessionStorage` and `session`; `App.jsx` `useEffect` resets `page` to `'home'` so the user never sees a blank page. |
| Deletion clears credentials | `PASS` (Code + Build) | `deleteCurrentSession()` clears `sessionStorage` and redirects to `HomePage`. |
| PDF & JSON downloads use `Authorization` header | `PASS` (Code + Build) | `downloadAuthenticatedFile` fetches with `Authorization: Bearer` and downloads via short-lived `Blob` URLs; tokens never appear in URLs or history. |
| No token logging | `PASS` | `Select-String` across `frontend/src/**/*.{js,jsx}` found **0** `console.*` calls. |
| Multi-tab isolation | `PARTIAL` (Design + Code) | `window.sessionStorage` is tab-isolated and `getAuthHeaders(sessionId)` verifies `stored.sessionId === sessionId`; multi-tab browser execution was not run interactively in Chrome. |

### 2.4 Security Configuration
| Check | Result | Findings |
| :--- | :--- | :--- |
| Production CORS fails safely without explicit origins | `PASS` | `Settings(app_env="production", cors_origins="").get_cors_origins()` raises `ValueError`. |
| No wildcard credentialed CORS | `PASS` | `*` is rejected by `get_cors_origins()`; `CORSMiddleware` sets `allow_credentials=False`. |
| No API keys in frontend build output | `PASS` | `Select-String` on `frontend/dist/assets/*.js` for `SARVAM_API_KEY`, `api-subscription-key`, `access_token_hash` returned **0** matches. |
| `.env`, PDFs, DBs excluded from Git | `PASS` | Verified `.gitignore` excludes `.env`, `*.db`, `*.sqlite*`, `data/`, `*.pdf`. |
| Session IDs alone cannot authorize access | `PASS` | All 10 session routes require `Authorization: Bearer <token>`. |
| Non-enumerating error responses | `PASS` | Missing, wrong, expired, deleted, and non-existent IDs return identical `401` responses. |

---

## 3. Bugs Found & Fixed During This Review

1. **Unbounded Sliding Expiry (`database.py`, `engine.py`):** Previously `update_session` extended `expires_at` indefinitely (including on `move_to_review` and `mark_pdf_completed`). Fixed by capping active-edit sliding extensions at `created_at + 2 * retention_hours` and passing `extend_expiry=False` on review/completion transitions.
2. **Silent Cleanup Failures & Orphaned Multi-PDFs (`database.py`, `main.py`):** `_safe_remove_pdf` previously swallowed `OSError` and deleted only the latest `pdf_filename`, allowing `DELETE` to return `200 {"deleted": true}` even if disk unlink failed or an earlier form's PDF remained on disk. Fixed by tracking `pdf_files_json`, raising `SessionCleanupError` → HTTP `500` on file/DB/traversal failure, and preserving the DB row on file-unlink failure.
3. **Concurrent Download vs. Deletion `FileResponse` Crash (`main.py`):** Starlette `FileResponse` raised `RuntimeError` when a concurrent `DELETE` unlinked the PDF between `is_file()` and streaming. Replaced with atomic `pdf_path.read_bytes()` returning `Response` (or clean `404` on `OSError`).
4. **Blank Screen on Mid-Flow `401` Expiry (`App.jsx`) & Cross-Session Header Guard (`client.js`):** Added a `useEffect` in `App.jsx` returning to `'home'` when `session` becomes `null`, and scoped `getAuthHeaders(sessionId)` to attach the Bearer token only when `stored.sessionId === sessionId`.

---

## 4. Remaining Limitations

1. **Hackathon MVP Scope (Not Production Multi-Tenant Auth):** Tab-scoped Bearer tokens protect against casual enumeration and cross-tab leakage, but production deployment requires user authentication (OTP/OAuth), `HttpOnly; Secure` cookies, TLS termination, and at-rest DB/PDF encryption.
2. **No Rate Limiting:** `/api/sessions` creation and `/api/voice/*` endpoints lack per-IP rate limiting to guard against abuse or Sarvam quota exhaustion.
3. **Interactive Multi-Tab Browser Test Not Run:** Live Chrome multi-tab DOM testing (`NOT TESTED` interactively due to unavailable Chrome remote debugging).

---

## 5. Exact Test Output

```text
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-8.3.4, pluggy-1.7.0 -- C:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 28 items

tests/test_conversation_and_sessions.py::test_telugu_pension_conversation_and_session_resume PASSED [  3%]
tests/test_conversation_and_sessions.py::test_low_confidence_and_skip_and_inline_correction PASSED [  7%]
tests/test_extraction_and_validation.py::test_telugu_hindi_english_name_extraction_preserves_identity PASSED [ 10%]
tests/test_extraction_and_validation.py::test_contact_number_validation_rejects_invalid_numbers PASSED [ 14%]
tests/test_extraction_and_validation.py::test_age_and_income_extraction_including_indic_numerals PASSED [ 17%]
tests/test_extraction_and_validation.py::test_symptom_field_adds_unverified_warning PASSED [ 21%]
tests/test_extraction_and_validation.py::test_multilingual_intent_detection PASSED [ 25%]
tests/test_health_and_forms.py::test_health_endpoint PASSED              [ 28%]
tests/test_health_and_forms.py::test_unsupported_language_rejected_with_available_options PASSED [ 32%]
tests/test_health_and_forms.py::test_form_selection_pension_and_hospital PASSED [ 35%]
tests/test_pdf_export.py::test_pdf_generation_requires_confirmation_and_all_required_fields PASSED [ 39%]
tests/test_pdf_export.py::test_pdf_blocks_uncertain_fields_and_invalidates_after_post_pdf_edit PASSED [ 42%]
tests/test_pdf_export.py::test_telugu_hindi_hospital_pdfs_preserve_unicode_and_symptom_disclaimer PASSED [ 46%]
tests/test_session_security.py::test_session_listing_is_disabled PASSED  [ 50%]
tests/test_session_security.py::test_session_creation_returns_token_and_stores_only_hash PASSED [ 53%]
tests/test_session_security.py::test_authorization_enforced_across_all_session_endpoints PASSED [ 57%]
tests/test_session_security.py::test_delete_session_removes_db_record_and_only_its_pdf PASSED [ 60%]
tests/test_session_security.py::test_expired_sessions_purged_while_active_sessions_preserved PASSED [ 64%]
tests/test_session_security.py::test_cors_rejects_wildcard_and_requires_explicit_production_origins PASSED [ 67%]
tests/test_session_security.py::test_readonly_and_completion_do_not_extend_expiry_and_sliding_is_capped PASSED [ 71%]
tests/test_session_security.py::test_delete_session_absent_pdf_and_multiple_pdfs_per_session PASSED [ 75%]
tests/test_session_security.py::test_delete_session_handles_file_db_failures_and_path_traversal PASSED [ 78%]
tests/test_session_security.py::test_concurrent_pdf_download_and_deletion PASSED [ 82%]
tests/test_voice_providers.py::test_sarvam_providers_raise_clear_error_when_key_missing PASSED [ 85%]
tests/test_voice_providers.py::test_voice_endpoints_in_demo_and_forced_live_missing_key PASSED [ 89%]
tests/test_voice_providers.py::test_invalid_audio_format_returns_415 PASSED [ 92%]
tests/test_voice_providers.py::test_mocked_sarvam_stt_success_errors_and_timeouts PASSED [ 96%]
tests/test_voice_providers.py::test_mocked_sarvam_tts_bulbul_v4_flash_caching_and_speaker_fallback PASSED [100%]

======================== 28 passed, 1 warning in 5.92s ========================

> boloform-frontend@0.1.0 build
> vite build

✓ 43 modules transformed.
dist/index.html                   0.49 kB │ gzip:  0.33 kB
dist/assets/index-9NiScSGl.css   22.81 kB │ gzip:  4.66 kB
dist/assets/index-B7oP9ulY.js   199.34 kB │ gzip: 62.64 kB
✓ built in 2.38s
Bundle secret matches count: 0
Frontend console.* calls count: 0
```

---

## 6. Hackathon Demo Suitability Verdict

**Yes — BoloForm is appropriate and ready for a controlled hackathon demo.** All 28 automated backend and security regression tests pass, the frontend builds with zero secret leakage, and sessions have per-tab Bearer authorization, non-enumerating errors, explicit user deletion, and capped 24-hour automatic expiry. It is **not** intended for unauthenticated public multi-user production hosting without adding user identity verification, TLS, rate limiting, and encryption at rest.
