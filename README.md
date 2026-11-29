# Subashini (BoloForm)

> **Voice-first multilingual civic & service-desk AI assistant** — *Speak naturally. Complete forms independently.*

Subashini (BoloForm) helps citizens—especially elderly users, first-time smartphone users, and regional-language speakers—complete government, healthcare, banking, and custom paperwork independently using natural voice, live camera/document guidance, and instant digital form conversion.

---

## What Is Inside Subashini?

1. **Voice-First Form & Civic Assistant (13 Languages)**
   - Guides users step by step in **13 Indian languages** (`te-IN`, `hi-IN`, `en-IN`, `ta-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `or-IN`, `as-IN`, `ur-IN`).
   - Automatically switches the UI, prompts, and TTS language mid-conversation if the user starts speaking another language.
   - Cleans conversational filler words (e.g., *"My ward number is 562"* -> `562`), normalizes rural compound numbers (*"రెండు వేల ఐదు వందలు"* / *"अढ़ाई हजार"* -> `2500`), and explains confusing bureaucratic questions via **Explain-My-Field** (*"What does this mean?"*).
   - Includes **`Spell Letters (A-B-C)`** voice spelling mode, `"double"`/`"triple"`/phonetic normalization (`"S R double E D H A R"` -> `Sreedhar`, `"S. U. N. I. T. H. A."` -> `Sunitha`), spoken email formatting, and inline `"No, it is <value>"` confirmation correction.

2. **Active Service & Grievance Desk**
   - **Voice Service Discovery:** Speak any service request from the home screen; matching presets launch directly, while unlisted service needs route cleanly to the **Customer Grievance & Service Complaint Desk**.
   - **Guided Workflows:** Bank Account Opening Desk (Savings / Jan Dhan), Service / Hospital Appointment Booking Assistant, and Customer Grievance & Service Complaint Desk, alongside civic Pension & Hospital OPD forms.

3. **Universal Blank Form Digitizer & Live Camera OCR**
   - **Any Blank Form -> Editable Digital Form:** Upload a blank image (`PNG`/`JPG`/`WebP`), PDF (1–5 pages), or Word document (`.docx`). Subashini extracts fields (`POST /api/forms/analyze`), lets you fill and edit values in the **Editable Form** tab, and renders a clean **Converted Digital Form PDF** preview (`GET /api/sessions/{session_id}/preview.pdf`).
   - **Live Camera / Supporting Document OCR:** Capture or upload supporting IDs/certificates; Subashini highlights where values sit on the document with a 2D visual guide and requires explicit confirmation before filling fields.

4. **Privacy, Safety & Interoperability**
   - **Sensitive Credential Guardrail:** Allows civic IDs (including Aadhaar) for form filling while blocking and discarding high-risk financial secrets (**Debit/ATM/UPI PINs, CVVs, OTPs, passwords**) across uploads, OCR scans, and voice/text turns.
   - **Consent-Based Assisted Mode:** Explicit permission logging when a family member or kiosk volunteer assists a citizen.
   - **Zero-Persistence Option & Auto-Purge:** Per-session bearer authentication, automatic cleanup after `SESSION_RETENTION_HOURS` (`24h`), and instant **Delete My Form** erasure (`DELETE /api/sessions/{session_id}`).
   - **Structured Export:** Download verified PDF, JSON (`export.json`), or `subashini.interop.v1` + `fhir_intake_draft` payload (`interop-payload`).

---

## Hackathon Testers: API Keys & Setup

> **Security & Zero-Key Note:** Real API keys are excluded from this public repository (and `.env` is ignored via `.gitignore`).
> - **Instant Demo Mode (Zero Keys / No `.env` Needed):** Clone the repo and run `docker compose up --build -d` directly. Without API keys, Subashini automatically runs in **Demo Mode** across all 13 languages with one-tap demo voice samples, browser Web Speech fallback, `.docx` / form digitization, Document OCR demo flow, and ReportLab PDF export.
> - **Live Cloud Mode (Optional):** Copy `.env.example` to `.env` and add `SARVAM_API_KEY` (and optional `WISPR_API_KEY` / `WISPR_CLIENT_TOKEN`).

### Optional Step 1: Create `.env` (Only Needed for Live Cloud APIs)

```bash
cp .env.example .env
```

Add the required key(s) in `.env`:

```env
# Required for live Sarvam STT (saaras:v4), TTS (bulbul:v4-flash), and Document AI
SARVAM_API_KEY=your_sarvam_api_key_here

# Optional: Wispr Flow STT adapter (set VOICE_STT_PROVIDER=wispr or auto)
VOICE_STT_PROVIDER=auto
WISPR_API_KEY=
WISPR_CLIENT_TOKEN=
WISPR_TRANSPORT=auto

# Set true to force offline Demo Mode even when keys are configured
APP_DEMO_MODE=false
```

---

## Quick Start with Docker

```bash
# 1. Build and start backend + frontend
docker compose up --build -d

# 2. Check container health & active voice providers
docker compose ps
curl http://localhost:3000/api/health

# 3. Run the automated backend test suite (130 tests)
docker compose exec -T backend pytest -q
```

Open **http://localhost:3000** in your browser.

### Useful Docker Commands

```bash
docker compose logs -f             # Stream logs (backend + frontend)
docker compose logs -f backend     # Backend logs only
docker compose down                # Stop containers (keeps database/PDF volume)
docker compose down -v             # Stop containers and wipe stored session volume
```

---

## Complete Environment Variables Reference

### 1. API Keys & Runtime Mode

| Variable | Required? | Default | Purpose |
| --- | --- | --- | --- |
| `SARVAM_API_KEY` | **Recommended** | `""` | Sarvam AI API subscription key for `saaras:v4` STT, `bulbul:v4-flash` TTS (11 languages; `as-IN`/`ur-IN` fall back to browser TTS), and Document AI form/OCR parsing. |
| `WISPR_API_KEY` | Optional | `""` | API key for Wispr Flow REST/WebSocket STT adapter (`backend/app/voice/wispr.py`). |
| `WISPR_CLIENT_TOKEN` | Optional | `""` | Alternative short-lived client bearer token for Wispr Flow STT when `WISPR_API_KEY` is unset. |
| `APP_DEMO_MODE` | Optional | `false` | Forces offline demo/mock voice & OCR adapters when `true`. |
| `APP_ENV` | Optional | `development` | Application environment (`development`, `production`). |
| `APP_NAME` | Optional | `BoloForm API` | FastAPI OpenAPI title. |

### 2. Voice Provider Routing (Sarvam & Wispr)

| Variable | Default | Purpose |
| --- | --- | --- |
| `VOICE_STT_PROVIDER` | `auto` | STT router (`auto`, `sarvam`, `wispr`, or `mock`). |
| `SARVAM_STT_MODEL` | `saaras:v4` | Sarvam speech-to-text model. |
| `SARVAM_STT_MODE` | `transcribe` | Default Sarvam STT mode (`transcribe`, `codemix`, `verbatim`). |
| `SARVAM_STT_URL` | `https://api.sarvam.ai/speech-to-text` | Sarvam STT REST endpoint. |
| `SARVAM_TTS_MODEL` | `bulbul:v4-flash` | Sarvam text-to-speech model. |
| `SARVAM_TTS_SPEAKER` | `""` | Optional Sarvam TTS voice speaker override. |
| `SARVAM_TTS_URL` | `https://api.sarvam.ai/text-to-speech` | Sarvam TTS REST endpoint. |
| `SARVAM_TIMEOUT_SECONDS` | `20` | Timeout (seconds) for Sarvam STT/TTS calls. |
| `WISPR_API_URL` | `https://platform-api.wisprflow.ai/api/v1/dash/api` | Wispr Flow REST transcription endpoint. |
| `WISPR_WS_URL` | `wss://platform-api.wisprflow.ai/api/v1/dash/ws` | Wispr Flow WebSocket transcription endpoint. |
| `WISPR_TRANSPORT` | `auto` | Wispr transport preference (`auto`, `websocket`, or `rest`). |

### 3. Document AI, Security Limits & Retention

| Variable | Default | Purpose |
| --- | --- | --- |
| `SARVAM_DOC_AI_URL` | `""` | Optional custom base URL for Sarvam Document AI jobs. |
| `SARVAM_DOC_AI_TIMEOUT_SECONDS` | `25.0` | Timeout (seconds) for Document AI jobs. |
| `MAX_DOCUMENT_BYTES` | `10485760` (10 MB) | Max uploaded form/document size. |
| `MAX_MULTIPART_REQUEST_BYTES` | `11534336` (11 MB) | Max HTTP multipart body size enforced by backend middleware. |
| `MAX_PDF_PAGES` | `5` | Max PDF pages accepted for analysis/OCR. |
| `MAX_IMAGE_PIXELS` | `25000000` | Max pixel count for uploaded images (decompression-bomb guard). |
| `MAX_IMAGE_DIMENSION` | `10000` | Max image width/height in pixels. |
| `OCR_CANDIDATE_TTL_MINUTES` | `30.0` | Expiration window (minutes) for unconfirmed OCR scan candidates. |
| `SESSION_RETENTION_HOURS` | `24` | Auto-purge lifetime (hours) for inactive sessions and PDFs. |

### 4. Storage, CORS & Frontend

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_PATH` | `./data/boloform.db` | SQLite database path (`/app/data/boloform.db` in Docker). |
| `PDF_OUTPUT_DIR` | `./data/pdfs` | Generated PDF storage path (`/app/data/pdfs` in Docker). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173` | Allowed frontend origins for CORS. |
| `VITE_BACKEND_URL` | `http://localhost:8000` | Backend API base URL for Vite dev builds. |

---

## Project Structure

```text
BOLOFORM.ai/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI routes & middleware
│   │   ├── config.py                # Settings & 13-language LANGUAGE_REGISTRY
│   │   ├── models.py                # Pydantic schemas & form/session models
│   │   ├── database.py              # SQLite persistence & retention purge
│   │   ├── security_guard.py        # Credential guardrail (PIN/CVV/OTP/password)
│   │   ├── conversation/engine.py   # Turn state machine, confirmations & Explain-My-Field
│   │   ├── documents/               # Blank form analyzer, OCR providers, mapper & validators
│   │   ├── forms/                   # Form presets, extractors, 13 locales & ReportLab PDF
│   │   ├── services/                # Voice service discovery & guided service-desk presets
│   │   └── voice/                   # Sarvam, Wispr Flow & mock STT/TTS adapters
│   └── tests/                       # 12 pytest modules (130 tests)
├── frontend/
│   └── src/
│       ├── pages/                   # HomePage, LanguagePage, FormSelectPage, AssistantPage, ReviewPage
│       ├── components/              # CivicAvatar, DocumentScanner, PdfPreviewPanel, FieldRow, etc.
│       ├── hooks/                   # useVoiceAgent.js, useSession.js
│       └── i18n/                    # 13-language UI text & quick phrases
├── docs/                            # Architecture, Wispr submission guide & research notes
├── .env.example                     # Safe environment template
├── .gitignore                       # Excludes .env, SQLite DBs, generated PDFs & build artifacts
└── docker-compose.yml               # Multi-container stack (frontend :3000, backend :8000)
```
