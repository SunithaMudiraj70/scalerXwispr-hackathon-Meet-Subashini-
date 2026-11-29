# BoloForm 2.0 — Technical Architecture Assessment

This architecture assessment is grounded directly in the existing BoloForm v1.0 codebase (`backend/app/` and `frontend/src/`). Every proposed 2.0 capability extends existing interfaces without replacing working components or introducing unnecessary AI providers or agent frameworks.

---

## 1. Existing Architecture Inventory (Verified Baseline)

| Layer | Existing Files & Key Symbols | Current Behavior |
| :--- | :--- | :--- |
| **Config & Language Registry** | [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py) (`LanguageCapability`, `LANGUAGE_REGISTRY`, `Settings`) | Tracks `stt_supported`, `tts_supported`, `prompts_ready`, `verified`, `supports_code_mix`, `status`. Enforces `SESSION_RETENTION_HOURS` & strict `CORS_ORIGINS`. |
| **Models & State** | [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py) (`ConversationState`, `FieldStatus`, `FieldData`, `SessionResponse`) | Tracks `value`, `raw_transcript`, `confidence`, `status` (`empty`, `pending`, `needs_confirmation`, `confirmed`, `uncertain`), `error_message`, `warning_message`. |
| **Conversation Engine** | [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py) (`ConversationEngine`) | Deterministic state machine; handles silence, `<0.55` low confidence, `yes`/`no`/`skip`, `target_field` jumps, and `update_field_manually`. |
| **Extraction & Forms** | [backend/app/forms/extractor.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/extractor.py) (`AIExtractorInterface`, `DeterministicExtractor`, `ExtractionResult`, `parse_spoken_number`, `detect_intent`); [definitions.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/definitions.py) | Regex/prefix deterministic extraction, Telugu/Devanagari/English digit & spoken-age parsing, `AIExtractorInterface` hook already defined. |
| **Voice Providers** | [backend/app/voice/base.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/base.py), [sarvam.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/sarvam.py), [mock_provider.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/mock_provider.py), [registry.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/registry.py) | Pipecat-compatible `AudioInput`/`TranscriptionResult`/`SynthesisResult`; `SarvamSTTProvider` (`saaras:v4`), `SarvamTTSProvider` (`bulbul:v4-flash` + LRU cache), `MockVoice*`. |
| **Persistence & Security** | [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py) (`SessionRepository`), [main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py) | SQLite with `access_token_hash` (SHA-256 + `compare_digest`), capped `expires_at` purge, `pdf_files_json` cleanup, `DELETE /api/sessions/{id}`. |
| **Frontend** | [client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js), [useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js), [useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js), [uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js), `pages/*` | `sessionStorage` Bearer auth, push-to-talk `MediaRecorder` (`28s` cap), client TTS cache, localized Telugu/Hindi/English chrome. |

---

## 2. Capability-by-Capability Technical Design

### Capability 1: Reliable Conversational Field Extraction

**Current Gap:** `DeterministicExtractor` (`extractor.py:170-361`) uses simple prefix stripping (`_NAME_PREFIXES`, `_DISTRICT_PREFIXES`, `_ADDRESS_PREFIXES`) and does not yet extract `mandal`, `date`, or `account_number`, nor separate validation outcome cleanly from `ExtractionResult` into an explicit pipeline stage. Conversational filler in the middle/end of utterances (e.g., *"నా పేరు లక్ష్మి దేవి అని రాయండి సార్"*) can leak into `value`.

**Proposed Pipeline Architecture:**
```text
raw_transcript (from STT)
  → 1. Filler & Honorific Normalizer (strip trailing "అండి", "సార్", "जी", "please write", etc.)
  → 2. DeterministicExtractor (typed rules: name, age, date, phone, income, account_number, mandal, district, address)
  → 3. Optional SarvamLLMExtractor (implements existing AIExtractorInterface using Sarvam Chat `sarvam-30b` ONLY when deterministic confidence < threshold AND live key enabled)
  → 4. FieldValidator (independent schema/range/checksum validation; never invents missing values)
  → 5. Structured FieldEnvelope (persisted in FieldData)
```

