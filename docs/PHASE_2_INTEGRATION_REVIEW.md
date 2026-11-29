# BoloForm 2.0 — Phase 2 Integration & Reliability Review

**Date:** 2026-11-28  
**Scope:** Integration, classification safety, confirmation integrity, voice resilience, and privacy/security audit of Phase 1 (Reliability Core) + Phase 2 (Natural-Language Service Discovery)  
**Final Recommendation:** **READY FOR PHASE 3** *(with manual live-browser microphone and Sarvam key smoke tests required before production release)*

---

## 1. Files Inspected

- **Backend:**
  - [backend/app/services/discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/services/discovery.py)
  - [backend/app/main.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/main.py)
  - [backend/app/models.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/models.py)
  - [backend/app/config.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/config.py)
  - [backend/app/database.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/database.py)
  - [backend/app/conversation/engine.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/conversation/engine.py)
  - [backend/app/voice/sarvam.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/sarvam.py)
  - [backend/app/voice/mock_provider.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/voice/mock_provider.py)
  - [backend/tests/test_session_security.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_session_security.py)
  - [backend/tests/test_service_discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_service_discovery.py)
- **Frontend:**
  - [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx)
  - [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js)
  - [frontend/src/hooks/useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js)
  - [frontend/src/App.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/App.jsx)
  - [frontend/src/api/client.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/api/client.js)
  - [frontend/vite.config.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/vite.config.js)

---

## 2. Check Matrix (`PASS` / `FAIL` / `PARTIAL` / `NOT TESTED`)

### A. Service Classification Edge Cases (`backend/app/services/discovery.py`)

| Check | Status | Verification Evidence |
| :--- | :--- | :--- |
| 1. Direct pension requests (`te-IN`, `hi-IN`, `en-IN`) | **PASS** | `pytest` (`test_multilingual_pension_and_hospital_discovery`) |
| 2. Direct hospital registration requests (`te-IN`, `hi-IN`, `en-IN`) | **PASS** | `pytest` (`test_multilingual_pension_and_hospital_discovery`) |
| 3. Indirect medical references (`fever`, `doctor`, `clinic`, `checkup`) prefer clarification instead of auto-matching hospital | **PASS** | Defect fixed; `pytest` (`test_indirect_medical_references_prefer_clarification`) |
| 4. Requests containing both supported services (`pension` + `hospital`) return `ambiguous` | **PASS** | `pytest` (`test_empty_and_ambiguous_requests_ask_clarification`) |
| 5. Mixed supported + unsupported requests (`pension` + `driving license`, etc.) never match as supported | **PASS** | Defect fixed; `pytest` (`test_mixed_supported_and_unsupported_requests_never_auto_match`) |
| 6. Unsupported services without supported keywords (`driving license`, `ration card`, `passport`, `aadhaar`) | **PASS** | `pytest` (`test_unsupported_service_requests_do_not_hallucinate`) |
| 7. Empty, punctuation-only (`...?!।`), and unrelated utterances | **PASS** | `pytest` (`test_empty_and_ambiguous_requests_ask_clarification`) |
| 8. Code-mixed Telugu-English & Hindi-English requests | **PASS** | `pytest` (`test_multilingual_pension_and_hospital_discovery`) |

### B. Confirmation & Session Creation

| Check | Status | Verification Evidence |
| :--- | :--- | :--- |
| No session created during discovery (`POST /api/services/discover`) | **PASS** | Verified SQLite `sessions` row count stays `0` in `pytest` |
| Session created only after explicit confirmation (`POST /api/sessions`) | **PASS** | Verified in `pytest` and code inspection of `HomePage.jsx` / `useFormSession.js` |
| Rejection (`No`) and ambiguous answers create no session | **PASS** | Backend verified in `pytest`; frontend rejection clears proposal without calling `createSession` |
| Duplicate clicks / repeated voice events cannot create duplicate sessions | **PARTIAL** | Fixed with `confirmInFlightRef` (`useFormSession.js`) and `confirmLockRef` (`HomePage.jsx`), compiled in `vite build`; live browser rapid-click simulation **NOT TESTED** |
| Confirmation tied to currently pending discovery result; language change & repeated requests clear stale state | **PARTIAL** | Fixed via `discoverySeqRef`, pre-flight reset in `runDiscovery`, and full state reset on language switch (`HomePage.jsx`); live DOM interaction **NOT TESTED** |
| Existing Bearer-token authentication preserved | **PASS** | `pytest` (`test_session_security.py`, `test_discovery_session_authentication_enforcement`) |

