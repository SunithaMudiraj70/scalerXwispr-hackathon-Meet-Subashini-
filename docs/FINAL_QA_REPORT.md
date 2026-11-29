# BoloForm — Final End-to-End QA & Reliability Report

**Date:** 2026-11-28  
**Environment:** Windows 11, Python 3.11.9, Node v24.6.0, Vite 5.4.21, FastAPI 0.115.6  
**Status Legend:**
- `PASS` — Actually executed and passed
- `FAIL` — Executed and failed
- `NOT TESTED` — Not executed in this environment
- `PARTIAL` — Only some aspects verified

---

## 1. Features Tested

| Feature Area | Scope Executed | Status |
| :--- | :--- | :--- |
| FastAPI health, language registry & form catalog | `/api/health`, `/api/languages`, `/api/forms` | `PASS` |
| Stateful Conversation Engine | `WELCOME` → `ASK_QUESTION` → `CONFIRM` → `REVIEW` → `COMPLETED` | `PASS` |
| Pension & Hospital Form Extraction & Validation | Required fields, phone numbers, ages, incomes, spoken number words, unverified symptom disclaimer | `PASS` |
| SQLite Session Persistence & Recovery | Create, update, resume across fresh app instance | `PASS` |
| Sarvam Saaras v4 STT & Bulbul v4 Flash TTS (Live API) | Real backend calls with configured `.env` key across `te-IN`, `hi-IN`, `en-IN` | `PASS` |
| Sarvam Provider Mocked Error/Timeout/Cache Tests | Missing key, invalid audio (`415`), `401`, `ReadTimeout`, speaker fallback, LRU cache | `PASS` |
| Vite Frontend Build & `/api` Proxy to Backend | `npm run build` + live HTTP requests through `http://127.0.0.1:3000/api/*` | `PASS` |
| PDF Generation & Inspection (`te-IN`, `hi-IN`, `en-IN`) | Font embedding (`Nirmala.ttc` / `SegoeUI`), zero `?` replacement artifacts, page fit | `PASS` |
| Live Interactive Chrome DOM & Physical Microphone | Browser automation (`DevToolsActivePort` missing) & physical mic hardware | `NOT TESTED` |
| Docker Daemon Container Build (`docker compose up --build`) | `docker compose config --quiet` passed; Docker Desktop daemon was not running | `PARTIAL` |

---

## 2. Tests Passed and Failed

- **Backend Automated Suite (`pytest -v`):** **18 passed, 0 failed** (`2.50s`).
  - [test_health_and_forms.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_health_and_forms.py) (3 tests) — `PASS`
  - [test_extraction_and_validation.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_extraction_and_validation.py) (5 tests, including spoken Hindi/Telugu/English number-word regression test) — `PASS`
  - [test_conversation_and_sessions.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_conversation_and_sessions.py) (2 tests) — `PASS`
  - [test_pdf_export.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_pdf_export.py) (3 tests, including Telugu & Hindi Hospital PDF Unicode/disclaimer checks) — `PASS`
  - [test_voice_providers.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_voice_providers.py) (5 tests, including `415` invalid format, `401`, `ReadTimeout`, LRU caching) — `PASS`
- **Frontend Production Build (`npm run build`):** `PASS` (`43 modules transformed`, built in `1.92s`).
- **Frontend Unit/Component Tests:** `NOT TESTED` (no Vitest/Playwright suite exists in `frontend/package.json`).

---

## 3. Actual Live API Tests

Executed through the running Vite proxy (`http://127.0.0.1:3000/api/*` → FastAPI `:8000`) with `SARVAM_API_KEY` configured in backend `.env` (`mode: live_sarvam`, `stt_model: saaras:v4`, `tts_model: bulbul:v4-flash`):

