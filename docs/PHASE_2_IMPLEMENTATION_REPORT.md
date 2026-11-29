# BoloForm 2.0 — Phase 2 Implementation Report: Natural-Language Service Discovery

**Date:** 2026-11-28  
**Phase:** BoloForm 2.0 Phase 2 (Natural-Language Service Discovery & Conversational Home UX)  
**Exit Criteria Verdict:** **PASSED**

---

## 1. Files Inspected

- **Planning & Phase 1 Reference Docs:**
  - [docs/BOLOFORM_2_PRODUCT_VISION.md](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/docs/BOLOFORM_2_PRODUCT_VISION.md)
  - [docs/BOLOFORM_2_TECHNICAL_ARCHITECTURE.md](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/docs/BOLOFORM_2_TECHNICAL_ARCHITECTURE.md)
  - [docs/BOLOFORM_2_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/docs/BOLOFORM_2_IMPLEMENTATION_ROADMAP.md)
  - [docs/PHASE_1_IMPLEMENTATION_REPORT.md](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/docs/PHASE_1_IMPLEMENTATION_REPORT.md)
- **Backend Architecture:**
  - [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py)
  - [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py)
  - [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py)
  - [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py)
  - [backend/app/forms/definitions.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/definitions.py)
  - [backend/app/forms/extractor.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/extractor.py)
  - [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py)
  - [backend/app/voice/sarvam.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/sarvam.py)
  - [backend/app/voice/mock_provider.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/mock_provider.py)
  - [backend/app/voice/registry.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/registry.py)
  - [backend/tests/test_session_security.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_session_security.py)
  - [.env.example](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/.env.example)
- **Frontend Architecture:**
  - [frontend/src/App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx)
  - [frontend/src/api/client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js)
  - [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js)
  - [frontend/src/hooks/useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js)
  - [frontend/src/i18n/uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js)
  - [frontend/src/components/Header.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/components/Header.jsx)
  - [frontend/src/components/VoiceIndicator.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/components/VoiceIndicator.jsx)
  - [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx)
  - [frontend/src/pages/FormSelectPage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/FormSelectPage.jsx)
  - [frontend/src/pages/AssistantPage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/AssistantPage.jsx)

---

## 2. Files Created and Modified

| File | Action | Purpose |
| :--- | :--- | :--- |
| [backend/app/services/__init__.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/services/__init__.py) | Created | Package marker for BoloForm 2.0 application services. |
| [backend/app/services/discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/services/discovery.py) | Created | `ServiceClassifierInterface`, `DeterministicServiceClassifier`, `ServiceDiscoveryEngine`, and Demo Mode `DISCOVERY_EXAMPLES`. |
| [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py) | Modified | Added `ServiceDiscoverRequest`, `SuggestedService`, and `ServiceDiscoverResponse`. |
| [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py) | Modified | Registered `POST /api/services/discover` and `GET /api/services/examples` with 7-gate language enforcement and optional `session_id` Bearer verification. |
| [frontend/src/api/client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js) | Modified | Added `api.discoverService()` and `api.getDiscoveryExamples()`. |
| [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js) | Modified | Added `discoverService()` and `confirmDiscoveredService()` (session is created only upon confirmation). |
| [frontend/src/i18n/uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js) | Modified | Added localized `homeDiscovery` copy for `te-IN`, `hi-IN`, and `en-IN`. |
| [frontend/src/App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx) | Modified | Connected `HomePage` to language selection, voice discovery, and confirmed form session start. |
| [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx) | Modified | Redesigned into a conversational voice-first home screen reusing `useVoiceAgent` and `VoiceIndicator`, preserving form cards, manual menu fallback, and Resume/Delete session controls. |
| [backend/tests/test_service_discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_service_discovery.py) | Created | Added 25 parametrized/unit integration tests covering multilingual discovery, fallback safety, Demo Mode, confirmation gating, and Bearer authentication. |

---

## 3. API Request / Response Examples

### A. `POST /api/services/discover` — Matched Service (Telugu Pension)