### C. Voice Integration (`frontend/src/hooks/useVoiceAgent.js` & `backend/app/voice/*`)

| Check | Status | Verification Evidence |
| :--- | :--- | :--- |
| Backend STT/TTS errors, missing API key, 415 audio format, timeouts, speaker fallback & LRU cache | **PASS** | `pytest` (`test_voice_providers.py`) |
| Mic permission denied / unavailable handling + usable manual text fallback | **PARTIAL** | Code-inspected error paths & persistent text input on `HomePage.jsx`/`AssistantPage.jsx`; live browser mic denial **NOT TESTED** |
| Recording cancellation / unmount cleanup (`stopListening({ cancel: true })`) | **PARTIAL** | Fixed `cancelledRecordingRef` + `mountedRef` + stream track cleanup in `useVoiceAgent.js`; live browser `MediaRecorder` runtime **NOT TESTED** |
| Repeated microphone clicks guard (`isStartingMicRef`) | **PARTIAL** | Fixed async `getUserMedia` race lock in `useVoiceAgent.js`; live browser clicks **NOT TESTED** |
| Overlapping TTS playback prevention (`ttsRequestIdRef`) & stop on language switch | **PARTIAL** | Fixed request-ID cancellation in `speakText()` + `stopSpeaking()` on language switch; live browser audio playback **NOT TESTED** |
| Empty transcript handling | **PASS** | Backend verified (`pytest`); frontend `<100`-byte blob guard verified by inspection |
| Live physical browser microphone capture & real Sarvam API voice roundtrip | **NOT TESTED** | No real browser UI automation or live paid Sarvam API key run in this review |

### D. Privacy & Security

| Check | Status | Verification Evidence |
| :--- | :--- | :--- |
| Discovery does not persist transcripts or personal data | **PASS** | `pytest` (`test_discovery_session_authentication_enforcement` checks raw SQLite `sessions` table) |
| `SARVAM_API_KEY` never included in frontend bundles | **PASS** | Scanned `frontend/src` and built `frontend/dist` (`BUNDLE_KEY_MATCHES=0`) |
| Discovery cannot access or modify another user's session | **PASS** | `pytest` (`test_discovery_session_authentication_enforcement`) |
| Session tokens not exposed in URLs or logs | **PASS** | Code scan across `backend/app` and `frontend/src` (only SHA-256 `access_token_hash` persisted; tokens sent in `Authorization: Bearer` header) |
| Session expiry and deletion intact | **PASS** | `pytest` (`test_session_security.py`: 10/10 passed) |
| Unsupported languages cannot bypass 7-gate verification | **PASS** | `pytest` (`test_phase1_reliability.py`, `test_service_discovery.py`) |

---

## 3. Defects Discovered & Fixed

1. **Defect 1 — False-Positive Hospital Classification on Indirect Medical References (`backend/app/services/discovery.py`)**
   - *Cause:* `_HOSPITAL_INDIRECT_KEYWORDS` (`fever`, `doctor`, `clinic`, `checkup`, `వైద్యుడిని`, `జ్వరం`, `डॉक्टर`, `बुखार`, etc.) previously matched `FormType.HOSPITAL` directly (`status="matched"`, `supported=True`). Saying *"I have a fever"* could offer Hospital OPD Registration confirmation directly rather than asking clarification.
   - *Fix:* Routed indirect medical utterances (without explicit `hospital`/`opd` terms) to `status="ambiguous"` (`reason="indirect_medical"`, `supported=False`, `requires_confirmation=False`) with localized `medical_clarify` prompts (`te-IN`, `hi-IN`, `en-IN`). Direct hospital/OPD utterances still match cleanly.

