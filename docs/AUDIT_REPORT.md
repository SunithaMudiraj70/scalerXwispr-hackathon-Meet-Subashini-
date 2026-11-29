# BoloForm Production-Readiness Audit Report

**Audit Date:** 2026-11-28  
**Scope:** Full-stack codebase inspection across Frontend (`frontend/src/`), Backend (`backend/app/`), Voice Adapters (`backend/app/voice/`), Language Registry (`backend/app/config.py`, `backend/app/forms/definitions.py`), Docker & Security (`docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`), and Automated Tests (`backend/tests/`).

---

## 1. Executive Summary

BoloForm is a functional, clean, well-structured hackathon prototype that works end-to-end in **Demo Mode** with zero API keys, and implements verified **Sarvam AI Saaras (`saaras:v4`)** and **Bulbul (`bulbul:v3`)** REST adapters on the backend. During this audit, **7 safe bugs** were identified and fixed immediately in the codebase. Several **production-hardening gaps** (authentication/PII access control, live Sarvam integration tests against real audio/credentials, non-Docker Windows Indic PDF font support, and frontend automated tests) remain and must be resolved before production or live-citizen rollout.

---

## 2. Area-by-Area Audit Findings

### 2.1 Frontend (`frontend/src/`)
- **Pages & Navigation:** All 5 pages (`HomePage`, `LanguagePage`, `FormSelectPage`, `AssistantPage`, `ReviewPage`) exist and wire cleanly via `App.jsx` and `Header.jsx` step navigation.
- **API Endpoint Alignment:** Every call in `frontend/src/api/client.js` matches FastAPI routes under `/api/*` (`health`, `languages`, `forms`, `sessions`, `turn`, `fields`, `review`, `generate-pdf`, `pdf`, `export.json`, `voice/transcribe`, `voice/synthesize`).
- **Accessibility & Responsive Layout:** High-contrast light palette with teal/blue accents, `17px` base font, visible `:focus-visible` outlines, `role="status"` / `role="alert"` regions, and responsive grids.
- **Bugs Found & Fixed in Frontend:**
  1. **Duplicate TTS Playback on Form Entry (`App.jsx` + `AssistantPage.jsx`):** Previously both `App.jsx` (`handleSelectForm` / `handleResumeSession`) and `AssistantPage.jsx` (`useEffect`) triggered `speakText()` when entering `AssistantPage`, cutting off audio. Fixed so `AssistantPage.jsx` is the single speaker for active form questions.
  2. **Redundant `/review` Call (`AssistantPage.jsx` + `App.jsx`):** When the final confirmation already transitioned `session.state` to `REVIEW`, `submitAnswer` called `onGoToReview()`, issuing a redundant `POST /api/sessions/{id}/review`. Fixed with `onGoToReview(true)`.
  3. **Orphaned Sessions on Language Change (`useFormSession.js`):** Clicking `← Change Language` and picking another language created a new session instead of calling `api.selectLanguage(sessionId, languageCode)`. Fixed so active non-completed sessions reuse `api.selectLanguage`.
  4. **Stuck Voice Banner & Hidden Mic Error (`ReviewPage.jsx`):** If `startListening` failed (permission denied or unsupported browser) during field correction on `ReviewPage`, `voiceTargetField` stayed stuck and `voiceAgent.micError` was not displayed. Fixed by clearing `voiceTargetField` on `micError` and rendering `voiceAgent.micError`.
  5. **Hardcoded `audio/webm` MIME/Filename (`useVoiceAgent.js` + `client.js`):** Updated `MediaRecorder` blob creation and upload filename extension to reflect `recorder.mimeType` (supporting Safari `audio/mp4` / Firefox `audio/ogg`).