1. **Telugu (`te-IN`) Pension Flow — `PASS`**
   - Live TTS generated question audio (`98,828` bytes WAV) and confirmation audio (`179,972` bytes WAV); repeated TTS call hit the in-memory LRU cache (`"Served from TTS audio cache."`).
   - Live STT (`saaras:v4`) transcribed synthesized Telugu WAV speech into `'నా పేరు లక్ష్మీదేవి.'` (`language_code='te-IN'`, `confidence=0.9`, `provider='sarvam-saaras'`, `is_demo=False`).
   - Conversation engine extracted `లక్ష్మీదేవి`, confirmed via `'అవును.'`, completed all 6 fields, and generated PDF `boloform_pension_ac5f2ad7.pdf`.
2. **Hindi (`hi-IN`) Hospital Registration Flow — `PASS`**
   - Live TTS generated question audio (`81,188` bytes WAV).
   - Live STT (`saaras:v4`) transcribed synthesized Hindi WAV speech into `'मेरा नाम रामू नायक है।'` (`language_code='hi-IN'`, `confidence=0.9`).
   - Earlier live test also observed `saaras:v4` returning spoken word `'बासठ'` for Hindi age 62 (`'मेरी उम्र बासठ साल है।'`), which prompted adding spoken number-word parsing in `extractor.py`.
   - Completed all 6 Hospital fields and generated PDF `boloform_hospital_ac041a2a.pdf`.
3. **English (`en-IN`) Pension Flow — `PASS`**
   - Live TTS generated question audio (`45,908` bytes WAV).
   - Live STT (`saaras:v4`) transcribed synthesized English WAV speech into `'My name is Sitaram.'` (`language_code='en-IN'`, `confidence=0.9`).
   - Completed all 6 fields (including `"I am sixty five years old"` → `65` and `"3 thousand rupees"` → `3000`) and generated PDF `boloform_pension_4b34a34b.pdf`.

*Note: Live STT was tested using real WAV audio synthesized by Sarvam TTS rather than live human microphone audio from a browser tab.*

---

## 4. Mocked / Demo Tests

- **Demo Mode (`APP_DEMO_MODE=true` or empty `SARVAM_API_KEY`):** `PASS`
  - `/api/voice/synthesize` returns offline chime WAV + `provider="demo-mock"`, `is_demo=True`, `fallback_to_text=True`.
  - `/api/voice/transcribe` with `demo_hint_transcript` returns `is_demo=True`.
  - Forced live TTS without key gracefully returns `fallback_to_text=True`; forced live STT without key returns HTTP `503`.
- **Mocked HTTP Transport (`httpx.MockTransport`):** `PASS`
  - Verified exact Sarvam endpoint URLs, `api-subscription-key` header, `401` auth error handling, `ReadTimeout` error handling, `bulbul:v4-flash` unavailable-speaker fallback, and LRU cache hits.

---

## 5. Browser Testing Results

- **Attempted Browser Automation (`browser` subagent via Chrome DevTools MCP):** `NOT TESTED`
  - **Exact Error Observed:** `Could not find DevToolsActivePort for chrome at C:\Users\SUNITHA\AppData\Local\Google\Chrome\User Data\DevToolsActivePort (ENOENT)` — desktop Chrome remote debugging was not active.
- **Physical Microphone Permission, `MediaRecorder` Capture, and Browser Audio Playback:** `NOT TESTED` (requires interactive desktop browser + physical microphone; see Section 12 for manual test steps).
- **Frontend Build & Proxy Verification:** `PASS` (`npm run build` compiled all 43 modules; `http://127.0.0.1:3000/api/*` proxied cleanly to `:8000`).

---

## 6. Language-Wise Verification Results