**Request:**
```json
{
  "language_code": "te-IN",
  "transcript": "నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి."
}
```

**Response (`200 OK`):**
```json
{
  "detected_service": "pension",
  "confidence": 0.95,
  "assistant_message": "మీకు పెన్షన్ దరఖాస్తు సహాయం కావాలని అర్థమైంది. మీరు పెన్షన్ దరఖాస్తు ఫారం ప్రారంభించాలనుకుంటున్నారా?",
  "requires_confirmation": true,
  "supported": true,
  "status": "matched",
  "language_code": "te-IN",
  "is_demo": true,
  "classification_source": "demo_deterministic",
  "preserved_transcript": "నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి.",
  "available_services": [
    {
      "service_id": "pension",
      "title": "పెన్షన్ దరఖాస్తు",
      "description": "వృద్ధాప్య, వితంతు మరియు దివ్యాంగ పెన్షన్ దరఖాస్తు సహాయం."
    },
    {
      "service_id": "hospital",
      "title": "ఆసుపత్రి OPD రిజిస్ట్రేషన్",
      "description": "ఆసుపత్రి OPD రోగి నమోదు మరియు లక్షణాల వివరాల ఫారం."
    }
  ]
}
```

### B. `POST /api/services/discover` — Unsupported Service (English)

**Request:**
```json
{
  "language_code": "en-IN",
  "transcript": "I want to apply for a driving license."
}
```

**Response (`200 OK`):**
```json
{
  "detected_service": null,
  "confidence": 0.0,
  "assistant_message": "Sorry, that service is not supported in BoloForm yet. Currently I can only help with Pension Application and Hospital OPD Registration.",
  "requires_confirmation": false,
  "supported": false,
  "status": "unsupported",
  "language_code": "en-IN",
  "is_demo": true,
  "classification_source": "demo_deterministic",
  "preserved_transcript": "I want to apply for a driving license.",
  "available_services": [
    { "service_id": "pension", "title": "Pension Application", "description": "..." },
    { "service_id": "hospital", "title": "Hospital OPD Registration", "description": "..." }
  ]
}
```

### C. `POST /api/services/discover` — Unverified Language Blocked (`ta-IN`)

**Response (`400 Bad Request`):**
```json
{
  "detail": {
    "error": "unsupported_language",
    "message": "Language 'ta-IN' is not yet verified for service discovery.",
    "available_languages": [
      { "code": "te-IN", "name": "Telugu", "native_name": "తెలుగు" },
      { "code": "hi-IN", "name": "Hindi", "native_name": "हिन्दी" },
      { "code": "en-IN", "name": "English", "native_name": "English" }
    ]
  }
}
```

---

## 4. Supported Intent Patterns & Decision Logic

### Decision Pipeline (`ServiceDiscoveryEngine.discover`)
1. **Language Gate Check:** Enforces the Phase 1 7-gate check via `is_language_fully_supported(payload.language_code)` (`te-IN`, `hi-IN`, `en-IN` active; all others rejected with HTTP `400`).
2. **Empty Guard:** Empty or punctuation-only transcripts return `status="empty"`, `detected_service=None`, `supported=False`, `requires_confirmation=False`.
3. **Deterministic Multilingual Matching (`DeterministicServiceClassifier`):**
   - Evaluates phrase lists across Telugu, Hindi, and English (allowing code-mixed input regardless of selected UI language):
     - **Pension (`pension`):** `pension`, `old age pension`, `widow pension`, `పెన్షన్`, `పెంషన్`, `పింఛను`, `పింఛన్`, `వృద్ధాప్య పెన్షన్`, `पेंशन`, `पेंसन`, `वृद्धावस्था पेंशन`, `बुढ़ापा पेंशन`, `विधवा पेंशन`, etc.
     - **Hospital (`hospital`):**
       - Direct (`confidence=0.95`): `hospital`, `hospital registration`, `patient registration`, `opd`, `హాస్పిటల్`, `ఆసుపత్రి`, `ఆస్పత్రి`, `ఓపీడీ`, `ఆసుపత్రిలో నమోదు`, `अस्पताल`, `हॉस्पिटल`, `दवाखाना`, `अस्पताल में पंजीकरण`, `अस्पताल में रजिस्ट्रेशन`, etc.
       - Indirect (`confidence=0.88`): `doctor`, `clinic`, `fever`, `checkup`, `వైద్యుడిని`, `వైద్యుడు`, `డాక్టర్`, `జ్వరం`, `డాక్టర్`, `डॉक्टर`, `इलाज`, `बुखार`, `पर्ची`, etc.
     - **Unsupported guard:** Requests mentioning unsupported services (`driving license`, `passport`, `ration card`, `aadhaar`, `pan card`, `passbook`, `loan`, `డ్రైవింగ్ లైసెన్స్`, `రేషన్ కార్డు`, `పాస్‌పోర్ట్`, `ड्राइविंग लाइसेंस`, `राशन कार्ड`, `पासपोर्ट`, etc.) return `status="unsupported"`, `supported=False`, listing only verified services without inventing eligibility, benefit amounts, or government approval.