### 2.2 Backend (`backend/app/`)
- **FastAPI & Pydantic:** Clean validation via Pydantic v2 (`models.py`), deterministic `ConversationEngine` (`engine.py`), SQLite persistence (`database.py`), deterministic parser (`extractor.py`), and ReportLab PDF generation (`pdf_generator.py`).
- **Bugs Found & Fixed in Backend:**
  1. **`UNCERTAIN` Fields Allowed Into PDF & Unpersisted `CONFIRMED` Status (`main.py` + `engine.py`):** `generate_pdf_endpoint` previously checked only `session.missing_fields` (which excludes non-empty `UNCERTAIN` fields after failed edits) and updated `NEEDS_CONFIRMATION -> CONFIRMED` only in memory without persisting it to SQLite. Fixed to block `UNCERTAIN` fields and persist confirmed field statuses.
  2. **Stale PDF After Post-Completion Edit (`engine.py`):** Editing a field after `COMPLETED` left `state = COMPLETED` and `pdf_filename` pointing to the outdated PDF. Fixed so editing reverts `state` to `REVIEW` and clears `pdf_filename`.
  3. **Unsafe Path Join & Missing Disk File Check (`main.py`):** `download_pdf` used string formatting without verifying path containment or file existence. Fixed with `Path.resolve()` boundary check and 404 check.
  4. **Unbounded Audio Upload (`main.py`):** `/api/voice/transcribe` read arbitrary upload sizes into memory. Added a 15 MB safeguard (HTTP 413).
- **Remaining Incomplete Business Logic:**
  - `DeterministicExtractor` extracts numeric digits (Arabic, Telugu, Devanagari) and `"thousand"`/`"lakh"` units, **but does not parse spoken number words** (e.g., `"sixty seven"`, `"అరవై ఏడు"`, `"सड़सठ"`). If Sarvam STT transcribes ages or incomes as words instead of numerals, extraction will ask the user to repeat in digits.
  - `AIExtractorInterface` in `extractor.py` has no LLM implementation yet (only `DeterministicExtractor`).
  - `delete_session` / retention cleanup is not implemented in `SessionRepository`.

### 2.3 Voice Integration (`backend/app/voice/`)
- **Sarvam Adapters (`sarvam.py`):**
  - **STT:** `POST https://api.sarvam.ai/speech-to-text`, header `api-subscription-key`, multipart `file`, `model="saaras:v4"`, `mode="transcribe"`, `language_code` (`te-IN`, `hi-IN`, `en-IN`).
  - **TTS:** `POST https://api.sarvam.ai/text-to-speech`, header `api-subscription-key`, JSON `{ text, language_code, model: "bulbul:v3", speaker: "shubh", pace: 1.0, speech_sample_rate: 22050, output_audio_codec: "wav" }`.
  - **Missing-Key Handling:** Raises `MissingAPIKeyError` directly when empty; `/api/voice/transcribe` returns HTTP `503` if live mode is forced without a key; `/api/voice/synthesize` gracefully returns `fallback_to_text=True`.
- **Audio Transmission & Mock Behavior:**
  - In **Demo Mode** (`SARVAM_API_KEY` unset or `APP_DEMO_MODE=true`), the frontend uses **Browser Web SpeechRecognition** (`SpeechRecognition` / `webkitSpeechRecognition`) or **one-tap demo sample strings**, and backend `/api/voice/transcribe` uses `MockVoiceSTTProvider` (`provider="demo-mock"`, `is_demo=True`). Real microphone audio blobs are **only** transmitted to `/api/voice/transcribe` -> Sarvam when `voiceMode === 'live_sarvam'`.
  - **Important Live Audio Caveat:** Browser `MediaRecorder` produces `audio/webm` (Opus) or `audio/mp4`. While Sarvam docs list `webm`/`mp4`/`ogg`, live end-to-end latency, chunking for utterances >30s, and microphone `MediaRecorder` codec compatibility with `saaras:v4` have **not** been tested against the live Sarvam API because no API key is present in this environment.

