# BoloForm 2.0 — Implementation Roadmap

This roadmap sequences BoloForm 2.0 capabilities by citizen impact, reliability, and dependency order while keeping **BoloForm v1.0** (Telugu, Hindi, English voice forms, Bearer-token sessions, PDF export, Demo Mode) continuously shippable at every milestone.

---

## Phase Overview

```text
Phase 0 (Complete)     : BoloForm v1.0 Hackathon MVP (28 tests passing)
Phase 1 (Weeks 1–2)    : Voice Confirmation Commands + Structured Extraction + Capability Gates
Phase 2 (Weeks 3–4)    : Natural-Language Service Discovery + Conversational Home UX
Phase 3 (Weeks 5–7)    : Assisted Document Scanning (Sample Passbooks & Utility Bills)
Phase 4 (Weeks 8–10+)  : Gated Language Rollout (Tamil, Kannada, Marathi, Bengali) + Production Hardening
Future Track (Deferred): UIDAI Secure QR Offline Aadhaar Verification (Compliance-Gated)
```

---

## Phase 1: Reliability Core (Extraction, Voice Commands & Capability Gates)

**Goal:** Eliminate spoken-answer extraction gaps and let citizens confirm, repeat, or correct any field completely by voice.

1. **Structured Extraction Pipeline (`backend/app/forms/extractor.py`, `models.py`):**
   - Separate filler normalization, deterministic parsing, optional `sarvam-30b` fallback (`AIExtractorInterface`), and independent validation.
   - Add `mandal`, `date`, and `account_number` extractors + spoken number-word expansion.
   - *Complexity:* Medium | *Dependencies:* None (optional `sarvam-30b` uses existing `SARVAM_API_KEY`).
2. **Spoken Confirmation & Navigation Intents (`extractor.py`, `engine.py`, `uiText.js`):**
   - Support `repeat`, `correct`, and `change <field>` in Telugu, Hindi, and English alongside existing touch buttons.
   - *Complexity:* Low | *Dependencies:* None.
3. **7-Gate Multilingual Capability Registry (`config.py`, `test_language_gates.py`):**
   - Add `number_extraction_ready`, `field_extraction_ready`, `confirmation_phrases_ready`, and `e2e_verified` gates so unverified languages stay safely blocked.
   - *Complexity:* Low | *Dependencies:* None.

**Exit Criteria:** All existing 28 tests pass + new unit/mocked tests for filler stripping, dates/mandal/accounts, `repeat`/`change <field>`, and capability gates.

---

## Phase 2: Natural-Language Service Discovery & Home UX

**Goal:** Let citizens explain what they need in their own words and land directly in the right verified workflow.

1. **Service Discovery Engine (`backend/app/services/discovery.py`, `main.py`):**
   - Implement `POST /api/services/discover` using deterministic multilingual phrase matching first and optional `sarvam-30b` classification second; block unsupported services without hallucinating eligibility.
   - *Complexity:* Low–Medium | *Dependencies:* Phase 1 intent patterns.
2. **Conversational Home Screen (`HomePage.jsx`, `ServiceIllustration.jsx`, `client.js`):**
   - Add optional *"Speak What You Need"* push-to-talk bar + clear service cards for Pension, Hospital OPD, and upcoming Document Help, keeping existing large typography and `sessionStorage` resume/delete controls.
   - *Complexity:* Medium | *Dependencies:* `POST /api/services/discover`.

**Exit Criteria:** Telugu, Hindi, and English discovery requests route accurately to `pension`/`hospital` with explicit confirmation; out-of-scope queries return clear fallback; Demo Mode works offline.

---

## Phase 3: Document Scanning (Non-Sensitive Sample Documents First)

**Goal:** Help elderly users avoid typing or speaking long account numbers and addresses by reading **sample bank passbooks** and **utility bills** aloud from camera capture.