4. **Ambiguity Guard:** If both `pension` and `hospital` keywords appear in one utterance (e.g., `"పెన్షన్ లేదా ఆసుపత్రి ఫారం కావాలి."`), or if generic help/form words appear without a target service (`"I need help"`, `"मुझे सहायता चाहिए।"`), `ServiceDiscoveryEngine` returns `status="ambiguous"` with a localized clarification question instead of guessing.
5. **Optional AI Classifier Boundary:** `ServiceClassifierInterface` defines the optional adapter hook. Because `Settings` (`config.py`) and `.env.example` only configure `saaras:v4` (STT) and `bulbul:v4-flash` (TTS) with no live chat completion model/endpoint configured, `ServiceDiscoveryEngine` runs purely deterministically in both Demo (`classification_source="demo_deterministic"`) and Live Voice (`classification_source="deterministic"`) configurations without adding any external dependency.

---

## 5. Frontend UI Changes & Interaction Flow (`HomePage.jsx`)

1. **Language Quick Switcher:** Lets the citizen select **తెలుగు (Telugu)**, **हिन्दी (Hindi)**, or **English** directly on Home (populated dynamically from active 7-gate languages).
2. **Speak What You Need (`VoiceIndicator` + Push-to-Talk Mic):** Reuses `useVoiceAgent` (`MediaRecorder` → `/api/voice/transcribe` in `live_sarvam` mode; Web `SpeechRecognition` fallback + Demo chips + text input in Demo Mode) with visible `idle` / `listening` (elapsed timer) / `processing` / `speaking` states and `48px–84px` touch targets.
3. **Transcript Display & Edit:** Displays `lastRecognized` with an **Edit Transcript** toggle and text fallback input.
4. **Spoken Response via Existing TTS:** Automatically plays the discovery `assistant_message` through `voiceAgent.speakText(...)` (Sarvam `bulbul:v4-flash` with LRU cache in live mode, or chime + Web SpeechSynthesis in Demo Mode) alongside a **Listen Again** button.
5. **Explicit Confirmation Before Session Creation:** Matched services show a green Confirmation Card with **Yes, Start This Form →** (`onConfirmDiscoveredService` → `POST /api/sessions` → navigates to `AssistantPage`) and **No, Choose Another** (rejects without creating any session), plus voice `"Yes"` / `"No"` shortcut recognition when awaiting confirmation.
6. **Preserved Navigation & Session Privacy Controls:** Retains direct service cards for Pension & Hospital OPD, the **Open Language & Form Menu →** button (`LanguagePage` → `FormSelectPage`), and the **Resume Your Current Form** / **Delete My Form** controls.

---

## 6. Security & Privacy Considerations

