# BoloForm Hackathon Demo Script (3 Minutes)

## Setup Check
Start the app with:
```powershell
docker compose up --build
```
Open `http://localhost:3000`. Note the **Demo Mode (No API Key Needed)** badge in the top bar.

## Walkthrough

1. **Home Screen (0:00 – 0:20)**
   - Highlight the large typography, calm white/teal accessible layout, and tagline: *"Speak naturally. Complete forms independently."*
   - Click **Start Filling a Form →**.

2. **Language Selection (0:20 – 0:35)**
   - Point out native script labels: **తెలుగు (Telugu)**, **हिन्दी (Hindi)**, **English**.
   - Show the **Expansion Languages** panel demonstrating separate STT/TTS verification tracking (never falsely claiming unverified languages are ready).
   - Select **తెలుగు (Telugu)**.

3. **Form Selection (0:35 – 0:45)**
   - Show the two citizen forms: **Pension Application** and **Hospital Registration**.
   - Click **Start This Form →** on **Pension Application**.

4. **One-Question-at-a-Time Voice Conversation (0:45 – 2:00)**
   - Question 1: `"మీ పూర్తి పేరు ఏమిటి?"`
   - Tap the sample utterance **`"నా పేరు లక్ష్మి దేవి."`** (or speak into mic).
   - Show recognized text + confirmation prompt: `"మీ పేరు లక్ష్మి దేవి అని విన్నాను. ఇది సరైనదేనా?"`
   - Click **✓ అవును. (Correct)** -> automatically advances to `"మీ వయస్సు ఎంత?"`.
   - Click **🔊 Test Noisy/Unclear Input** to demonstrate that low-confidence audio (`0.35`) is marked uncertain and **never** auto-confirmed.
   - Complete the remaining fields (Age `67`, Address, District, Monthly Income `2500`, Contact Number `9848012345`).
   - Show inline editing on any field in **Captured Form Fields** without restarting the form.

5. **Review, Confirmation & PDF Export (2:00 – 3:00)**
   - On the **Review & Download Form** screen, show all extracted values alongside original spoken transcripts.
   - Point out the explicit user confirmation checkbox (PDF button stays disabled until checked and all required fields are valid).
   - Check the box, click **Generate Verified PDF**, download the PDF (showing the `DEMO MODE DOCUMENT` banner and non-auto-submission notice), and also click **Export JSON**.