2. **Defect 2 — Unsupported-Service Precedence Bug on Mixed Requests (`backend/app/services/discovery.py`)**
   - *Cause:* `pension_hits` and `hospital_direct_hits` returned `status="matched"` before checking `unsupported_hits`, so *"I want a pension and a driving license"* was classified as `supported=True`, silently ignoring the unsupported service.
   - *Fix:* Checked `unsupported_hits` before supported matches; any utterance containing unsupported service terms alongside a supported keyword now returns `status="unsupported"`, `detected_service=None`, `supported=False`, `requires_confirmation=False`, with a localized `mixed_unsupported` clarification message.

3. **Defect 3 — Duplicate-Session Race & Stale Confirmation State (`frontend/src/hooks/useFormSession.js`, `frontend/src/pages/HomePage.jsx`)**
   - *Cause:* Async `setLoading(true)` allowed two rapid clicks or double voice triggers to start two `createSession` HTTP requests, and `runDiscovery` / language switches kept prior `discoveryResult` / transcript UI visible while an update was in flight or errored.
   - *Fix:* Added in-flight `confirmInFlightRef` (`useFormSession.js`) and `confirmLockRef` (`HomePage.jsx`), cleared `discoveryResult` at the start of `runDiscovery` using a sequence counter (`discoverySeqRef`), tied confirmation to the pending snapshot, and reset all discovery/transcript/TTS state on language switch.

4. **Defect 4 — Voice Async Race Conditions on Repeated Mic Clicks, Cancellation, & Overlapping TTS (`frontend/src/hooks/useVoiceAgent.js`)**
   - *Cause:* Rapid mic clicks while `getUserMedia()` was pending could spawn duplicate `MediaRecorder` / `MediaStream` instances; unmounting/cancelling during recording could invoke `onTranscript` after unmount; and concurrent `speakText()` calls awaiting `/api/voice/synthesize` could play audio out of order.
   - *Fix:* Added `isStartingMicRef`, `cancelledRecordingRef`, `mountedRef`, and monotonic `ttsRequestIdRef` cancellation guards.

---

## 4. Exact Files Changed