- **Zero Pre-Confirmation Session Creation:** `POST /api/services/discover` is stateless and never writes a row to SQLite or stores discovery transcripts.
- **No Sensitive Pre-Collection:** Service discovery never collects Aadhaar numbers, bank account numbers, or personal identity attributes.
- **Authentication Enforcement:**
  - When `session_id` is passed to `POST /api/services/discover`, `require_session_access` strictly verifies the constant-time hashed `Authorization: Bearer <token>` (`401` on missing/invalid/cross-session/expired tokens).
  - All `/api/sessions/{session_id}*` endpoints remain Bearer-protected and covered by `test_session_security.py`.
- **No Frontend Key Exposure & Strict CORS:** `SARVAM_API_KEY` remains strictly backend-only; CORS origin checks and non-wildcard validation in `config.py` / `main.py` are unchanged.

---

## 7. Automated Test Results & Frontend Production Build

### Backend Test Suite (`pytest -v` — 58 Passed, 0 Failed)
Ran after final code edits (`.\.venv\Scripts\pytest.exe -v`):
- **33 existing tests** (Phase 0 security/voice/forms/PDF/sessions + Phase 1 reliability/extraction/intents/7-gate registry): **All 33 PASSED**
- **25 new discovery test cases** in [backend/tests/test_service_discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_service_discovery.py): **All 25 PASSED**
  - Telugu, Hindi, English pension discovery (5 parametrized cases)
  - Telugu, Hindi, English hospital discovery (7 parametrized cases)
  - Unsupported requests non-hallucination guard (4 parametrized cases)
  - Empty & ambiguous requests clarification guard (5 parametrized cases)
  - Unavailable language blocking via 7-gate registry (`ta-IN`, `kn-IN`, `ml-IN`)
  - Explicit confirmation before session creation & citizen rejection behavior
  - Demo Mode offline classification & optional `ServiceClassifierInterface` boundary
  - Discovery `session_id` Bearer authentication enforcement
- **Summary:** `58 passed, 1 warning in 4.19s` (existing `starlette.testclient` `anyio.abc.BlockingPortal` deprecation warning).

### Frontend Production Build (`npm run build`)
Ran after final frontend edits:
```text
✓ 43 modules transformed.
dist/index.html                   0.49 kB │ gzip:  0.33 kB
dist/assets/index-BDQOvtlm.css   23.97 kB │ gzip:  4.76 kB
dist/assets/index-BWceuUsI.js   213.22 kB │ gzip: 66.28 kB
✓ built in 1.18s
```

---

## 8. Known Limitations & Unverified Functionality

1. **Live Browser & Physical Microphone Roundtrip Not Executed in Phase 2:** Backend tests ran via `TestClient` and frontend compiled via `vite build`; live browser microphone recording/TTS playback and real Sarvam API calls with a paid `SARVAM_API_KEY` were not executed in this turn.
2. **Deterministic Classifier Scope:** Highly idiomatic phrasing containing zero known keywords or unsupported keywords falls back to `"ambiguous"` clarification rather than invoking an unconfigured LLM endpoint.
3. **Phase 3 Not Started:** Document scanning, camera capture, and OCR remain deferred to Phase 3 per instructions.

---

## 9. Manual Browser Testing Instructions

1. Start backend in Demo Mode (from `backend/`):
   ```powershell
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
2. Start frontend dev server (from `frontend/`):
   ```powershell
   npm run dev
   ```
3. Open `http://localhost:5173` in Chrome/Edge:
   - Switch between **తెలుగు**, **हिन्दी**, and **English** on the Home screen and verify headings/prompts localize cleanly.
   - Click a Demo Mode example chip (e.g., `"నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి."` or `"मुझे अस्पताल में पंजीकरण कराना है।"`) or type a custom request (including unsupported phrases like `"driving license"`).
   - Verify the TTS/chime response plays or displays clearly, check **Edit Transcript**, click **No, Choose Another** to confirm no session starts, and click **Yes, Start This Form →** to verify immediate transition into `AssistantPage` with the first form question spoken aloud.
   - Check mobile responsiveness (`390×844` viewport) and keyboard `Tab`/`Enter` focus order, plus **Resume Form →** and **Delete My Form** after starting a session.