- **Separated Data Contract (`FieldData` in `models.py`):** Already holds `raw_transcript`, `value`, `confidence`, `status`, `error_message`, `warning_message`. Extend with `validation_passed: bool`, `extraction_source: Literal["deterministic", "sarvam_llm", "ocr", "manual"]`, and `filler_stripped_text: str | None`.
- **New Field Extractors in `DeterministicExtractor`:**
  - `mandal`: strips Telugu/Hindi/English mandal/tehsil/taluka prefixes/suffixes (`మండలం`, `मंडल`, `तेहसील`, `mandal`).
  - `date`: parses `DD/MM/YYYY`, `DD-MM-YYYY`, and localized month names (`జనవరి`..`డిసెంబర్`, `जनवरी`..`दिसंबर`) into ISO `YYYY-MM-DD`; rejects impossible dates (e.g., `31/02/1960`).
  - `account_number`: extracts 9–18 digits after stripping spaces/dashes and rejects non-numeric filler; masks all but last 4 digits in logs/UI previews when needed.
- **Files:**
  - *Reuse:* `backend/app/forms/extractor.py` (`AIExtractorInterface`, `DeterministicExtractor`, `normalize_digits`, `parse_spoken_number`), `backend/app/models.py` (`FieldData`).
  - *Modify:* `backend/app/forms/extractor.py` (filler cleaner, `mandal`/`date`/`account_number`, `FieldValidator`), `backend/app/models.py` (optional metadata fields), `backend/app/forms/definitions.py` (optional `mandal`/`date`/`account_number` fields where needed).
  - *New:* `backend/app/forms/sarvam_llm_extractor.py` (optional `AIExtractorInterface` implementation using `https://api.sarvam.ai/v1/chat/completions` with `sarvam-30b` and strict JSON schema output; disabled in Demo Mode).
- **Backend/API Changes:** None breaking; `SessionResponse.fields[name]` transparently includes `validation_passed` and `extraction_source`.
- **Frontend Changes:** Display `FieldRow` validation error vs. confidence warning cleanly; keep `raw_transcript` visible alongside `value`.
- **Testing Strategy:** Unit tests with adversarial filler utterances in `te-IN`, `hi-IN`, `en-IN`; mock `sarvam-30b` JSON responses via `httpx.MockTransport`; verify missing fields return `success=False` and never fabricate values.
- **Privacy/Security:** Never send other fields' PII when extracting a single field via optional LLM; disable LLM extraction in Demo Mode; never log `raw_transcript` or `account_number`.
- **Complexity:** Medium. **Risks/Dependencies:** LLM latency or JSON drift (mitigated by deterministic-first execution + strict Pydantic parsing + falling back to `ASK_QUESTION`).

---

### Capability 2: Voice-Based Confirmation & Navigation Commands

**Current Gap:** `detect_intent()` (`extractor.py:165`) returns only `empty | skip | no | yes | answer`. Users cannot say **"Repeat"**, **"Correct"**, or **"Change age"** by voice during `CONFIRM` or `ASK_QUESTION`.

**Proposed Design:**
- Expand `detect_intent(transcript, language_code)` → `IntentMatch(intent: Literal["yes", "no", "repeat", "correct", "change_field", "skip", "answer", "empty"], target_field: str | None)`:
  - **Repeat (`repeat`):** `"repeat"`, `"say again"`, `"మళ్ళీ చెప్పండి"`, `"మళ్ళీ అడగండి"`, `"फिर से बोलो"`, `"दोबारा बताओ"` → `ConversationEngine` re-emits the current question/confirmation prompt without clearing data or advancing.
  - **Correct / Change (`correct` / `change_field`):**
    - `"correct"` / `"change"` / `"మార్చండి"` / `"बदलो"` during `CONFIRM` → behaves like `no` (clears pending confirmation and re-asks current field).
    - `"change <field>"` / `"పేరు మార్చండి"` / `"उम्र बदलो"` → resolves `<field>` using localized field aliases (`age`/`వయస్సు`/`उम्र`, `full_name`/`పేరు`/`नाम`, etc.) and jumps `current_field` to that field without restarting!
