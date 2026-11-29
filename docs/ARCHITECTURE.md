# BoloForm Architecture

## 1. System Topology

```text
+-----------------------+        /api/*        +-------------------------+
|  React + Vite UI      | -------------------> |  FastAPI Backend        |
|  (Nginx :3000 Docker) |   (http://backend:   |  (:8000 internal)       |
+-----------------------+       8000)          +-------------------------+
   |                                              |          |          |
   +-- Browser Web Speech                         v          v          v
       (Optional Fallback)                 SQLite DB   ReportLab   Voice Adapters
                                           (Sessions)  (PDF Gen)   (Sarvam / Demo)
```

## 2. Conversation State Machine

`ConversationEngine` (`backend/app/conversation/engine.py`) enforces one-question-at-a-time progression:

1. `WELCOME` / `LANGUAGE_SELECTED` — User picks a verified language (`te-IN`, `hi-IN`, `en-IN`).
2. `FORM_SELECTED` -> `ASK_QUESTION` — Selects `pension` or `hospital`, initializes required `FieldData` records, and asks the first question.
3. `LISTEN_TO_RESPONSE` -> `TRANSCRIBE` — Audio is transcribed by `SarvamSTTProvider` (`saaras:v4`) or `MockVoiceSTTProvider` / browser fallback.
4. `EXTRACT_FIELD` -> `VALIDATE` — `DeterministicExtractor` (implementing `AIExtractorInterface`) parses names, Indic/Arabic numerals, Indian mobile numbers, incomes, addresses, and symptoms while preserving `raw_transcript`.
5. `CONFIRM` — Assistant reads back the extracted value (e.g., `"మీ పేరు లక్ష్మి దేవి అని విన్నాను. ఇది సరైనదేనా?"`).
   - Affirmative (`అవును` / `हाँ` / `Yes`) -> marks `confirmed` -> advances to `NEXT_QUESTION`.
   - Negative (`కాదు` / `नहीं` / `No`) -> clears value and re-asks the same field.
   - Skip (`తర్వాత` / `छोड़ो` / `Skip`) -> marks `pending` with a warning that the form cannot be finalized until required fields are filled.
   - Low confidence (`< 0.55`) -> marks `uncertain`, never confirms, asks user to repeat.
6. `REVIEW` -> `GENERATE_PDF` -> `COMPLETED` — User inspects highlighted missing/uncertain fields, edits by voice or manually, checks explicit confirmation, and downloads PDF/JSON.

## 3. Voice Provider Abstraction & Future Pipecat Compatibility

`backend/app/voice/base.py` defines:
- `AudioInput`, `TranscriptionResult`, `SynthesisRequest`, `SynthesisResult` frame dataclasses
- `VoiceSTTProvider` & `VoiceTTSProvider` ABCs

This decouples `ConversationEngine` and HTTP handlers from Sarvam REST details so a future real-time **Pipecat** WebSocket pipeline can wrap the same `VoiceSTTProvider` / `VoiceTTSProvider` adapters and `ConversationEngine.process_turn()` without rewriting form logic.

## 4. Multilingual Capability Registry

`backend/app/config.py` maintains separate flags per language:
- `stt_supported` & `stt_code` (Sarvam Saaras v4)
- `tts_supported` & `tts_code` (Sarvam Bulbul — e.g. Odia uses `or-IN` in STT and `od-IN` in TTS)
- `prompts_ready` & `verified`

Only languages where recognition, synthesis, and form prompts are all verified (`te-IN`, `hi-IN`, `en-IN`) are exposed as active.