### 2.4 Language Support (`config.py`, `definitions.py`, `pdf_generator.py`)
- **Active Verified Languages:** `te-IN` (Telugu), `hi-IN` (Hindi), `en-IN` (English) have complete questions, confirmations, error prompts, and intent tokens (`yes`/`no`/`skip`).
- **Separate STT & TTS Tracking:** Properly separated in `LANGUAGE_REGISTRY` (e.g., Odia maps `stt_code="or-IN"` vs `tts_code="od-IN"`).
- **Planned (Unimplemented) Languages:** `ta-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `or-IN` are marked `status="planned"` and `verified=False`; selecting them via API returns HTTP 400 with available options.
- **Mixed-Language Gap:** `SARVAM_STT_MODE` defaults to `"transcribe"`. For heavily code-mixed speech (Tenglish/Hinglish), `"codemix"` mode or testing code-mixed transcripts through `DeterministicExtractor` needs live validation, and `pdf_generator.py` falls back to `Helvetica` (replacing non-Latin-1 scripts with `?`) if Telugu/Devanagari `.ttf` fonts are missing on a Windows host (`Nirmala.ttc` is a `.ttc` collection which ReportLab's `TTFont` skips without `subfontIndex`). Linux Docker installs `fonts-lohit-telugu` and `fonts-lohit-deva` `.ttf` files.

### 2.5 Docker & Security
- **Docker Config:** `frontend/Dockerfile` builds Vite and serves via Nginx on `0.0.0.0:3000` (`ports: "3000:3000"`), proxying `/api/` to `http://backend:8000/api/` (service name `backend`, no `localhost` inside containers). `boloform_data` volume persists SQLite and PDFs. `docker compose config --quiet` passed; live `docker compose up --build` could not run here because the Windows Docker Desktop daemon was stopped.
- **Security Issues (Critical Before Production):**
  1. **Unauthenticated Session & PII Exposure (HIGH):** `GET /api/sessions` exposes recent `session_id`s, and `GET /api/sessions/{session_id}`, `GET /api/sessions/{session_id}/pdf`, and `GET /api/sessions/{session_id}/export.json` return full citizen PII and reported medical symptoms **without authentication, bearer tokens, or ownership checks**. Any user on the same host/network can enumerate or fetch another citizen's form.
  2. **No Rate Limiting or Abuse Protection (MEDIUM):** `/api/voice/transcribe` and `/api/voice/synthesize` have no per-IP or per-session rate limits; in live mode, an unauthenticated caller could exhaust Sarvam API quota.
  3. **Unencrypted SQLite PII & Plaintext PDFs at Rest (MEDIUM):** Citizen phone numbers, addresses, incomes, and symptoms are stored unencrypted in SQLite and on disk in `data/pdfs/` without TTL/auto-purge.
  4. **Permissive Nginx / HTTP Transport in Local Docker (MEDIUM):** Local Docker serves over plain `http://localhost:3000`; microphone `getUserMedia` requires HTTPS in browsers on any non-localhost origin.
  5. **CORS Wildcard Fallback (`main.py`):** `origins or ["*"]` with `allow_credentials=True` is unsafe if `CORS_ORIGINS` is ever cleared in production.

### 2.6 Testing Status
- **Existing Verified Checks:**
  - `backend/tests/` (`pytest`): **13 existing tests + 1 new regression test = 14 tests** covering health, form selection, Telugu/Hindi/English extraction, validation, state machine, SQLite resume, Sarvam missing-key errors, PDF confirmation/missing/uncertain guards, and JSON export.
  - `frontend`: `npm run build` succeeds.
  - Local E2E proxy flow (`:3000` -> `:8000`) verified for Telugu Pension creation through PDF download.
- **Missing Tests:**
  - No `httpx` mock-transport unit tests verifying exact `SarvamSTTProvider` and `SarvamTTSProvider` HTTP request shapes (`multipart/form-data` fields, `api-subscription-key` header, `audios[0]` base64 decoding, HTTP 401/500/timeout handling).
  - No automated Hospital Registration end-to-end PDF test (including `[User-Reported Only]` label check in PDF output).
  - No frontend unit/component/Playwright tests (Vitest / React Testing Library / Playwright).
  - No live Docker container smoke test (`docker compose up --build` with daemon running).

