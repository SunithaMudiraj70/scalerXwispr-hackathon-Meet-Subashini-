# BoloForm — Session Security, Privacy & PII Lifecycle Report

**Date:** 2026-11-28  
**Scope:** Backend session authorization, SQLite token storage, deletion & expiry purge, CORS hardening, and frontend tab-scoped token integration.

---

## 1. Original Vulnerabilities

1. **Unauthenticated Session Enumeration (`GET /api/sessions`):** Returned up to 10 recent `session_id`s and progress metadata to any unauthenticated caller.
2. **Unauthenticated Session PII Access:** `GET /api/sessions/{id}`, `POST .../turn`, `PATCH .../fields/{name}`, `POST .../generate-pdf`, `GET .../pdf`, and `GET .../export.json` accepted any known `session_id` without authorization.
3. **No Session Deletion Endpoint:** Users had no way to erase their form PII or generated PDFs from SQLite/disk.
4. **No Automatic Data Expiry / Purge:** Completed and abandoned citizen forms remained in SQLite and `data/pdfs/` indefinitely.
5. **Unsafe CORS Wildcard Fallback:** `allow_origins=origins or ["*"]` paired with `allow_credentials=True` allowed wildcard credentialed CORS if `CORS_ORIGINS` was blank.

---

## 2. Changes Made

| Area | Files Updated | Summary |
| :--- | :--- | :--- |
| Config & CORS | [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py), [.env.example](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/.env.example) | Added `session_retention_hours` (default `24.0`), rejected `*` origins, required explicit `CORS_ORIGINS` in `production`, and defaulted dev to explicit localhost origins. |
| SQLite & Lifecycle | [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py) | Added `access_token_hash` & `expires_at` columns (with safe `ALTER TABLE` migration), SHA-256 token hashing + `secrets.compare_digest`, `delete_session`, and `purge_expired_sessions`. Removed `list_recent_sessions`. |
| Models & Engine | [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py), [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py) | Generated `secrets.token_urlsafe(32)` once on `create_session`, returning `SessionCreateResponse` with `access_token` while storing only its hash. |
| FastAPI Routes | [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py) | Removed `GET /api/sessions`, added `require_session_access` (`Authorization: Bearer`) across all session/PDF/JSON routes, added `DELETE /api/sessions/{session_id}`, ran startup purge, and locked CORS to `allow_credentials=False` + explicit origins/methods/headers. |
| Frontend Integration | [client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js), [useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js), [HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx), [ReviewPage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/ReviewPage.jsx), [App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx), [uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js) | Stored `{ sessionId, accessToken }` in `window.sessionStorage`, attached `Authorization: Bearer` headers, switched PDF/JSON downloads to authenticated `fetch` + Blob URLs, added graceful `401` expiry recovery, and added **Delete My Form** confirmation UI. |
| Tests & Docs | [test_session_security.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_session_security.py), [README.md](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/README.md) | Added 6 dedicated security regression tests and updated existing integration tests for Bearer auth. |

---

## 3. New Authorization Flow

1. User starts a form → Frontend calls `POST /api/sessions`.
2. Backend generates `session_id` (UUIDv4) and `access_token = secrets.token_urlsafe(32)`, persists `SHA-256(access_token)` as `access_token_hash` in SQLite, and returns `access_token` **only** in that creation response.
3. Frontend stores `{ sessionId, accessToken }` in `window.sessionStorage` (never in URLs, visible UI, or console logs).
4. Every subsequent call (`GET`, `POST`, `PATCH`, `DELETE`, PDF download, JSON export) sends `Authorization: Bearer <access_token>`.
5. Backend `require_session_access` purges expired records, validates the Bearer token against `access_token_hash` using `secrets.compare_digest`, and returns an identical `401 Unauthorized` (`"Invalid or expired session authorization."`) for missing/wrong/expired/deleted sessions so attackers cannot probe whether another citizen's `session_id` exists.

---

## 4. Token Storage Design & Trade-Offs

- **Choice:** `window.sessionStorage` (`boloform_active_session`).
- **Why:** Survives page refreshes inside the same browser tab (preserving session resume for elderly users if they accidentally hit Refresh), while clearing automatically when the tab/window closes and avoiding cross-tab or long-lived `localStorage` persistence of PII credentials.
- **Trade-off:** Opening a brand-new tab starts a fresh session rather than resuming across tabs, and `sessionStorage` remains accessible to same-origin scripts (requiring strict XSS hygiene / CSP in production). For a production multi-device service, `HttpOnly; Secure; SameSite=Lax` cookies or citizen OTP auth would replace `sessionStorage`.

---

## 5. Deletion & Expiry Behavior

- **Immediate User Deletion (`DELETE /api/sessions/{session_id}`):** Authenticated via Bearer token; validates PDF path containment within `pdf_output_dir` (`Path.resolve()` parent check), deletes only that session's PDF file, deletes the SQLite row, and clears frontend `sessionStorage` after explicit UI confirmation.
- **Configurable Retention (`SESSION_RETENTION_HOURS`, default `24` hours):** Each session stores `expires_at` (sliding forward on active `update_session` calls so active users are never cut off mid-form). `purge_expired_sessions()` removes expired SQLite rows and their associated PDFs on app startup and session creation/access, logging only non-PII exception class names on filesystem/SQLite errors.

---

## 6. CORS Changes

- Removed `origins or ["*"]` and `allow_credentials=True`.
- `Settings.get_cors_origins()` rejects `"*"` with a `ValueError`, fails startup in `APP_ENV=production` if `CORS_ORIGINS` is empty, and defaults in local development to `["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173"]`.
- `CORSMiddleware` allows only `GET`, `POST`, `PATCH`, `DELETE`, `OPTIONS` and `Authorization`, `Content-Type` headers.

---

## 7. Tests Executed & Results

All tests below were executed after the final edit:

- **Backend `pytest -v`:** **24 passed, 0 failed** (`2.7s` — see exact output from verification run).
  - `test_session_listing_is_disabled` — `PASS`
  - `test_session_creation_returns_token_and_stores_only_hash` — `PASS`
  - `test_authorization_enforced_across_all_session_endpoints` (missing token, wrong token, non-existent ID parity across all 10 protected routes) — `PASS`
  - `test_delete_session_removes_db_record_and_only_its_pdf` — `PASS`
  - `test_expired_sessions_purged_while_active_sessions_preserved` — `PASS`
  - `test_cors_rejects_wildcard_and_requires_explicit_production_origins` — `PASS`
  - All 18 existing pension, hospital, extraction, voice, and PDF tests — `PASS`
- **Frontend `vite build`:** `PASS` (all modules compiled cleanly).

---

## 8. Remaining Limitations (Hackathon MVP vs. Production)

This implementation hardens the hackathon MVP against casual session enumeration and unauthorized data access, **but it is not yet production-ready for public multi-tenant healthcare or government deployment**:

1. **No User Identity / Multi-Factor Auth:** Anyone holding a tab's Bearer token can access that session until expiry; production requires citizen authentication (e.g., OTP / DigiLocker) or `HttpOnly` signed cookies.
2. **Unencrypted SQLite & PDFs at Rest:** PII and reported symptoms are stored in plaintext inside SQLite and `data/pdfs/` until deleted/expired; production needs disk/database encryption and KMS-managed keys.
3. **No Per-IP Rate Limiting on `/api/sessions` or `/api/voice/*`:** Needed in production to prevent automated session creation spam or Sarvam API quota exhaustion.
4. **In-Process Expiry Cleanup:** Runs on startup and session requests rather than an out-of-band cron/worker; acceptable for MVP, whereas production should run scheduled background purges.