- **Push-to-Talk Preservation:** Frontend keeps `AssistantPage.jsx`'s explicit tap-to-speak / tap-to-stop `MediaRecorder` flow (`useVoiceAgent.js`). Touch `✓` / `✕` / `🔊 Repeat` buttons remain first-class equivalents.
- **Files:**
  - *Reuse:* `backend/app/forms/extractor.py` (`detect_intent`), `backend/app/conversation/engine.py` (`process_turn`), `frontend/src/pages/AssistantPage.jsx`.
  - *Modify:* `backend/app/forms/extractor.py` (expanded multilingual intent/field-alias matcher), `backend/app/conversation/engine.py` (`repeat` and `change_field` state transitions), `frontend/src/i18n/uiText.js` (hint text for spoken commands).
  - *New:* None required.
- **Backend/API & Frontend Changes:** `POST /api/sessions/{id}/turn` handles new intents automatically using existing request/response schemas; `AssistantPage.jsx` shows a small localized voice-command hint (*"Say Yes, No, Repeat, or Change"*).
- **Testing Strategy:** Parametrized `pytest` across Telugu, Hindi, and English utterances for `repeat`, `correct`, `change age` during `CONFIRM` and `ASK_QUESTION`; verify state preservation.
- **Privacy/Security:** Zero new storage; operates strictly inside authorized Bearer session.
- **Complexity:** Low. **Risks/Dependencies:** Ambiguous short utterances (e.g., `"change address to Gandhi Nagar"` vs `"change address"`) handled by routing to `target_field` extraction when a value follows the field alias.

---

### Capability 3: Natural-Language Service Discovery

**Current Gap:** `HomePage.jsx` routes strictly to `LanguagePage` → `FormSelectPage`. Citizens cannot describe their need in natural language first.

**Proposed Design:**
- Add a stateless/session-optional discovery endpoint `POST /api/services/discover` accepting `{ transcript: str, language_code: str }` (or audio upload reusing `VoiceSTTProvider`).
- **Two-Tier Matcher (Zero Unnecessary Frameworks):**
  1. **Deterministic Keyword/Phrase Registry:** Maps verified keywords in Telugu, Hindi, and English (`పెన్షన్`/`పెంషన్`/`pension`/`पेंशन` → `pension`; `ఆసుపత్రి`/`హాస్పిటల్`/`జ్వరం`/`hospital`/`अस्पताल`/`दवाखाना` → `hospital`; `పాస్‌బుక్`/`డాక్యుమెంట్`/`passbook`/`document`/`पासबुक` → `document_help`).
  2. **Optional Sarvam Chat Classifier (`sarvam-30b`):** Invoked only when deterministic confidence is ambiguous and live `SARVAM_API_KEY` is configured, constrained strictly to the enum `["pension", "hospital", "document_help", "unsupported"]`.
- **Unsupported Request Guardrail:** If intent maps to `unsupported`, returns `{ service_id: null, supported: false, assistant_message: "...", available_services: [...] }` — **never** invents schemes, forms, or eligibility criteria.
- **Files:**
  - *Reuse:* `backend/app/forms/definitions.py` (`FORM_DEFINITIONS`), `backend/app/voice/registry.py`, `frontend/src/pages/HomePage.jsx`.
  - *Modify:* `backend/app/main.py` (add `POST /api/services/discover`), `frontend/src/api/client.js`, `frontend/src/pages/HomePage.jsx` (optional *"Speak What You Need"* mic bar alongside existing *"Start Filling a Form →"* button).
  - *New:* `backend/app/services/discovery.py` (`ServiceDiscoveryEngine`), `backend/tests/test_service_discovery.py`.
- **Backend/API & Frontend Changes:** New `/api/services/discover` route returns suggested `form_type` + localized confirmation prompt; `HomePage.jsx` confirms with the citizen before creating an authenticated session via existing `POST /api/sessions`.
- **Testing Strategy:** Unit tests for Telugu/Hindi/English pension, hospital, document-help, and out-of-scope queries (`"tax filing"`, `"passport"`) ensuring `supported=False` and no hallucinated services; Demo Mode test without API key.
- **Privacy/Security:** Discovery runs *before* PII collection; transcripts sent to discovery are not persisted to SQLite.
- **Complexity:** Low–Medium. **Risks/Dependencies:** Misclassification between Pension and Bank Passbook OCR (mitigated by asking explicit confirmation before entering either workflow).