| Check | Telugu (`te-IN`) | Hindi (`hi-IN`) | English (`en-IN`) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| UI Labels & Navigation (`uiText.js`) | `PASS` (Code + Build) | `PASS` (Code + Build) | `PASS` (Code + Build) | Full chrome in all 3 languages |
| Assistant Questions | `PASS` | `PASS` | `PASS` | Verified in Pension & Hospital flows |
| Live Sarvam STT (`saaras:v4`) | `PASS` | `PASS` | `PASS` | Verified with live API WAV audio |
| Correct Language Detection | `PASS` | `PASS` | `PASS` | `te-IN`, `hi-IN`, `en-IN` returned |
| Field Extraction & Validation | `PASS` | `PASS` | `PASS` | Includes Telugu/Hindi/English spoken ages |
| Confirmation & Rejection | `PASS` | `PASS` | `PASS` | `అవును`/`కాదు`, `हाँ`/`नहीं`, `yes`/`no` |
| Live Sarvam TTS (`bulbul:v4-flash`) | `PASS` | `PASS` | `PASS` | Verified real WAV bytes + LRU cache |
| PDF Output | `PASS` | `PASS` | `PASS` | `NirmalaUI-0` / `SegoeUI`, 0 `?` glyphs |
| Browser Physical Mic Capture | `NOT TESTED` | `NOT TESTED` | `NOT TESTED` | Requires manual browser check |

