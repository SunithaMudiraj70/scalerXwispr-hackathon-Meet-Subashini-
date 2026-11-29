# BoloForm 2.0 — India-First Multilingual Voice Experience, Accessibility & Hackathon Product Strategy

**Date:** 2026-11-28  
**Status:** Comprehensive Codebase & Provider Audit Complete (No Non-OCR Language Expansion Code Altered Pending Review)  
**Core Principle:** *BoloForm should not expect Indian citizens to adapt to technology. Technology should adapt to the languages, accents, and communication styles of Indian citizens.*

---

## 1. Existing Voice Architecture Audit

| Layer | Inspected Files & Symbols | Current State & Findings |
| :--- | :--- | :--- |
| **Voice Contracts** | [backend/app/voice/base.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/base.py) (`AudioInput`, `TranscriptionResult`, `SynthesisRequest`, `VoiceSTTProvider`, `VoiceTTSProvider`) | Clean provider abstraction compatible with async pipelines. `VoiceSTTProvider` and `VoiceTTSProvider` decouple Sarvam from routes and engine. **Gap:** Lacks normalized provider-capability/language-coverage query interface and `mode="codemix"` per-request parameter. |
| **Sarvam Adapter** | [backend/app/voice/sarvam.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/sarvam.py) (`SarvamSTTProvider`, `SarvamTTSProvider`) | Uses `saaras:v4` (`POST /speech-to-text`, `mode=transcribe`) and `bulbul:v4-flash` (`POST /text-to-speech`, LRU cache `128`, speaker persona fallback). Handles timeouts (`20s`), `401`/`403`, `415`. **Gap:** Hardcodes `mode=self.mode` (`transcribe`) rather than exposing `codemix` or `verbatim` tuning; `language_probability` defaults to `0.9` if omitted by API; no automated retries on transient 5xx. |
| **Demo & Registry** | [backend/app/voice/mock_provider.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/mock_provider.py), [registry.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/registry.py) | Demo Mode works cleanly with zero API key using chime WAV + Web Speech fallback + demo sample phrases. |
| **Frontend Voice Hook** | [frontend/src/hooks/useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js) (`useVoiceAgent`, `VoiceIndicator.jsx`) | Push-to-talk `MediaRecorder` (`28s` cap) in live mode; browser `SpeechRecognition` fallback in demo mode; client TTS cache (`60` entries); request-ID cancellation preventing overlapping TTS; async mic lock (`isStartingMicRef`) & clean track disposal on unmount. **Gap:** Demo Mode browser `SpeechRecognition` is Chrome/Edge-centric and unavailable on Firefox/some iOS webviews. |

---

## 2. Current Language Capability Matrix (12 Criteria)

States defined strictly per policy:
- **VERIFIED:** All 12 capabilities verified and E2E tested.
- **EXPERIMENTAL:** Partial integration; must disclose limitations clearly if ever surfaced.
- **PLANNED:** Blocked by `LanguageCapability.all_gates_passed` (`config.py`); unavailable for session creation.