---

### Capability 4: Document Scanning & OCR (Sample Passbooks vs. Aadhaar Compliance)

**Proposed Workflow:**
```text
Camera Consent Prompt (plain language)
  → Browser getUserMedia({ video: { facingMode: "environment" } }) + Alignment Frame
  → Capture JPEG/PNG Blob → POST /api/documents/scan (Authorization: Bearer <session_token>)
  → DocumentOCRProvider (Sarvam Document AI `/doc-ai/v1/job/parse` + `/extract` OR Demo Mock)
  → Return { fields: [{ field_name, value, bbox: [x,y,w,h], confidence }], raw_image_discarded: true }
  → Frontend draws bounding-box highlights over local preview + reads each field aloud via TTS
  → User confirms/edits each field → populates Session fields → revokes local image Blob
```

- **Priority Documents (Phase 1):** Sample **bank passbooks** (account holder name, account number, IFSC, branch address) and non-sensitive sample **utility bills** (address/district).
- **Raw Image Lifecycle:** Backend receives upload in memory (max `10 MB`), runs OCR, **never writes raw images to disk** (or uses an ephemeral `tempfile` deleted in a `finally:` block immediately after processing), and returns `raw_image_discarded: true`. Frontend clears `URL.createObjectURL` immediately after confirmation.
- **Aadhaar Separation & UIDAI Compliance Rule:**
  - Ordinary visual OCR **cannot authenticate** an Aadhaar card and exposes full 12-digit Aadhaar numbers in plaintext.
  - Per **UIDAI Offline Verification** rules, Aadhaar ingestion must remain **disabled in ordinary OCR** and implemented only as a dedicated **UIDAI Secure QR / Paperless Offline e-KYC** module supporting:
    1. Decoding the **UIDAI Secure QR Code** (2048-bit RSA SHA-256 digital signature validated against UIDAI's official public key certificate).
    2. Explicit resident consent and **masking** of core Aadhaar numbers (retaining only reference ID / verified demographic attributes).
    3. OVSE encryption & retention controls (or immediate purge after form PDF export).
  - If ordinary OCR detects `"Aadhaar"` / `"आधार"` / `"ఆధార్"` / `"UIDAI"` keywords on a captured image, BoloForm immediately aborts extraction, discards the image, and informs the user why ordinary OCR cannot process Aadhaar.
- **Files:**
  - *Reuse:* `backend/app/voice/sarvam.py` (`httpx` + `api-subscription-key` pattern), `frontend/src/hooks/useVoiceAgent.js` (read-aloud TTS), `backend/app/main.py` (`require_session_access`).
  - *Modify:* `backend/app/config.py` (OCR endpoint & size/timeout settings), `backend/app/main.py` (add `POST /api/documents/scan`), `frontend/src/api/client.js`, `frontend/src/App.jsx`.
  - *New:* `backend/app/documents/ocr_base.py`, `backend/app/documents/sarvam_doc_ai.py`, `backend/app/documents/mock_ocr.py`, `frontend/src/components/DocumentScanner.jsx`, `backend/tests/test_document_ocr.py`.
- **Testing Strategy:** Mocked `httpx` tests for Sarvam Doc AI job polling + bounding-box mapping, Aadhaar keyword rejection test, zero-file-leftover assertion in temp/data dirs, and Demo Mode passbook sample test.
- **Privacy/Security:** Requires Bearer session auth, strict MIME/size (`image/jpeg`, `image/png`, ≤10 MB), camera permission denial fallback, zero server-side raw image retention, and Aadhaar block until Secure QR PKI is built.
- **Complexity:** High. **Risks/Dependencies:** Sarvam Doc AI is job-based async (`parse`/`extract`), requiring polling timeouts (`<=25s`) and clear fallback to manual/voice entry if lighting/blur hurts OCR accuracy.

---

### Capability 5: Gated Multilingual Expansion Registry

**Current Gap:** `LanguageCapability` (`config.py:14-28`) has `stt_supported`, `tts_supported`, `prompts_ready`, `verified`, `supports_code_mix`, `status`. It does **not** track `number_extraction_ready`, `field_extraction_ready`, `confirmation_phrases_ready`, or `e2e_verified` independently.

**Proposed Design:**
Extend `LanguageCapability` in `backend/app/config.py`:
```python
class LanguageCapability(BaseModel):
    code: str
    name: str
    native_name: str
    stt_code: str | None = None
    tts_code: str | None = None
    stt_supported: bool = False
    tts_supported: bool = False
    prompts_ready: bool = False
    number_extraction_ready: bool = False
    field_extraction_ready: bool = False
    confirmation_phrases_ready: bool = False
    e2e_verified: bool = False
    supports_code_mix: bool = False
    status: Literal["active", "planned"] = "planned"

    @property
    def is_production_enabled(self) -> bool:
        return all([
            self.stt_supported,
            self.tts_supported,
            self.prompts_ready,
            self.number_extraction_ready,
            self.field_extraction_ready,
            self.confirmation_phrases_ready,
            self.e2e_verified,
        ])
```
- **Enforcement:** `get_active_languages()` and `is_language_fully_supported()` compute readiness from `is_production_enabled` rather than a manual `verified=True` flag—making it impossible to accidentally enable Tamil (`ta-IN`), Kannada (`kn-IN`), Malayalam (`ml-IN`), Bengali (`bn-IN`), Marathi (`mr-IN`), Gujarati (`gu-IN`), Punjabi (`pa-IN`), or Odia (`or-IN` STT / `od-IN` TTS) just because Sarvam supports the BCP-47 code.
- **Files:**
  - *Reuse:* `backend/app/config.py` (`LANGUAGE_REGISTRY`), `frontend/src/pages/LanguagePage.jsx`, `frontend/src/i18n/uiText.js`.
  - *Modify:* `backend/app/config.py`, `backend/app/forms/extractor.py` (per-language spoken number/prefix tables), `backend/app/forms/definitions.py`, `backend/app/forms/pdf_generator.py` (Linux/Windows font mappings per script), `frontend/src/pages/LanguagePage.jsx` (show exact missing readiness gate on planned languages).
  - *New:* `backend/tests/test_language_gates.py`.
- **Testing Strategy:** Automated gate test ensuring every `"active"` language passes all 7 capability checks + has non-empty prompts, UI copy, confirmation tokens, and PDF font coverage.
- **Complexity:** Low–Medium. **Risks/Dependencies:** Requires native-speaker verification and script fonts (e.g., `fonts-lohit-taml`, `fonts-lohit-knda`, `fonts-lohit-mlym`, `fonts-lohit-beng`) in `backend/Dockerfile` per newly activated language.

---

### Capability 6: UI/UX Evolution

- **Conversational Home Screen (`HomePage.jsx`):**
  - Top: Calm tagline + **"Speak What You Need"** push-to-talk discovery pill (with fallback to manual service cards).
  - Middle: Contextual accessible SVG/icon service cards (**Pension Application**, **Hospital OPD**, **Read a Passbook/Bill**).
  - Bottom: Preserved **Resume Your Current Form** + **Delete My Form** controls.
- **Animated Listening & Document Guides (`VoiceIndicator.jsx`, `DocumentScanner.jsx`):**
  - High-contrast concentric listening ring + live elapsed timer (`28s`), clear `"Listening"` / `"Understanding"` / `"Speaking"` banners, and simple 3-step visual framing guide for document scanning (*Hold steady → Good light → Capture*).
- **Files:**
  - *Reuse:* `Header.jsx`, `VoiceIndicator.jsx`, `FieldRow.jsx`, `uiText.js`, `index.css`.
  - *Modify:* `HomePage.jsx`, `AssistantPage.jsx`, `uiText.js`.
  - *New:* `frontend/src/components/ServiceIllustration.jsx` (lightweight accessible inline SVGs with `aria-hidden="true"`), `frontend/src/components/DocumentScanner.jsx`.
- **Testing Strategy:** `vite build`, keyboard Tab/Enter navigation audit, `390×844` mobile viewport check, and Playwright/React Testing Library suite.
- **Complexity:** Medium. **Risks/Dependencies:** Avoid crowding elderly screens—keep one primary action per viewport.