---

## 3. Summary Table: Working vs. Incomplete vs. Issues

| Category | Status | Details |
| :--- | :--- | :--- |
| Demo-mode end-to-end journey | **Working** | Language → Form → 1-question flow → Review → PDF & JSON export without API keys |
| Telugu, Hindi, English prompts | **Working** | Verified state machine, confirmations, skip warnings, inline edits, SQLite resume |
| Bug fixes applied in audit | **Fixed** | Double TTS, redundant `/review`, language-change session reuse, ReviewPage mic errors, `UNCERTAIN` PDF block, post-PDF edit invalidation, PDF path check, 15 MB upload cap |
| Live Sarvam STT/TTS E2E | **Unverified live** | Adapters match `docs.sarvam.ai`, but untested with real `SARVAM_API_KEY` & browser `MediaRecorder` |
| Spoken number-word parsing | **Incomplete** | `age` / `monthly_income` require digits (or `thousand`/`lakh` with digits) |
| Windows Indic PDF font | **Partial** | Works in Docker (`fonts-lohit-*`); Windows lacks `.ttc` `subfontIndex` handling |
| Session Auth / Rate Limiting / Encryption | **Missing (Security)** | Must be added before multi-user or public deployment |
| Frontend & Mock-HTTP Sarvam tests | **Missing** | No Vitest/Playwright suite; no mocked `httpx` Sarvam payload tests |

---

## 4. Prioritized Implementation Plan (Before Production / Live Voice)

### P0 — Must Resolve Before Live Voice & Public Pilot
1. **Verify Live Sarvam Integration (`saaras:v4` + `bulbul:v3`):** Test real browser `MediaRecorder` blobs (`webm`/`mp4`) against `SARVAM_API_KEY`, enforce max recording duration (<30s in UI), and test `"codemix"` vs `"transcribe"` modes for Tenglish/Hinglish.
2. **Add Session Authorization & Disable Public Session Enumeration:** Issue a signed session token (or short-lived cookie/PIN) on `POST /api/sessions`, remove/protect unauthenticated `GET /api/sessions` listing in production, and require session token on `GET/PATCH/POST/PDF/JSON` routes.
3. **Add Rate Limiting & HTTPS:** Terminate TLS (reverse proxy) so `getUserMedia` works off `localhost`, and add rate limiting (e.g., `slowapi`) on `/api/voice/*` to protect Sarvam quota.
4. **Fix Windows Indic Font Support & Add Mock-HTTP Voice Tests:** Support `.ttc` `subfontIndex` (or bundle `NotoSansTelugu` / `NotoSansDevanagari` `.ttf` fonts) and add `httpx.MockTransport` tests for `SarvamSTTProvider` / `SarvamTTSProvider`.

### P1 — High-Value Reliability & Accessibility Improvements
5. **Spoken Number-Word & LLM Extraction Fallback:** Add Telugu/Hindi/English number-word normalization (e.g., `"sixty five"` → `65`) and implement an optional `AIExtractorInterface` adapter for complex free-form addresses/symptoms.
6. **Data Retention & Privacy Hygiene:** Add session/PDF TTL auto-cleanup (e.g., delete completed PII after download or 24h) and restrict `CORS_ORIGINS` strictly (never `["*"]` with credentials).
7. **Frontend Automated Tests & Docker CI Verification:** Add React Testing Library / Playwright E2E tests and run `docker compose up --build` in CI with an active Docker daemon.

### P2 — Language Expansion
8. **Verify Expansion Languages:** Author and native-speaker-verify form labels, questions, confirmation templates, and `yes`/`no`/`skip` intent tokens before flipping `verified=True` for Tamil, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi, and Odia.