| File | Reason |
| :--- | :--- |
| [backend/app/services/discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/app/services/discovery.py) | Fixed indirect medical false-positives (`medical_clarify`), fixed mixed supported+unsupported precedence (`mixed_unsupported`), updated Telugu demo example to explicit hospital registration. |
| [frontend/src/hooks/useFormSession.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useFormSession.js) | Added `confirmInFlightRef` mutex preventing duplicate `createSession` requests. |
| [frontend/src/hooks/useVoiceAgent.js](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/hooks/useVoiceAgent.js) | Added `isStartingMicRef`, `cancelledRecordingRef`, `mountedRef`, and `ttsRequestIdRef` race-condition guards. |
| [frontend/src/pages/HomePage.jsx](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/frontend/src/pages/HomePage.jsx) | Added `confirmLockRef`, `discoverySeqRef`, pre-request proposal clearing, full discovery state/voice cleanup on language switch, and updated fallback example. |
| [backend/tests/test_service_discovery.py](file:///c:/Users/SUNITHA/Downloads/BOLOFORM.ai/backend/tests/test_service_discovery.py) | Added regression tests for indirect medical clarification, mixed supported+unsupported precedence, Telugu-English/Hindi-English code-mixing, punctuation/unrelated input, and zero transcript persistence in SQLite. |

---

## 5. Exact Automated Verification Output

### Complete Backend Pytest Suite (`75 passed in 7.76s`)
Includes `test_session_security.py` (10 passed), `test_phase1_reliability.py` (5 passed), `test_service_discovery.py` (42 passed), `test_voice_providers.py` (5 passed), `test_extraction_and_validation.py` (5 passed), `test_pdf_export.py` (3 passed), `test_health_and_forms.py` (3 passed), and `test_conversation_and_sessions.py` (2 passed):

```text
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-8.3.4, pluggy-1.7.0 -- C:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 75 items

tests/test_conversation_and_sessions.py::test_telugu_pension_conversation_and_session_resume PASSED [  1%]
tests/test_conversation_and_sessions.py::test_low_confidence_and_skip_and_inline_correction PASSED [  2%]
tests/test_extraction_and_validation.py::test_telugu_hindi_english_name_extraction_preserves_identity PASSED [  4%]
tests/test_extraction_and_validation.py::test_contact_number_validation_rejects_invalid_numbers PASSED [  5%]
tests/test_extraction_and_validation.py::test_age_and_income_extraction_including_indic_numerals PASSED [  6%]
tests/test_extraction_and_validation.py::test_symptom_field_adds_unverified_warning PASSED [  8%]
tests/test_extraction_and_validation.py::test_multilingual_intent_detection PASSED [  9%]
tests/test_health_and_forms.py::test_health_endpoint PASSED              [ 10%]
tests/test_health_and_forms.py::test_unsupported_language_rejected_with_available_options PASSED [ 12%]
tests/test_health_and_forms.py::test_form_selection_pension_and_hospital PASSED [ 13%]
tests/test_pdf_export.py::test_pdf_generation_requires_confirmation_and_all_required_fields PASSED [ 14%]
tests/test_pdf_export.py::test_pdf_blocks_uncertain_fields_and_invalidates_after_post_pdf_edit PASSED [ 16%]
tests/test_pdf_export.py::test_telugu_hindi_hospital_pdfs_preserve_unicode_and_symptom_disclaimer PASSED [ 17%]
tests/test_phase1_reliability.py::test_conversational_filler_removal_preserves_raw_transcript_and_spans PASSED [ 18%]
tests/test_phase1_reliability.py::test_district_mandal_and_address_separation PASSED [ 20%]
tests/test_phase1_reliability.py::test_account_number_leading_zeros_and_dates PASSED [ 21%]
tests/test_phase1_reliability.py::test_spoken_repeat_correct_change_and_ambiguous_intents PASSED [ 22%]
tests/test_phase1_reliability.py::test_seven_gate_language_capability_registry PASSED [ 24%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c2a\u0c46\u0c28\u0c4d\u0c37\u0c28\u0c4d \u0c15\u0c4b\u0c38\u0c02 \u0c26\u0c30\u0c16\u0c3e\u0c38\u0c4d\u0c24\u0c41 \u0c1a\u0c47\u0c2f\u0c3e\u0c32\u0c3f.-pension] PASSED [ 25%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-\u0c2e\u0c3e \u0c05\u0c2e\u0c4d\u0c2e\u0c15\u0c41 \u0c35\u0c43\u0c26\u0c4d\u0c27\u0c3e\u0c2a\u0c4d\u0c2f \u0c2a\u0c46\u0c28\u0c4d\u0c37\u0c28\u0c4d \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.-pension] PASSED [ 26%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-\u0c28\u0c3e\u0c15\u0c41 pension apply \u0c1a\u0c47\u0c2f\u0c3e\u0c32\u0c3f.-pension] PASSED [ 28%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u092e\u0941\u091d\u0947 \u092a\u0947\u0902\u0936\u0928 \u0915\u0947 \u0932\u093f\u090f \u0906\u0935\u0947\u0926\u0928 \u0915\u0930\u0928\u093e \u0939\u0948\u0964-pension] PASSED [ 29%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u092c\u0941\u0922\u093c\u093e\u092a\u093e \u092a\u0947\u0902\u0936\u0928 \u092b\u0949\u0930\u094d\u092e \u092d\u0930\u0928\u093e \u0939\u0948\u0964-pension] PASSED [ 30%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u092e\u0941\u091d\u0947 pension \u0915\u0947 \u0932\u093f\u090f apply \u0915\u0930\u0928\u093e \u0939\u0948\u0964-pension] PASSED [ 32%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[en-IN-I want to apply for a pension.-pension] PASSED [ 33%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c39\u0c3e\u0c38\u0c4d\u0c2a\u0c3f\u0c1f\u0c32\u0c4d \u0c30\u0c3f\u0c1c\u0c3f\u0c38\u0c4d\u0c1f\u0c4d\u0c30\u0c47\u0c37\u0c28\u0c4d \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.-hospital] PASSED [ 34%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c06\u0c38\u0c41\u0c2a\u0c24\u0c4d\u0c30\u0c3f\u0c32\u0c4b \u0c28\u0c2e\u0c4b\u0c26\u0c41 \u0c1a\u0c47\u0c38\u0c41\u0c15\u0c4b\u0c35\u0c3e\u0c32\u0c3f.-hospital] PASSED [ 36%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[te-IN-hospital lo OPD registration \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.-hospital] PASSED [ 37%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u092e\u0941\u091d\u0947 \u0905\u0938\u094d\u092a\u0924\u093e\u0932 \u092e\u0947\u0902 \u092a\u0902\u091c\u0940\u0915\u0930\u0923 \u0915\u0930\u093e\u0928\u093e \u0939\u0948\u0964-hospital] PASSED [ 38%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u092e\u0941\u091d\u0947 \u0905\u0938\u094d\u092a\u0924\u093e\u0932 \u092e\u0947\u0902 \u0930\u091c\u093f\u0938\u094d\u091f\u094d\u0930\u0947\u0936\u0928 \u0915\u0930\u093e\u0928\u093e \u0939\u0948\u0964-hospital] PASSED [ 40%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[hi-IN-\u0905\u0938\u094d\u092a\u0924\u093e\u0932 \u092e\u0947\u0902 OPD registration \u0915\u0930\u093e\u0928\u093e \u0939\u0948\u0964-hospital] PASSED [ 41%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[en-IN-I need help registering at a hospital.-hospital] PASSED [ 42%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[en-IN-I need hospital registration.-hospital] PASSED [ 44%]
tests/test_service_discovery.py::test_multilingual_pension_and_hospital_discovery[en-IN-I have a fever and need hospital OPD registration.-hospital] PASSED [ 45%]
tests/test_service_discovery.py::test_unsupported_service_requests_do_not_hallucinate[en-IN-I want to apply for a driving license.] PASSED [ 46%]
tests/test_service_discovery.py::test_unsupported_service_requests_do_not_hallucinate[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c30\u0c47\u0c37\u0c28\u0c4d \u0c15\u0c3e\u0c30\u0c4d\u0c21\u0c41 \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.] PASSED [ 48%]
tests/test_service_discovery.py::test_unsupported_service_requests_do_not_hallucinate[hi-IN-\u092e\u0941\u091d\u0947 \u092a\u093e\u0938\u092a\u094b\u0930\u094d\u091f \u092c\u0928\u0935\u093e\u0928\u093e \u0939\u0948\u0964] PASSED [ 49%]
tests/test_service_discovery.py::test_unsupported_service_requests_do_not_hallucinate[en-IN-Check my Aadhaar eligibility and bank loan.] PASSED [ 50%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[en-IN-I have a fever.] PASSED [ 52%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[en-IN-I need to go to a clinic for a checkup.] PASSED [ 53%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[en-IN-doctor] PASSED [ 54%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c35\u0c48\u0c26\u0c4d\u0c2f\u0c41\u0c21\u0c3f\u0c28\u0c3f \u0c15\u0c32\u0c35\u0c3e\u0c32\u0c3f.] PASSED [ 56%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c1c\u0c4d\u0c35\u0c30\u0c02\u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3f.] PASSED [ 57%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[hi-IN-\u092e\u0941\u091d\u0947 \u092c\u0941\u0916\u093e\u0930 \u0939\u0948\u0964] PASSED [ 58%]
tests/test_service_discovery.py::test_indirect_medical_references_prefer_clarification[hi-IN-\u0921\u0949\u0915\u094d\u091f\u0930 \u0915\u0947 \u092a\u093e\u0938 \u091c\u093e\u0928\u093e \u0939\u0948\u0964] PASSED [ 60%]
tests/test_service_discovery.py::test_mixed_supported_and_unsupported_requests_never_auto_match[en-IN-I want a pension and a driving license.] PASSED [ 61%]
tests/test_service_discovery.py::test_mixed_supported_and_unsupported_requests_never_auto_match[te-IN-\u0c28\u0c3e\u0c15\u0c41 \u0c39\u0c3e\u0c38\u0c4d\u0c2a\u0c3f\u0c1f\u0c32\u0c4d \u0c30\u0c3f\u0c1c\u0c3f\u0c38\u0c4d\u0c1f\u0c4d\u0c30\u0c47\u0c37\u0c28\u0c4d \u0c2e\u0c30\u0c3f\u0c2f\u0c41 \u0c30\u0c47\u0c37\u0c28\u0c4d \u0c15\u0c3e\u0c30\u0c4d\u0c21\u0c41 \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.] PASSED [ 62%]
tests/test_service_discovery.py::test_mixed_supported_and_unsupported_requests_never_auto_match[hi-IN-\u092e\u0941\u091d\u0947 \u092a\u0947\u0902\u0936\u0928 \u0914\u0930 \u0906\u0927\u093e\u0930 \u0915\u093e\u0930\u094d\u0921 \u092c\u0928\u0935\u093e\u0928\u093e \u0939\u0948\u0964] PASSED [ 64%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[en-IN--empty] PASSED [ 65%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[te-IN-   -empty] PASSED [ 66%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[en-IN-...?!\u0964-empty] PASSED [ 68%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[en-IN-I need help filling out a form.-ambiguous] PASSED [ 69%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[en-IN-The weather is nice today.-ambiguous] PASSED [ 70%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[te-IN-\u0c28\u0c47\u0c28\u0c41 \u0c08\u0c30\u0c4b\u0c1c\u0c41 \u0c2d\u0c4b\u0c1c\u0c28\u0c02 \u0c1a\u0c47\u0c36\u0c3e\u0c28\u0c41.-ambiguous] PASSED [ 72%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[te-IN-\u0c2a\u0c46\u0c28\u0c4d\u0c37\u0c28\u0c4d \u0c32\u0c47\u0c26\u0c3e \u0c06\u0c38\u0c41\u0c2a\u0c24\u0c4d\u0c30\u0c3f \u0c2b\u0c3e\u0c30\u0c02 \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f.-ambiguous] PASSED [ 73%]
tests/test_service_discovery.py::test_empty_and_ambiguous_requests_ask_clarification[hi-IN-\u092e\u0941\u091d\u0947 \u0938\u0939\u093e\u092f\u0924\u093e \u091a\u093e\u0939\u093f\u090f\u0964-ambiguous] PASSED [ 74%]
tests/test_service_discovery.py::test_unavailable_languages_blocked_by_seven_gate_registry PASSED [ 76%]
tests/test_service_discovery.py::test_explicit_confirmation_required_before_session_creation_and_rejection PASSED [ 77%]
tests/test_service_discovery.py::test_demo_mode_operation_and_optional_ai_adapter_boundary PASSED [ 78%]
tests/test_service_discovery.py::test_discovery_session_authentication_enforcement PASSED [ 80%]
tests/test_session_security.py::test_session_listing_is_disabled PASSED  [ 81%]
tests/test_session_security.py::test_session_creation_returns_token_and_stores_only_hash PASSED [ 82%]
tests/test_session_security.py::test_authorization_enforced_across_all_session_endpoints PASSED [ 84%]
tests/test_session_security.py::test_delete_session_removes_db_record_and_only_its_pdf PASSED [ 85%]
tests/test_session_security.py::test_expired_sessions_purged_while_active_sessions_preserved PASSED [ 86%]
tests/test_session_security.py::test_cors_rejects_wildcard_and_requires_explicit_production_origins PASSED [ 88%]
tests/test_session_security.py::test_readonly_and_completion_do_not_extend_expiry_and_sliding_is_capped PASSED [ 89%]
tests/test_session_security.py::test_delete_session_absent_pdf_and_multiple_pdfs_per_session PASSED [ 90%]
tests/test_session_security.py::test_delete_session_handles_file_db_failures_and_path_traversal PASSED [ 92%]
tests/test_session_security.py::test_concurrent_pdf_download_and_deletion PASSED [ 93%]
tests/test_voice_providers.py::test_sarvam_providers_raise_clear_error_when_key_missing PASSED [ 94%]
tests/test_voice_providers.py::test_voice_endpoints_in_demo_and_forced_live_missing_key PASSED [ 96%]
tests/test_voice_providers.py::test_invalid_audio_format_returns_415 PASSED [ 97%]
tests/test_voice_providers.py::test_mocked_sarvam_stt_success_errors_and_timeouts PASSED [ 98%]
tests/test_voice_providers.py::test_mocked_sarvam_tts_bulbul_v4_flash_caching_and_speaker_fallback PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\starlette\testclient.py:40
  C:\Users\SUNITHA\Downloads\BOLOFORM.ai\backend\.venv\Lib\site-packages\starlette\testclient.py:40: DeprecationWarning: The anyio.abc.BlockingPortal alias is deprecated, use anyio.from_thread.BlockingPortal instead.
    _PortalFactoryType = typing.Callable[[], typing.ContextManager[anyio.abc.BlockingPortal]]

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 75 passed, 1 warning in 7.76s ========================
```

### Frontend Production Build & Bundle Secret Scan
```text
> boloform-frontend@0.1.0 build
> vite build

vite v5.4.21 building for production...
transforming...
✓ 43 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.49 kB │ gzip:  0.33 kB
dist/assets/index-BDQOvtlm.css   23.97 kB │ gzip:  4.76 kB
dist/assets/index-DPXtcNYv.js   214.63 kB │ gzip: 66.64 kB
✓ built in 2.02s
BUNDLE_KEY_MATCHES=0
```

---

## 6. Remaining Risks & Manual Tests Still Required

### Remaining Risks
1. **Unverified Live Browser Audio & Mic APIs:** `MediaRecorder`, browser `SpeechRecognition`, and Web `SpeechSynthesis` behavior across Chrome/Edge/Safari on Android/iOS has been hardened in code but not exercised in a real browser during this review.
2. **No Frontend Automated Unit/DOM Harness (Vitest/RTL):** Frontend build integrity was verified with `vite build`; interactive React state edge cases should be exercised manually (or via Playwright/Vitest in a later hardening pass).
3. **Deterministic Keyword Coverage:** Regional synonyms or typos outside the explicit phrase lists fall back to clarification (`ambiguous`), requiring the citizen to confirm via touch or rephrase.

### Manual Tests Required Before Release
1. **Demo Mode Browser Walkthrough (`APP_DEMO_MODE=true` / no key):** Open Home, switch between Telugu/Hindi/English, test rapid double-click on **Yes, Start This Form →**, test rejecting a proposal, test switching languages mid-TTS, test Resume/Delete session.
2. **Microphone Denial & Cancellation:** Deny microphone permission in browser settings -> verify friendly error alert + working text input fallback; tap Mic then immediately switch language or cancel -> verify recording stops and no stale request submits.
3. **Live Sarvam Voice Smoke Test (with `SARVAM_API_KEY` set in backend `.env`):** Speak a Telugu, Hindi, and English discovery phrase into a real microphone (`saaras:v4`), verify TTS response (`bulbul:v4-flash`), confirm transition to `AssistantPage`, and confirm completion through PDF export.
