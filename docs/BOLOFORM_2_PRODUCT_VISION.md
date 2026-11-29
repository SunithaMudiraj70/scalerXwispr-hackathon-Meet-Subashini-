# BoloForm 2.0 — Product Vision & Evolution Strategy

**Tagline:** *Speak naturally. Complete forms independently.*  
**Baseline:** BoloForm v1.0 Hackathon Prototype (Telugu, Hindi, English; Pension & Hospital OPD workflows; Sarvam `saaras:v4` + `bulbul:v4-flash`; SQLite Bearer-token sessions; ReportLab PDFs; 28 passing backend tests).

---

## 1. Executive Product Shift: From Form-Filler to Conversational Public-Service Assistant

BoloForm v1.0 proved that elderly citizens and first-time digital users can complete structured forms one question at a time in **తెలుగు (Telugu)**, **हिन्दी (Hindi)**, or **English**, review extracted answers, and download a verified PDF without relying on typed web forms.

**BoloForm 2.0** evolves the product from a fixed-entry form wizard into a **guided, multilingual conversational public-service assistant**:
- Instead of requiring users to choose a menu option upfront, citizens can explain their goal naturally in their own language (e.g., *"నాకు వృద్ధాప్య పెన్షన్ కావాలి"*, *"अस्पताल में पर्ची बनवानी है"*, or *"Help me read this bank passbook"*).
- BoloForm identifies the matching verified service, guides the citizen step by step, extracts clean structured values (separating speech noise from validated facts), lets them confirm or correct everything entirely by voice or touch, and optionally extracts non-sensitive helper fields from documents via camera capture.

### Design Principles (Non-Negotiable)
1. **Reliability Over Feature Count:** Never sacrifice deterministic field validation, explicit user confirmation, or zero-key Demo Mode operation.
2. **Never Invent Missing Data or Eligibility:** Only map requests to verified workflows; never fabricate personal details or unverified government scheme eligibility rules.
3. **Elderly-First Accessibility:** Preserve push-to-talk (never continuous background listening), large (`48px–84px`) touch targets, native scripts, calm light/teal/blue high-contrast UI, and reversible manual fallback at every step.
4. **Strict Separation of MVP vs. 2.0:** Keep v1.0 fully functional as the production-verified core while layering 2.0 capabilities behind clean interfaces.

---

## 2. MVP (v1.0) vs. BoloForm 2.0 Scope Boundary

| Capability | BoloForm v1.0 (Current Verified Baseline) | BoloForm 2.0 (Target Evolution) |
| :--- | :--- | :--- |
| **Entry Point** | Manual tap on Home → Language → Form Selection | Conversational intent discovery (*"I need pension"*) + preserved manual cards |
| **Field Extraction** | `DeterministicExtractor` (`extractor.py`) for name, age, phone, income, district, address, symptoms | Structured 5-part pipeline separating raw transcript, extracted value, validation, confidence, and confirmation; adds mandal, dates, account numbers, filler stripping |
| **Voice Confirmation** | `detect_intent` handles `yes`, `no`, `skip` + touch `✓`/`✕` buttons | Full spoken commands (`yes`, `no`, `repeat`, `correct`, `change <field>`) via push-to-talk + preserved touch buttons |
| **Document Assistance** | None (voice/manual entry only) | Camera permission → capture sample passbook/utility bill → OCR highlight + read-aloud confirmation → discard raw image |
| **Aadhaar Handling** | Not collected | **Deferred / Separate Compliance Track:** Never plain OCR; requires UIDAI Secure QR RSA verification & OVSE rules |
| **Languages** | 3 verified (`te-IN`, `hi-IN`, `en-IN`); 8 planned in `LANGUAGE_REGISTRY` | 6-dimension capability gating (STT, TTS, number words, field extraction, confirmation phrases, E2E test pass) before enabling Tamil, Kannada, Malayalam, etc. |
| **AI Providers** | Sarvam Saaras v4 + Bulbul v4 Flash + Offline Demo Mock | Same Sarvam ecosystem (`saaras:v4`, `bulbul:v4-flash`, optional `sarvam-30b` / Sarvam Document AI) — **zero external LLM bloat**, Demo Mode always intact |

---

## 3. Target Citizen User Journeys in 2.0

### Journey A: Natural-Language Service Discovery
1. Elderly citizen opens BoloForm and taps **"Speak What You Need"** (or taps Language/Form cards directly).
2. Citizen says in Telugu: *"మా అమ్మకు వృద్ధాప్య పెన్షన్ దరఖాస్తు చేయాలి"* (*"I need to apply for old-age pension for my mother"*).
3. Service Discovery classifies intent → `pension` with high confidence, confirms aloud: *"మీరు వృద్ధాప్య పెన్షన్ దరఖాస్తు ప్రారంభించాలనుకుంటున్నారా?"* (*"Would you like to start the Pension Application?"*), and enters the verified `ConversationEngine` flow.
4. If the citizen asks for an unsupported service (e.g., *"driving license"*), BoloForm clearly states it is not yet supported and lists available services without hallucinating forms or rules.

### Journey B: Voice-First Confirmation & Correction
1. Assistant asks: *"మీ వయస్సు ఎంత?"*
2. Citizen replies via push-to-talk: *"అరవై ఏడు సంవత్సరాలు అండి, ఇంకేమీ లేదు"*.
3. Extraction strips conversational filler (*"అండి, ఇంకేమీ లేదు"*), parses `67`, validates range (`18–120`), and reads back: *"మీ వయస్సు 67 అని విన్నాను. ఇది సరైనదేనా?"*
4. Citizen can say **"అవును"** (*Yes*), **"కాదు"** (*No*), **"మళ్ళీ చెప్పండి"** (*Repeat*), or **"పేరు మార్చండి"** (*Change name*) — or tap the large `✓` / `✕` / `🔊 Repeat` buttons.

### Journey C: Assisted Document Scanning (Sample Bank Passbook / Utility Bill)
1. On a form step or from Home (*"Help me read a document"*), BoloForm explains clearly why it needs the camera and requests permission.
2. Citizen photographs a **sample bank passbook** inside an on-screen alignment frame.
3. Backend OCR detects field bounding boxes (Account Number, IFSC, Holder Name, Branch Address), highlights each box on the captured preview, and **reads each field aloud** for explicit confirmation.
4. Once extracted fields are confirmed (or cancelled), the **raw image is immediately discarded** from memory/temp storage.
5. **Aadhaar Exclusion Rule:** If a user attempts to scan an Aadhaar card, BoloForm displays a clear notice that plain camera OCR does not verify Aadhaar and keeps Aadhaar excluded until UIDAI Secure QR cryptographic verification is implemented.

---

## 4. Accessibility & UX Evolution Goals

- **Conversational Home Screen:** Keep the calm white/teal/blue palette (`#0F766E`, `#0F4C81`), single primary action, optional voice intent prompt, and clear contextual icons/illustrations for Pension, Hospital OPD, and Document Help—never decorative dashboards or clutter.
- **Push-to-Talk Safety:** Preserve explicit tap-to-start / tap-to-stop microphone control with visual listening pulse and `28s` cap; never run always-on background hotword capture (protects battery, rural bandwidth, and citizen privacy).
- **Zero-Key Demo Mode Continuity:** Every 2.0 capability (intent discovery, spoken confirmation, OCR passbook demo) must ship with realistic offline demo samples so hackathons, judges, and local testing require zero paid API keys.