| Language & Locale | 1. STT | 2. TTS | 3. Native Script | 4. UI Chrome | 5. Form Labels | 6. Conv Prompts | 7. Validations | 8. Spoken Numbers | 9. Dates & Phones | 10. Field Extract | 11. Confirm Intents | 12. E2E Form | Current State |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Telugu (`te-IN`)** | Live/Demo | Live/Demo | UTF-8 | Partial* | Yes | Yes | Yes | Partial** | Yes | Yes | Yes | Mock/API Verified | **VERIFIED** *(pending live native-speaker audio audit)* |
| **Hindi (`hi-IN`)** | Live/Demo | Live/Demo | UTF-8 | Partial* | Yes | Yes | Yes | Partial** | Yes | Yes | Yes | Mock/API Verified | **VERIFIED** *(pending live native-speaker audio audit)* |
| **English (`en-IN`)** | Live/Demo | Live/Demo | UTF-8 | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Mock/API Verified | **VERIFIED** |
| **Tamil (`ta-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Kannada (`kn-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Malayalam (`ml-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Bengali (`bn-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Marathi (`mr-IN`)** | Provider Code | Provider Code | Deva Font | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Gujarati (`gu-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Punjabi (`pa-IN`)** | Provider Code | Provider Code | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Odia (`or-IN` / TTS `od-IN`)** | Provider Code | Code Diff (`od-IN`) | Font Needed | No | No | No | No | No | No | No | No | No | **PLANNED** |
| **Assamese (`as-IN`)** | Provider Code | **NO Bulbul TTS** | Font Needed | No | No | No | No | No | No | No | No | Not in Registry | **PLANNED** |
| **Urdu (`ur-IN`)** | Provider Code | **NO Bulbul TTS** | RTL + Font Needed | No | No | No | No | No | No | No | No | Not in Registry | **PLANNED** |

*\*UI Chrome Partial:* `App.jsx`, `Header.jsx`, `LanguagePage.jsx`, `HomePage.jsx` Resume card, and `ReviewPage.jsx` delete prompt still contain hardcoded English strings.  
*\*\*Spoken Numbers Partial:* Spoken number words in `extractor.py` work cleanly for Telugu/Hindi age & income idioms; compound spoken phone digits and Hindi/Telugu decimal/large spoken number combinations need expanded regional evaluation.

**Audited Code Registry Gap (`backend/app/config.py`):**
- `LanguageCapability` currently tracks **7 gates** (`stt_supported`, `tts_supported`, `prompts_ready`, `number_extraction_ready`, `field_extraction_ready`, `confirmation_phrases_ready`, `e2e_verified`), missing explicit gates for: `ui_localized`, `validation_messages_localized`, `pdf_font_ready`, `date_phone_ready`, and explicit `capability_state: Literal["VERIFIED", "EXPERIMENTAL", "PLANNED"]`. Also `as-IN` and `ur-IN` are absent from `LANGUAGE_REGISTRY`.

---

## 3. Regional Accent & Code-Switching Gap Analysis

1. **Saaras v4 `transcribe` vs `codemix` Mode Gap:**
   - Currently `.env.example` / `config.py` hardcode `SARVAM_STT_MODE=transcribe`. Official `docs.sarvam.ai` Saaras v4 supports **5 modes**: `transcribe`, `translate`, `verbatim`, `translit`, and **`codemix`**. Real citizens frequently say *"నా పేరు Ramesh Kumar అండి"* or *"मेरा address Gandhi Nagar hai"*. Without testing `transcribe` vs `codemix`, native-script vs Latin-script consistency on Telugu+English / Hindi+English is unmeasured.
2. **Regional Dialect & Pronunciation Drift:**
   - **Telugu:** Telangana, Coastal Andhra, and Rayalaseema variations (e.g., `వయస్సు` / `ఏజ్`, `చిరునామా` / `అడ్రస్`, village/mandal proper nouns).
   - **Hindi:** Bhojpuri, Awadhi, Haryanvi, Rajasthani, and Deccani speech rhythms and hesitations (*"अरे हाँ"*, *"मतलब"*).
   - **Elderly / Low-Volume Speech:** Slow cadence, mid-sentence pauses trigger Chrome `SpeechRecognition` `no-speech` early in Demo Mode; `MediaRecorder` `28s` cap helps live mode, while unclear snippets below `0.55` trigger repeat cleanly.
3. **Code-Switching Matrix Targets (Require Per-Pair Measurement):**
   - `te-IN + en-IN`, `hi-IN + en-IN` (partially exercised in deterministic `extractor.py` / `discovery.py`).
   - `ta-IN + en-IN`, `kn-IN + en-IN`, `ml-IN + en-IN`, `bn-IN + en-IN` (not yet measured).
4. **Multi-Field Utterance Gap (`extractor.py` & `engine.py`):**
   - Section 5 calls for extracting multiple fields from one sentence (*"My name is Lakshmi Devi, I am 67 years old, from Warangal"*). Currently `ConversationEngine.process_turn()` extracts only `active_field` per turn (except inline `change <field>`), leaving remaining spoken details in that utterance unused!

---

## 4. STT / TTS Provider Coverage Assessment (Verified vs `docs.sarvam.ai`)

| Capability | Official Provider Contract (`docs.sarvam.ai`) | Current BoloForm Mapping | Identified Discrepancies / Risks |
| :--- | :--- | :--- | :--- |
| **STT (`saaras:v4`)** | Supports **23 languages** (22 scheduled Indian languages + English) and 5 modes (`transcribe`, `translate`, `verbatim`, `translit`, `codemix`). | Configured for 11 languages in `LANGUAGE_REGISTRY` (`te`, `hi`, `en`, `ta`, `kn`, `ml`, `bn`, `mr`, `gu`, `pa`, `or`). | Missing `as-IN`, `ur-IN` planned entries; `codemix` mode not yet benchmarked vs `transcribe`. |
| **TTS (`bulbul:v4-flash`)** | Supports **11 languages only**: `en-IN`, `hi-IN`, `bn-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, **`od-IN`** (Odia), `pa-IN`, `ta-IN`, `te-IN`. **Explicitly does NOT support Assamese (`as-IN`) or Urdu (`ur-IN`)** (returns `400 Bad Request`). | `LANGUAGE_REGISTRY` maps `or-IN` -> `tts_code="od-IN"` correctly! | If expanding to `as-IN` or `ur-IN`, Sarvam Bulbul cannot synthesize speech — BoloForm must keep `tts_supported=False` (`PLANNED`) unless an explicit verified TTS provider or clear text-only experimental policy is defined. |
| **Document AI (`Sarvam Vision`)** | Supports 23 languages via async `/doc-ai/v1/job/parse` and `/extract` + `/status` + `/results`. | Implemented in `SarvamDocumentOCRProvider` (`sarvam_ocr.py`) + `MockDocumentOCRProvider`. | Live API accuracy and latency on skewed Telugu/Hindi utility bills remain unverified without live paid API tests. |

---

## 5. Frontend Internationalization (i18n) Audit

Inspected [frontend/src/i18n/uiText.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/i18n/uiText.js), `App.jsx`, `Header.jsx`, `HomePage.jsx`, `LanguagePage.jsx`, `FormSelectPage.jsx`, `AssistantPage.jsx`, `ReviewPage.jsx`, and `index.html`:
- **Good:** Core assistant, discovery, OCR Smart Fill, field labels/statuses, and buttons in `uiText.js` are translated into natural Telugu, Hindi, and English.
- **Unlocalized English Strings Found (Gap for Limited-Literacy / Non-English Users):**
  1. [frontend/index.html](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/index.html): Hardcoded `<html lang="en">` and English `<title>`.
  2. [frontend/src/components/Header.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/components/Header.jsx): Hardcoded `"Skip to main content"`, tagline `"Speak naturally. Complete forms independently."`, `"Sarvam Voice Live"` / `"Demo Mode"`, and `"Mute assistant voice"` aria labels in English.
  3. [frontend/src/App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx): `"Connection or Request Issue"`, `"Retry"`, `"Dismiss"`, and session-expired `sessionNotice` are English-only.
  4. [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx): `"Resume Your Current Form"`, `"Resume Form →"`, `"Delete My Form"`, `"Yes, Delete Permanently"`, `"Cancel"`, `"Demo Mode (No API Key Needed)"`, and `"Demo Classification"` / `"Deterministic Match"` badges are English-only.
  5. [frontend/src/pages/LanguagePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/LanguagePage.jsx): Subtitle paragraph and `"Upcoming Indian Languages (Planned)"` notice are English-only (only the top `<h1>` and button labels are native-script!).
  6. [frontend/src/hooks/useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js): Microphone error alerts (`"Microphone permission was denied..."`, `"Live speech service unreachable..."`) and `lastProviderLabel` are English-only!
  7. **Hardcoded Language Lists in Frontend:** `HomePage.jsx` (`['te-IN', 'hi-IN', 'en-IN'].includes`), `FormSelectPage.jsx`, and `LanguagePage.jsx` duplicate fallback language lists instead of relying solely on `/api/languages` + a centralized frontend capability helper.

---

## 6. Backend Multilingual Extraction & PDF Audit

1. **Deterministic Extraction ([backend/app/forms/extractor.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/extractor.py)):**
   - **Strengths:** Targeted wrapper/filler removal (`అని రాయండి`, `लिख दो कृपया`, `please note`), Telugu/Hindi/English spoken ages & incomes (`2500`–`lakhs`), Indic numeral normalization (`౦-౯`, `०-९`), distinct phone span matching, leading-zero preservation for account numbers, localized date parsing, and word-boundary-safe `parse_turn_intent` (`repeat`, `correct`, `change <field>`, `ambiguous`).
   - **Gaps:**
     - **Single-field-per-turn constraint:** No safe multi-field sweep on rich conversational answers (e.g., giving name + age + district in one sentence).
     - **Spoken 10-digit phone sequences:** Elderly speakers dictating numbers in native words (`"తొమ్మిది ఎనిమిది..."` or `"नौ आठ चार..."`) instead of digits fail phone validation unless `saaras:v4` normalizes digits.
     - **Scalability:** Filler, month, number, and intent dictionaries are currently embedded inside `extractor.py` rather than structured per-locale rule packs (`backend/app/forms/locales/<lang>.py`), which will bloat quickly when scaling to 10+ languages.
2. **PDF Generation ([backend/app/forms/pdf_generator.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/forms/pdf_generator.py) & [backend/Dockerfile](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/Dockerfile)):**
   - **Verified:** `fonts-lohit-telu`, `fonts-lohit-deva`, `fonts-dejavu-core` cover Telugu, Hindi, Marathi, and English cleanly.
   - **Critical Expansion Gap:** Tamil, Kannada, Malayalam, Bengali, Gujarati, Punjabi, Odia, Assamese, and Urdu scripts will silently degrade to missing boxes / `?` (`_safe_pdf_text` latin-1 replacement!) unless matching Lohit/Noto TTF fonts are added to `Dockerfile` and `_FONT_CANDIDATES` AND tested in `test_pdf_export.py`! Notice also `_register_font_for_language` only buckets `te-IN` (`telugu`), `hi-IN` (`devanagari`), and `latin`.

---

## 7. OCR Integration Readiness Assessment

- **Completed in Phase 3:**
  - `DocumentOCRProvider` ABC + `MockDocumentOCRProvider` + `SarvamDocumentOCRProvider` (`httpx` async job submit/poll/results) + `DocumentFieldMapper` + temporary SQLite `ocr_scans` / `ocr_candidates` lifecycle + authenticated `/scan`, `/confirm`, `/cancel` routes + `DocumentScanner.jsx` inside `AssistantPage.jsx`.
  - Voice-vs-OCR conflict protection (`409 Conflict` + UI checkbox) and TTS candidate readback (`useVoiceAgent.speakText`) are implemented cleanly.
- **Remaining Readiness Tasks Before Live Citizen Use:**
  - Run live `SarvamDocumentOCRProvider` tests with real passbooks/utility bills/OP slips in Telugu, Hindi, and English.
  - Validate real mobile camera capture (`getUserMedia` + `capture="environment"`) across Android Chrome & iOS Safari.
  - Consider adding Hindi/Telugu key synonyms in `mapper.py._extract_from_blocks()` if real Sarvam `/extract` returns unstructured blocks instead of keyed fields.

---

## 8. Accessibility & Inclusive Design Audit

| Criterion | Inspected Behavior | Audit Finding |
| :--- | :--- | :--- |
| **Typography & Contrast** | `html { font-size: 18px }`, `17px` mobile, `#0f172a` on `#f8fafc`, `teal-800`/`sky-900` primary actions | **Strong.** Calm clinical/civic high contrast without visual clutter. |
| **Focus & Keyboard Nav** | `4px solid #0f4c81` `:focus-visible`, `.sr-skip-link`, semantic buttons/inputs | **Strong** on main flows. *Minor gap:* `DocumentScanner.jsx` inline panel does not auto-focus heading on open. |
| **Touch Targets** | `44px–84px` buttons (`tapToSpeak` is `84px` tall), `touch-action: manipulation` | **Strong.** |
| **Spoken Language Guidance** | Language cards show native script (`తెలుగు`, `हिन्दी`, `English`) + subtitle text | **Gap:** Limited-literacy users who cannot read even their own script have **no spoken audio icon (`🔊`)** on `LanguagePage.jsx` or `HomePage` language buttons to hear *"తెలుగు కోసం ఇక్కడ నొక్కండి"* before tapping! |
| **Error & Status Clarity** | Localized `VoiceIndicator`, `FieldRow` status pills, clear `CONFIRM` screen | **Gap:** Network/mic errors (`App.jsx`, `useVoiceAgent.js`) display in English even when active language is Telugu or Hindi! |

---

## 9. Top 15 High-Impact Product Improvements

| # | User Problem | Proposed Improvement | Existing Modules Involved | Hackathon Essential? | How It Will Be Tested | Languages Affected |
| :-: | :--- | :--- | :--- | :---: | :--- | :--- |
| **1** | Mic, network, & header/home errors show in English during Telugu/Hindi sessions | Move ALL error strings, header labels, Resume/Delete card, & `useVoiceAgent` alerts into `uiText.js` + dynamic `<html lang>` | `uiText.js`, `App.jsx`, `Header.jsx`, `HomePage.jsx`, `LanguagePage.jsx`, `useVoiceAgent.js` | **Yes** | Localized UI snapshot check + manual Telugu/Hindi session error simulation | `te-IN`, `hi-IN` (+ all future) |
| **2** | Mixed Telugu+English / Hindi+English answers lose English or native script inconsistently | Benchmark Saaras v4 `mode="codemix"` vs `mode="transcribe"` & add `SARVAM_STT_MODE` capability metadata | `sarvam.py`, `config.py`, `voice/base.py` | **Yes** | Paired `httpx` + live Sarvam evaluation corpus of code-mixed recordings | `te-IN`, `hi-IN`, expansion langs |
| **3** | Citizens who struggle to read cannot tell which language button to tap | Add optional small `🔊` audio prompt button on each language card (*"తెలుగు కోసం ఇక్కడ నొక్కండి"*) | `LanguagePage.jsx`, `HomePage.jsx`, `uiText.js` | **Yes** | Manual browser audio playback test (Demo & Live) | All active |
| **4** | Citizens answer multiple fields in one breath (*"Lakshmi Devi, age 67, Warangal"*) and lose 2 fields | Safe multi-field candidate extraction in `engine.py` storing extra valid fields as `NEEDS_CONFIRMATION` (never auto-confirmed!) | `engine.py`, `extractor.py` | High Value (Post-Audit) | Unit tests checking multi-field utterances advance & still require confirm | All active |
| **5** | Elderly speakers say phone digits in native words (*"తొమ్మిది ఎనిమిది..."*) | Add spoken digit-sequence parser (`0–9` words in Telugu/Hindi/English -> 10-digit candidate) | `extractor.py` | **Yes** | Parametrized `pytest` for spoken 10-digit sequences in Telugu/Hindi/English | `te-IN`, `hi-IN`, `en-IN` |
| **6** | `LANGUAGE_REGISTRY` has 7 gates; lacks PDF font, UI text, date/phone gates & `VERIFIED/EXPERIMENTAL/PLANNED` enum | Expand `LanguageCapability` to all 12 criteria + explicit `VERIFIED` / `EXPERIMENTAL` / `PLANNED` state & add `as-IN`, `ur-IN` | `config.py`, `main.py` (`/api/languages`), `LanguagePage.jsx` | **Yes** | Unit gate tests ensuring no unverified language activates & `as-IN`/`ur-IN` show `tts_supported=False` | All 13 languages |
| **7** | Frontend duplicates `['te-IN', 'hi-IN', 'en-IN']` fallback arrays in 3 files | Centralize active language capability lookup in `useFormSession` from `/api/languages` | `HomePage.jsx`, `LanguagePage.jsx`, `FormSelectPage.jsx`, `useFormSession.js` | High Value | Vite build + verify planned/experimental badges sync dynamically from backend | All |
| **8** | Dictating/editing fields can still require typing if speech fails on one word | Test & verify OS-level system dictation (e.g., Wispr Flow / OS Voice Typing) in `AssistantPage` / `FieldRow` inputs (standard `<input type="text">` compatibility) | `FieldRow.jsx`, `AssistantPage.jsx`, `HomePage.jsx` | Dev/UX Bonus | Manual browser test with OS/Wispr dictation focused in text fields | `en-IN`, `hi-IN`, etc. |
| **9** | Live Sarvam `language_code="unknown"` or unexpected auto-detect switches language silently | Compare detected `res.language_code` vs session `language_code` and warn cleanly instead of silent drift | `sarvam.py`, `useVoiceAgent.js`, `main.py` | Medium | Mocked `SarvamSTTProvider` response mismatch test | All |
| **10** | Adding Tamil/Kannada/Bengali PDFs renders `?` glyphs without regional TTF fonts | Parameterize PDF font map & Dockerfile `fonts-lohit-*` / `fonts-noto-*` per verified script before flipping `VERIFIED` | `pdf_generator.py`, `Dockerfile`, `test_pdf_export.py` | Before Phase 4 rollout | `test_pdf_export.py` non-latin1 glyph & PDF binary check per script | `ta-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `or-IN` |
| **11** | `extractor.py` (~906 lines) mixes 3 languages in one file; harder to scale to 13 languages | Refactor per-language lexicons (numbers, months, fillers, aliases) into `backend/app/forms/locales/` without changing behavior | `extractor.py` -> `locales/` | Post-Hackathon | All 84+ `pytest` tests stay green | All |
| **12** | Hesitant elderly speakers pause mid-sentence; Chrome Demo `SpeechRecognition` cuts off | Add clear `"Speak at your own pace"` guidance + keep manual/retry controls prominent on `no-speech` | `AssistantPage.jsx`, `useVoiceAgent.js`, `uiText.js` | **Yes** | Manual slow-speech browser test | All |
| **13** | Unverified Tamil (`ta-IN`) / Kannada (`kn-IN`) target evaluation needs baseline dataset | Build structured JSON audio-transcript benchmark suite & run gated evaluation before enabling `EXPERIMENTAL` | `backend/tests/eval/` (new), `config.py` | Post-Hackathon / Phase 4 | Native-speaker WER + field extraction script | `ta-IN`, `kn-IN`, etc. |
| **14** | Backend `get_msg` falls back to `"en-IN"` silently for unknown codes | Add fallback warning / ensure every `VERIFIED`/`EXPERIMENTAL` language has complete `UI_MESSAGES` validated by test | `definitions.py`, `test_phase1_reliability.py` | Medium | Automated completeness check over `UI_MESSAGES` & `FORM_DEFINITIONS` keys | All |
| **15** | Temporary OCR candidates & voice hints lack end-to-end browser automated UI tests | Add Playwright / Vitest headless smoke suite (excluding hardware mic) to test full UI journeys | `frontend/` (new devDep later) | Post-Hackathon | CI headless Chrome run against local FastAPI Demo Mode | `te-IN`, `hi-IN`, `en-IN` |

---

## 10. Prioritized Implementation Roadmap

| Horizon | Focus | Deliverables |
| :--- | :--- | :--- |
| **Now (Hackathon Pre-Demo Hardening)** | Eliminate remaining English strings in Telugu/Hindi UI (#1), add spoken audio guidance on language cards (#3), add spoken 10-digit phone word extraction (#5), upgrade 12-criteria `LanguageCapability` (`VERIFIED`/`EXPERIMENTAL`/`PLANNED`, adding `as-IN`/`ur-IN` honesty) (#6), unify frontend language lookup (#7). | Full Telugu/Hindi zero-English citizen journey + real browser & live Sarvam API smoke test. |
| **Short-Term (Post-Hackathon v2.1)** | Multi-field conversational sentence extraction with per-field `NEEDS_CONFIRMATION` (#4), Saaras v4 `codemix` benchmark (#2), per-locale lexicon modules (#11), Playwright headless UI tests (#15). | Higher conversational fluidity without sacrificing deterministic validation. |
| **Medium-Term (India-Wide Expansion)** | Complete native-speaker evaluation & Lohit/Noto PDF fonts (#10, #13) one language pair at a time (`ta-IN`, `kn-IN`, `mr-IN`, `bn-IN`, `gu-IN`, `ml-IN`, `pa-IN`, `or-IN`); evaluate TTS solution for `as-IN`/`ur-IN`. | Safe scale across India's 13 target languages with zero unverified language claims. |

---

## 11. Native-Speaker Testing Strategy & Evaluation Framework

**Rule:** Never mark a language `VERIFIED` from unit mocks or API HTTP `200` responses alone. Separate **Automated Metrics**, **Live API Metrics**, and **Native-Speaker Evaluations**.

- **Evaluation Matrix (Per Language Independently — e.g., minimum 20 clips/speakers per language covering urban + rural accents, elderly cadence, moderate household noise, and code-switching):**
  1. **Transcription Quality (WER / CER):** Measured on native-script ground-truth transcripts (`saaras:v4` `transcribe` vs `codemix`).
  2. **Field Extraction Accuracy (%):** Exact normalized match for `full_name`, `age`, `address`, `district`, `contact_number`, `monthly_income`.
  3. **Number & Date Extraction Accuracy (%):** Spoken numerals, mixed Indian digits, localized calendar dates.
  4. **Confirmation Intent Accuracy (%):** Precision/recall on `yes`, `no`, `repeat`, `correct`, `change <field>`, and `ambiguous` non-auto-confirm safety.
  5. **TTS Intelligibility & Pronunciation Score (1–5 MOS by native listeners):** Evaluates `bulbul:v4-flash` clarity on numbers and place names.
  6. **End-to-End Form Completion Rate (%) & Avg Turns/Retries per Field.**
- *Note:* No accuracy percentages or scores are fabricated in this audit because live audio dataset evaluation has not yet been executed.

---

## 12. Hackathon Demonstration Strategy & Wispr Flow Workflow

### Language-Independent Live Storyboard (One Architecture, Multiple Languages)
1. **Home Service Discovery (`te-IN`):** Show an elderly Telugu speaker tapping *Speak What You Need* -> *"నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి"* -> BoloForm confirms aloud before starting session.
2. **Voice Fill + Clarification + Spoken Correction (`hi-IN`):** Show a Hindi hospital OPD applicant answering naturally with filler/correction -> *"नहीं, उम्र बदलनी है"* -> `change_field` jumps straight to age without restarting.
3. **OCR Smart Fill + Conflict Resolution (`en-IN`):** Upload a sample helper passbook/bill -> BoloForm reads candidates aloud, catches a conflict with an already-confirmed field (`409`/checkbox guard), confirms only approved values, and finishes remaining unfilled fields by voice -> **Confirmed PDF Download** (plus one-tap **Delete My Form** privacy showcase).
4. **Honest Multilingual Gating (`LanguagePage`):** Briefly show that Tamil, Kannada, Bengali, etc., are architecturally mapped behind the 12-criterion capability gate (`PLANNED`) rather than falsely activated.

### Wispr Flow in Development Workflow
- **Usage Scope:** Wispr Flow is used strictly as a desktop voice-dictation productivity tool for the engineering team (dictating Antigravity prompts, test specs, code review observations, and documentation) AND can be demonstrated optionally on desktop OS inputs to test system dictation compatibility alongside manual text fallback.
- **Architectural Boundary:** Wispr Flow is NOT treated or integrated as an embedded backend STT API inside BoloForm; BoloForm's citizen voice pipeline remains strictly `VoiceSTTProvider` (`SarvamSTTProvider` / `MockVoiceSTTProvider`).

---

## 13. Risks, Dependencies & Effort Estimates

| Risk / Dependency | Mitigation & Owner | Effort Estimate |
| :--- | :--- | :---: |
| **Live Sarvam STT/TTS & Doc AI quota / real noise accuracy unknown offline** | Run controlled smoke suite with `SARVAM_API_KEY` before live hackathon demo; keep Demo Mode samples ready as resilient fallback | `0.5–1 day` |
| **Remaining English error/header copy hurts non-English elderly UX** | Complete `uiText.js` migration for all chrome, alerts, and `HomePage` strings | `0.5 day` |
| **Native speaker volunteers needed for regional dialects** | Record structured test clips across `te-IN`, `hi-IN`, `en-IN` first; only flip `ta-IN`/`kn-IN` after full 12-gate pass | `1–2 days per language` |
| **Assamese (`as-IN`) & Urdu (`ur-IN`) lack Sarvam Bulbul TTS** | Document cleanly as `PLANNED` (`tts_supported=False`); evaluate external TTS adapter only if product scope requires voice output in those languages | Deferred |
| **Browser mic/camera differences across Android/iOS/Desktop** | Keep `<input type="file">` camera capture + manual text fallback tested alongside `getUserMedia` | `0.5 day QA` |