1. **OCR Adapter Layer (`backend/app/documents/`):**
   - Define `DocumentOCRProvider` ABC + `SarvamDocAIProvider` (`POST /doc-ai/v1/job/parse` & `/extract`) + `MockOCRProvider` (Demo Mode offline passbook sample).
   - Add Aadhaar keyword guardrail rejecting plain OCR on Aadhaar cards and discarding the image immediately.
   - Enforce `10 MB` cap, Bearer auth on `POST /api/documents/scan`, and guaranteed immediate raw image deletion (`raw_image_discarded: true`).
   - *Complexity:* High | *Dependencies:* Live Sarvam Doc AI quota verification.
2. **Accessible Camera Scanner (`DocumentScanner.jsx`, `ReviewPage.jsx` / `AssistantPage.jsx`):**
   - Plain-language camera consent explanation, simple alignment guide, bounding-box highlight overlay, and automatic TTS read-aloud of each extracted value for explicit confirmation.
   - *Complexity:* High | *Dependencies:* HTTPS in non-localhost deployments for `getUserMedia({ video })`.

**Exit Criteria:** Sample passbook OCR extracts account number/name/IFSC/address with bounding boxes, reads aloud for confirmation, leaves zero raw image files on disk, and blocks Aadhaar OCR cleanly.

---

## Phase 4: Multilingual Expansion & Production Hardening

1. **Incremental Language Verification (e.g., Tamil `ta-IN`, Kannada `kn-IN`, Marathi `mr-IN`, Bengali `bn-IN`):**
   - Only flip all 7 `LanguageCapability` gates after authoring native prompts, confirmation/intent tokens, spoken number words, Docker Lohit/Noto fonts, and passing live Sarvam STT/TTS + PDF tests per language.
2. **Production Security & Infrastructure Upgrades (Beyond Hackathon MVP):**
   - Replace tab-only `sessionStorage` tokens with `HttpOnly; Secure` cookies or citizen OTP authentication.
   - Add per-IP rate limiting on `/api/sessions`, `/api/voice/*`, and `/api/documents/scan`.
   - Enable TLS termination, at-rest encryption for SQLite/PDFs, scheduled background retention workers, and Frontend Vitest + Playwright CI suites.

---

## Separate Deferred Compliance Track: Aadhaar Offline Verification

- **Never implement Aadhaar via plain OCR.**
- Only begin Aadhaar work when organizational/regulatory requirements allow acting as an **Offline Verification Seeking Entity (OVSE)** implementing:
  1. **UIDAI Secure QR Code** decoding + **RSA SHA-256** cryptographic signature verification using UIDAI's official public key certificate (or Paperless Offline e-KYC XML).
  2. Explicit resident consent, core Aadhaar number masking, and UIDAI-compliant encrypted handling / immediate disposal.

---

## Summary Risk & Complexity Matrix

| Feature | Complexity | Key Risks | Mitigation |
| :--- | :--- | :--- | :--- |
| Structured extraction & filler removal | Medium | Regional phrasing/slang variations | Deterministic-first + `sarvam-30b` fallback + mandatory user confirmation |
| Voice confirmation (`repeat`, `correct`, `change`) | Low | Short-word STT misrecognition | Preserve large touch `✓`/`✕`/`Repeat` buttons alongside voice |
| Natural-language service discovery | Low–Medium | Out-of-scope citizen expectations | Strict supported-service allowlist + confirmation before session start |
| Document scanning (Passbooks / Bills) | High | Poor camera lighting, job-polling latency, privacy | Frame guide, `25s` timeout, immediate image disposal, manual fallback |
| Aadhaar Secure QR (Deferred) | High (Compliance + Crypto) | Plain OCR spoofing & UIDAI regulatory liability | Explicitly excluded from OCR; requires OVSE + PKI signature verification |
| Multilingual expansion (Tamil, Kannada, etc.) | Medium per language | Unverified prompts or missing PDF fonts | Automated 7-gate `LanguageCapability` enforcement |