*Planned expansion languages (`ta-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `or-IN`) are intentionally blocked (`HTTP 400`) until prompts are verified.*

---

## 7. PDF Verification Results

Inspected actual generated PDF files on disk (`backend/data/pdfs/`):
- `boloform_pension_ac5f2ad7.pdf` (Telugu): `28,653` bytes, `1` page, embedded font `AAAAAA+NirmalaUI-0`, `replacement_qmarks=0`.
- `boloform_hospital_ac041a2a.pdf` (Hindi): `29,275` bytes, `1` page, embedded font `AAAAAA+NirmalaUI-0`, `replacement_qmarks=0`, includes `[User-Reported Only; Not Verified Medical Observation]` and medical disclaimer.
- `boloform_pension_4b34a34b.pdf` (English): `23,774` bytes, `1` page, embedded font `AAAAAA+SegoeUI`, `replacement_qmarks=0`.
- All PDFs require `user_confirmed=True`, block missing or `UNCERTAIN` fields, and display bilingual labels (`Native Label (English Label)`).

---

## 8. Security and Privacy Findings

| Check | Result | Finding |
| :--- | :--- | :--- |
| API Key Exposure | `PASS` | `SARVAM_API_KEY` read only by backend `Settings`; never returned to frontend or printed in logs. |
| Empty / Invalid Audio / Size Cap | `PASS` | Empty audio triggers silence retry; non-audio returns HTTP `415`; >15 MB returns HTTP `413`. |
| Recording Timeout | `PASS` | Frontend `useVoiceAgent.js` caps recordings at `28s`; backend HTTPX timeout is `20s`. |
| Audio Retention | `PASS` | Uploaded microphone audio is processed in memory and not written to disk. |
| Session Persistence | `PASS` | SQLite persists sessions cleanly across restarts. |
| **Session Isolation & Deletion** | **`FAIL` (Prototype Gap)** | `GET /api/sessions` lists recent `session_id`s without auth, `GET /api/sessions/{id}` / `/pdf` / `/export.json` lack session auth tokens, and there is no `DELETE /api/sessions/{id}` endpoint or TTL purge for stored PII. |
| **CORS Fallback** | **`PARTIAL`** | Defaults safely to localhost origins, though `origins or ["*"]` with `allow_credentials=True` should be tightened if `CORS_ORIGINS` is ever blank in prod. |

---

## 9. Bugs Fixed During Audit

1. **Windows Telugu/Hindi PDF Font Failure (`pdf_generator.py`):** `_register_font_for_language` previously ignored `.ttc` files (`Nirmala.ttc`), causing Telugu and Hindi PDFs on Windows to fall back to `SegoeUI`/`Helvetica` without Indic glyphs. Fixed by registering `.ttc` with `subfontIndex=0`, calling `registerFontFamily(...)`, and adding bilingual field labels.
2. **Spoken Number-Word Extraction Failure (`extractor.py`):** Live `saaras:v4` returned `'बासठ'` (62 in Hindi words) instead of `'62'`, which previously failed numeric `\d+` extraction. Added `parse_spoken_number()` for Hindi, Telugu, and English spoken numbers in `_extract_age` and `_extract_income`.
3. **Prior Audit Fixes Verified Intact:** `UNCERTAIN` PDF guard, persisted `CONFIRMED` status on PDF generation, post-PDF edit invalidation, `download_pdf` path boundary check, `ReviewPage` mic error handling, and single TTS playback on page transition.

---

## 10. Remaining Limitations

1. **No Live Browser DOM / Physical Microphone Execution in This Environment:** Desktop Chrome remote debugging and physical microphone hardware were unavailable to the automated runner.
2. **No Multi-User Session Auth or PII Deletion Endpoint:** Suitable for local single-user hackathon demos, not multi-tenant public hosting.
3. **Partial Spoken Number-Word Coverage:** `parse_spoken_number()` handles 0–100 Hindi words, Telugu tens+ones (`20–99`, `100`), and English compound numbers (`0–999`), but not arbitrary multi-word regional phrasing (e.g. `"పాతిక"`, `"डेढ़ हजार"`).
4. **Docker Daemon Not Running:** `docker compose config --quiet` passed, while `docker compose up --build` could not be run in this environment.

---

## 11. Exact Commands to Run the Application (Windows PowerShell)

### Local Run (Live Sarvam Mode — `.env` Already Configured)
```powershell
# Terminal 1 — FastAPI Backend (:8000)
cd c:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — React + Vite Frontend (:3000)
cd c:\Users\SUNITHA\Downloads\BOLOFORM.ai\frontend
npm run dev
```
Open `http://localhost:3000`.

### Automated Tests
```powershell
cd c:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend
.\.venv\Scripts\pytest.exe -v

cd c:\Users\SUNITHA\Downloads\BOLOFORM.ai\frontend
npm run build
```

### Docker Run (Start Docker Desktop First)
```powershell
cd c:\Users\SUNITHA\Downloads\BOLOFORM.ai
docker compose up --build
```

---

## 12. Exact Manual Tests Still Requiring a Physical Microphone

Run these 6 quick checks manually in Chrome or Edge at `http://localhost:3000` before demoing:

1. **Mic Permission Allow & Deny:**
   - Select **తెలుగు** → **పెన్షన్ దరఖాస్తు**. Click **మాట్లాడటానికి నొక్కండి** and choose **Allow**; verify the button turns red with pulsing animation and timer increments (`1s / 28s`).
   - Test **Block** in a fresh tab/incognito window: verify the amber permission instruction banner + **Retry** button appear without crashing.
2. **Live Telugu Mic Turn:**
   - Speak `"నా పేరు లక్ష్మి దేవి"` into the microphone and click **ఆపడానికి నొక్కండి**.
   - Confirm `Processing Audio...` appears, recognized Telugu text renders, Bulbul v4 Flash speaks `"మీ పేరు లక్ష్మి దేవి అని విన్నాను. ఇది సరైనదేనా?"`, and clicking **అవును** advances to Age.
3. **Live Hindi & English Mic Turns:**
   - Speak one answer in Hindi (e.g., `"मेरी उम्र बासठ साल है"` on Hospital Registration) and one in English, verifying spoken playback and accurate extraction.
4. **Transcript Correction:**
   - Click **✏️ Edit Recognized Text**, change a character, submit, and confirm the updated value saves.
5. **PDF Visual Check:**
   - Complete all 6 fields, check confirmation, click **Generate Verified PDF**, open the downloaded PDF in Chrome/Edge, and visually inspect Telugu/Hindi glyphs, margins, and disclaimers.
6. **Mobile Responsive Check:**
   - Open Chrome DevTools (`F12`) → toggle Device Toolbar (`390×844`), and confirm no horizontal scrollbar or clipped microphone/action buttons.
