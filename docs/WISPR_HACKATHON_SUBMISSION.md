# Subashini — Scaler x Wispr "India Runs on Voice" Submission Guide

## 1. Track & Problem Statement
- **Tracks:** Civic Services, Healthcare, Everyday Access
- **Target Citizens:** Elderly citizens, low-literacy and rural citizens, first-time digital users, and multilingual speakers across 13 Indian languages (`te-IN`, `hi-IN`, `en-IN`, `ta-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `or-IN`, `as-IN`, `ur-IN`).
- **Core Promise:** *"Speak naturally. We'll help you complete the form."* — without typing long forms, understanding bureaucratic terms alone, or getting blocked by native conversational phrasing.

---

## 2. Voice-Interaction Architecture & Pipeline

```mermaid
flowchart LR
    U["Citizen Speaks (Hands-Free VAD + Noise Suppression)"] --> STT["STT Adapter (Sarvam Saaras v4 / Wispr Flow API)"]
    STT -->|"Auto-detected Language + Raw Transcript"| LS["Autonomous Language Switch (English -> Telugu/Hindi/Regional)"]
    LS --> CI{"Voice Intent Router"}
    CI -->|"Explain-My-Field / What Does This Mean?"| EXP["Plain-Language Explanation + Scheme Disclaimer"]
    CI -->|"Ask Document / Open Camera"| CAM["Live HD Camera + OCR (Sarvam Doc AI)"]
    CAM -->|"2D Corner + Red-Line Guidance"| CONF["Citizen Explicit Confirmation Gate"]
    CI -->|"Direct Answer / One-Shot Multi-Field"| EXT["Deterministic Extractor + Native Filler Cleanup"]
    EXT --> CONF
    CONF -->|"Yes / Speak Confirm + Optional Consent-Based Assisted Attribution"| PDF["Real-Time ReportLab Unicode PDF Preview"]
    PDF --> EXP_OUT["Final Verified PDF Download & Instant Privacy Erasure (DELETE)"]
```

### How Subashini Cleans Native Conversational Speech (Auto-Edit Principle)
When elderly citizens answer questions naturally in Telugu, Hindi, or English (for example: *"జిల్లా పేరు వచ్చేసి రంగారెడ్డి జిల్లా, ఉప్పల్ మండలం"* or *"నా కడుపులో చాలా మంటగా ఉంది, 2 రోజుల నుంచి వాంతులు కూడా అవుతున్నాయి, అందుకే వచ్చాను"*):
1. **`extractor.py`** strips conversational lead/trail fillers (*"వచ్చేసి"*, *"అండి"*, *"నా అడ్రస్"*, *"అందుకే వచ్చాను"*, *"इसलिए आया हूँ"*, *"that's why I came"*) before storing the clean `Draft Value`.
2. **Auditability:** The raw spoken utterance is still preserved side-by-side in the `Original Spoken Transcript` column of the generated PDF.

---

## 3. Wispr Flow Integration (`backend/app/voice/wispr.py`)
Subashini implements a clean, modular `VoiceSTTProvider` adapter architecture (`backend/app/voice/base.py`) supporting **Wispr Flow's official WebSocket Streaming & REST APIs** alongside **Sarvam AI** (`saaras:v4` + `bulbul:v4-flash` + Doc AI):
- **`WisprFlowSTTProvider` (`backend/app/voice/wispr.py`):**
  - **Official WebSocket Streaming (`wss://platform-api.wisprflow.ai/api/v1/dash/ws` & `/client_ws`):** Streams 16kHz int16 mono PCM audio packets via `start` → sequential `append` frames → `commit` for low-latency transcription.
  - **Official REST Fallback (`https://platform-api.wisprflow.ai/api/v1/dash/api` & `/client_api`):** Sends Bearer-authenticated JSON requests with base64-encoded 16kHz PCM WAV audio (`convertAudioBlobToWav16k` in `frontend/src/hooks/useVoiceAgent.js`).
  - Supplies Subashini domain `dictionary_context` (Indian districts, mandals, OPD/pension vocabulary) and omits `language` when `auto_detect=True` so multi-language switching works seamlessly.
  - Configurable via `.env`:
    - `VOICE_STT_PROVIDER=wispr` (or `auto` / `sarvam`)
    - `WISPR_TRANSPORT=auto` (tries WebSocket first, falls back to REST; or pin `websocket` / `rest`)
    - `WISPR_API_KEY=<your-wispr-api-key>` or `WISPR_CLIENT_TOKEN=<short-lived-client-jwt>`
    - `WISPR_API_URL=https://platform-api.wisprflow.ai/api/v1/dash/api`
    - `WISPR_WS_URL=wss://platform-api.wisprflow.ai/api/v1/dash/ws`
- **Honest Authentication & Runtime Note:** Both Wispr Flow's official WebSocket and REST endpoints require either `WISPR_API_KEY` or a `WISPR_CLIENT_TOKEN` (no unauthenticated public Wispr endpoint exists). Without a Wispr credential in `.env`, `VOICE_STT_PROVIDER=auto` serves live multilingual voice through Sarvam `saaras:v4`, while `WisprFlowSTTProvider` (REST + WebSocket + Client JWT) is tested with mocks and ready whenever a hackathon key/JWT is added.

---

## 4. Originality Highlights for Judges
1. **Explain-My-Field (Voice + 1-Tap Plain-Language Help):** Citizens can ask *"What does this mean? I live in a rented house"* or tap *"What does this mean?"* to hear a warm, plain-language explanation in their own language with an honest reminder to verify official scheme rules at the counter.
2. **Goal-Based Document Preparation ("What Documents Do I Need?"):** In Voice Service Discovery, asking what papers or details are needed for pension or OPD gives an immediate localized checklist before starting the form.
3. **Consent-Based Assisted Mode:** Family members or community volunteers (such as ASHA / panchayat helpers) can enable Assisted Mode only after checking explicit citizen permission; both the review screen and exported PDF clearly label whether entries were made directly or with citizen-consented assistance.
4. **Autonomous Voice-to-Live-Camera Document Coaching:** Saying *"I don't know, look into this document and tell me"* opens the Live Camera automatically (`recommended_action="open_camera"`), reads handwritten/printed numbers or ID slips (excluding Aadhaar by design), draws a visual red reference line, and explains the field's exact corner (`top-left`, `bottom-left`, `Issued Date`, `ID / Ref No`) aloud in the user's language.
5. **Mid-Conversation Cross-Language Shift:** Start in English, speak Telugu — Subashini automatically switches UI, form labels, and TTS voice output to Telugu and captures your answer in that same turn.
6. **Hands-Free Adaptive Noise-Floor VAD:** Web Audio RMS noise calibration filters fan/street noise, auto-stops after a 1.35s natural pause, and auto-opens the mic for confirmation (`"Yes"` / `"అవును"`) without repeated button taps.
7. **Live ReportLab Unicode PDF Preview:** Every confirmed answer updates the exact downloadable A4 PDF canvas live (`GET /api/sessions/{id}/preview.pdf`), with strict `409 Conflict` safeguards and 1-click full deletion (`DELETE /api/sessions/{id}`).

---

## 5. Run & Verify
```bash
docker compose up -d --build
docker compose exec -T backend pytest -q
```
- UI: `http://localhost:3000`
- Health & provider status: `GET http://localhost:3000/api/health`
