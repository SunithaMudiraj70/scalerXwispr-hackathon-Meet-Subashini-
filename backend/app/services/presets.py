"""Active guided service workflows beyond static forms: Bank Account Opening, Appointment Booking, and Customer Grievance Desk."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import CustomFormFieldSpec, CustomFormSchema


@dataclass(frozen=True)
class GuidedWorkflowPreset:
    workflow_id: str
    category: str
    badge: str
    titles: dict[str, str]
    descriptions: dict[str, str]
    confirm_prompts: dict[str, str]
    tips: dict[str, list[str]]
    fields: tuple[dict, ...]


_GUIDED_PRESETS: dict[str, GuidedWorkflowPreset] = {
    "bank_account": GuidedWorkflowPreset(
        workflow_id="bank_account",
        category="Financial Inclusion & KYC",
        badge="Account Opening · ~3 min",
        titles={
            "en-IN": "Bank Account Opening Desk (Savings / Jan Dhan)",
            "te-IN": "బ్యాంక్ ఖాతా ప్రారంభ సహాయం (సేవింగ్స్ / జన్ ధన్)",
            "hi-IN": "बैंक खाता खोलने की सेवा (बचत / जन धन)",
        },
        descriptions={
            "en-IN": "Voice-guided KYC & bank account preparation.",
            "te-IN": "బ్యాంక్ ఖాతా & KYC వివరాల సహాయం.",
            "hi-IN": "बैंक खाता व KYC तैयारी सहायता।",
        },
        confirm_prompts={
            "en-IN": "I understand you want to open a bank account. Would you like to start our step-by-step Bank Account Opening Desk?",
            "te-IN": "మీరు బ్యాంక్ ఖాతా తెరవాలని అర్థమైంది. దశలవారీ బ్యాంక్ ఖాతా ప్రారంభ సహాయం మొదలుపెట్టాలా?",
            "hi-IN": "समझ गया, आप बैंक खाता खोलना चाहते हैं। क्या हम बैंक खाता खोलने की गाइडेड सेवा शुरू करें?",
        },
        tips={
            "en-IN": [
                "Bring 2 passport-size photos and 1 ID/Address document (you can show it to Subashini's live camera anytime).",
                "Zero-balance BSBDA / Jan Dhan accounts do not require any minimum initial balance.",
                "Never share your future Debit/ATM PIN or netbanking password by voice or on paper.",
            ],
            "te-IN": [
                "2 పాస్‌పోర్ట్ ఫోటోలు మరియు 1 గుర్తింపు/చిరునామా పత్రం తీసుకెళ్లండి (లైవ్ కెమెరాలో చూపించి వివరాలు నింపవచ్చు).",
                "జీరో-బ్యాలెన్స్ జన్ ధన్ ఖాతాకు కనీస డిపాజిట్ అవసరం లేదు.",
                "డెబిట్/ఏటీఎం పిన్ లేదా పాస్‌వర్డ్ ఎప్పుడూ చెప్పవద్దు లేదా వ్రాయవద్దు.",
            ],
            "hi-IN": [
                "2 पासपोर्ट फोटो और 1 पहचान/पता दस्तावेज़ साथ रखें (आप इसे लाइव कैमरे पर दिखाकर जानकारी भर सकते हैं)।",
                "जीरो-बैलेंस जन धन खाते में न्यूनतम बैलेंस की आवश्यकता नहीं होती।",
                "अपना डेबिट/एटीएम पिन या पासवर्ड कभी किसी को न बताएं।",
            ],
        },
        fields=(
            {
                "name": "full_name",
                "kind": "text",
                "labels": {"en-IN": "Applicant Full Name", "te-IN": "దరఖాస్తుదారుని పూర్తి పేరు", "hi-IN": "आवेदक का पूरा नाम"},
                "questions": {"en-IN": "What is your full legal name for the bank account?", "te-IN": "బ్యాంక్ ఖాతా కోసం మీ పూర్తి పేరు చెప్పండి.", "hi-IN": "बैंक खाते के लिए आपका पूरा नाम क्या है?"},
            },
            {
                "name": "account_type",
                "kind": "text",
                "labels": {"en-IN": "Account Type (Savings / Jan Dhan / Senior)", "te-IN": "ఖాతా రకం (సేవింగ్స్ / జన్ ధన్ / సీనియర్)", "hi-IN": "खाते का प्रकार (बचत / जन धन / सीनियर)"},
                "questions": {"en-IN": "Which account do you want to open: Savings, Jan Dhan Zero-Balance, or Senior Citizen?", "te-IN": "మీరు ఏ ఖాతా తెరవాలి అనుకుంటున్నారు: సేవింగ్స్, జన్ ధన్ జీరో బ్యాలెన్స్ లేదా సీనియర్ సిటిజన్?", "hi-IN": "आप कौन सा खाता खोलना चाहते हैं: बचत, जन धन जीरो बैलेंस या सीनियर सिटीजन?"},
            },
            {
                "name": "father_spouse_name",
                "kind": "text",
                "labels": {"en-IN": "Father / Spouse Name", "te-IN": "తండ్రి / జీవిత భాగస్వామి పేరు", "hi-IN": "पिता / जीवनसाथी का नाम"},
                "questions": {"en-IN": "Please tell me your father's or spouse's name.", "te-IN": "మీ తండ్రి లేదా జీవిత భాగస్వామి పేరు చెప్పండి.", "hi-IN": "कृपया अपने पिता या जीवनसाथी का नाम बताएं।"},
            },
            {
                "name": "dob_or_age",
                "kind": "text",
                "labels": {"en-IN": "Date of Birth / Age", "te-IN": "పుట్టిన తేదీ / వయస్సు", "hi-IN": "जन्म तिथि / आयु"},
                "questions": {"en-IN": "What is your date of birth or completed age?", "te-IN": "మీ పుట్టిన తేదీ లేదా వయస్సు ఎంత?", "hi-IN": "आपकी जन्म तिथि या आयु क्या है?"},
            },
            {
                "name": "contact_number",
                "kind": "phone",
                "labels": {"en-IN": "Mobile Number for SMS Alerts", "te-IN": "మొబైల్ నంబర్ (SMS అలర్ట్స్)", "hi-IN": "मोबाइल नंबर (SMS अलर्ट)"},
                "questions": {"en-IN": "Please say the 10-digit mobile number to link with this account.", "te-IN": "ఖాతాకు లింక్ చేయాల్సిన 10 అంకెల మొబైల్ నంబర్ చెప్పండి.", "hi-IN": "खाते से जोड़ने के लिए 10 अंकों का मोबाइल नंबर बताएं।"},
            },
            {
                "name": "address",
                "kind": "address",
                "labels": {"en-IN": "Residential Address", "te-IN": "నివాస చిరునామా", "hi-IN": "निवास का पता"},
                "questions": {"en-IN": "Please tell me your full current residential address.", "te-IN": "మీ ప్రస్తుత పూర్తి చిరునామా చెప్పండి.", "hi-IN": "कृपया अपना पूरा वर्तमान पता बताएं।"},
            },
            {
                "name": "nominee_name",
                "kind": "text",
                "labels": {"en-IN": "Nominee Name & Relationship", "te-IN": "నామినీ పేరు మరియు సంబంధం", "hi-IN": "नॉमिनी का नाम और संबंध"},
                "questions": {"en-IN": "Who should be the nominee on this account (name and relationship)?", "te-IN": "ఈ ఖాతాకు నామినీ ఎవరు (పేరు మరియు సంబంధం చెప్పండి)?", "hi-IN": "इस खाते के लिए नॉमिनी कौन होगा (नाम और रिश्ता बताएं)?"},
            },
        ),
    ),
    "appointment": GuidedWorkflowPreset(
        workflow_id="appointment",
        category="Appointments & Queue Assist",
        badge="Booking & Slots · ~2 min",
        titles={
            "en-IN": "Service / Hospital Appointment Booking Assistant",
            "te-IN": "సేవ / ఆసుపత్రి అపాయింట్‌మెంట్ బుకింగ్ సహాయం",
            "hi-IN": "सेवा / अस्पताल अपॉइंटमेंट बुकिंग सहायता",
        },
        descriptions={
            "en-IN": "Book hospital OPD, bank, or counter slots cleanly.",
            "te-IN": "ఆసుపత్రి లేదా సేవా కౌంటర్ స్లాట్ బుకింగ్ సహాయం.",
            "hi-IN": "अस्पताल या सेवा केंद्र अपॉइंटमेंट स्लॉट सहायता।",
        },
        confirm_prompts={
            "en-IN": "I hear you want to book an appointment or slot. Shall we prepare your Appointment Booking Request?",
            "te-IN": "మీకు అపాయింట్‌మెంట్ లేదా టోకెన్ బుకింగ్ కావాలని అర్థమైంది. అపాయింట్‌మెంట్ అభ్యర్థన మొదలుపెట్టాలా?",
            "hi-IN": "समझ गया, आप अपॉइंटमेंट या स्लॉट बुक करना चाहते हैं। क्या हम अपॉइंटमेंट बुकिंग सहायता शुरू करें?",
        },
        tips={
            "en-IN": [
                "Arrive 20 minutes early: most hospital OPD and citizen Seva counters close walk-in token issue 30 mins before lunch.",
                "Carry original ID & any previous slip — you can scan your referral slip in live camera to explain the department/date.",
                "Keep a backup afternoon slot in case morning quota is full.",
            ],
            "te-IN": [
                "కౌంటర్ సమయానికి 20 నిమిషాలు ముందుగా చేరుకోండి — మధ్యాహ్న భోజనం ముందు టోకెన్లు త్వరగా ముగుస్తాయి.",
                "పాత స్లిప్ లేదా డాక్యుమెంట్ ఉంటే లైవ్ కెమెరాలో చూపించి డిపార్ట్‌మెంట్/తేదీ తెలుసుకోండి.",
                "ఉదయం స్లాట్ నిండితే మధ్యాహ్నం ప్రత్యామ్నాయ సమయం సిద్ధంగా ఉంచుకోండి.",
            ],
            "hi-IN": [
                "स्लॉट समय से 20 मिनट पहले पहुंचें — कई OPD और सेवा केंद्र लंच से पहले टोकन बंद कर देते हैं।",
                "पुरानी पर्ची या रेफरल को लाइव कैमरे पर दिखाकर तारीख और विभाग समझ सकते हैं।",
                "सुबह की कतार भरने पर दोपहर का वैकल्पिक समय भी चुनकर रखें।",
            ],
        },
        fields=(
            {
                "name": "full_name",
                "kind": "text",
                "labels": {"en-IN": "Applicant / Visitor Name", "te-IN": "దరఖాస్తుదారుని పేరు", "hi-IN": "आवेदक का नाम"},
                "questions": {"en-IN": "Who is this appointment for? Please say the full name.", "te-IN": "ఈ అపాయింట్‌మెంట్ ఎవరి పేరుపై కావాలి?", "hi-IN": "यह अपॉइंटमेंट किसके नाम से बुक करना है?"},
            },
            {
                "name": "service_department",
                "kind": "text",
                "labels": {"en-IN": "Department / Counter (Hospital OPD, Bank KYC, Ration, Aadhaar)", "te-IN": "విభాగం / కార్యాలయం (ఆసుపత్రి, బ్యాంక్, ఆధార్ కేంద్రం)", "hi-IN": "विभाग / काउंटर (अस्पताल, बैंक, सेवा केंद्र)"},
                "questions": {"en-IN": "Which office or department is the appointment for (for example Hospital OPD, Bank Branch, or Seva Kendra)?", "te-IN": "మీ అపాయింట్‌మెంట్ ఏ కార్యాలయం లేదా విభాగం కోసం (ఆసుపత్రి OPD, బ్యాంక్, లేదా సేవా కేంద్రం)?", "hi-IN": "यह अपॉइंटमेंट किस विभाग या केंद्र के लिए है (जैसे अस्पताल OPD, बैंक, या सेवा केंद्र)?"},
            },
            {
                "name": "preferred_date",
                "kind": "date",
                "labels": {"en-IN": "Preferred Appointment Date", "te-IN": "కోరుకున్న తేదీ", "hi-IN": "पसंदीदा तारीख"},
                "questions": {"en-IN": "Which date would you like the appointment (you can say tomorrow or a specific date)?", "te-IN": "మీకు ఏ తేదీన అపాయింట్‌మెంట్ కావాలి?", "hi-IN": "आपको किस तारीख को अपॉइंटमेंट चाहिए?"},
            },
            {
                "name": "preferred_slot",
                "kind": "text",
                "labels": {"en-IN": "Preferred Time Slot (Morning / Afternoon)", "te-IN": "సమయం (ఉదయం / మధ్యాహ్నం)", "hi-IN": "पसंदीदा समय (सुबह / दोपहर)"},
                "questions": {"en-IN": "Do you prefer a Morning slot (9 AM to 12 PM) or Afternoon slot (2 PM to 5 PM)?", "te-IN": "మీకు ఉదయం (9–12) లేదా మధ్యాహ్నం (2–5) సమయం సౌకర్యంగా ఉంటుందా?", "hi-IN": "आपको सुबह (9 से 12) या दोपहर (2 से 5) का कौन सा समय ठीक रहेगा?"},
            },
            {
                "name": "contact_number",
                "kind": "phone",
                "labels": {"en-IN": "Mobile Number for Slot Confirmation", "te-IN": "మొబైల్ నంబర్", "hi-IN": "मोबाइल नंबर"},
                "questions": {"en-IN": "Please share your 10-digit mobile number for queue or slot alerts.", "te-IN": "టోకెన్ సమాచారం కోసం మీ 10 అంకెల మొబైల్ నంబర్ చెప్పండి.", "hi-IN": "टोकन सूचना के लिए अपना 10 अंकों का मोबाइल नंबर बताएं।"},
            },
            {
                "name": "visit_purpose",
                "kind": "text",
                "labels": {"en-IN": "Purpose / Special Assistance Needed (Wheelchair, Senior Queue)", "te-IN": "వచ్చే కారణం / ప్రత్యేక సహాయం", "hi-IN": "आने का कारण / विशेष सहायता"},
                "questions": {"en-IN": "Briefly tell me your purpose of visit and if you need senior-citizen or wheelchair support.", "te-IN": "మీరు వెళ్లే పని గురించి మరియు సీనియర్ సిటిజన్/వీల్‌చైర్ సహాయం అవసరమైతే చెప్పండి.", "hi-IN": "आने का कारण बताएं और यदि वरिष्ठ नागरिक या व्हीलचेयर सहायता चाहिए तो वह भी बताएं।"},
            },
        ),
    ),
    "grievance": GuidedWorkflowPreset(
        workflow_id="grievance",
        category="Citizen & Customer Grievance Desk",
        badge="Grievance & Escalation · ~3 min",
        titles={
            "en-IN": "Customer Grievance & Service Complaint Desk",
            "te-IN": "కస్టమర్ ఫిర్యాదు మరియు సేవా సమస్య సహాయ కేంద్రం",
            "hi-IN": "ग्राहक शिकायत एवं सेवा सहायता डेस्क",
        },
        descriptions={
            "en-IN": "Log customer complaints & consult our available experts.",
            "te-IN": "కస్టమర్ ఫిర్యాదు నమోదు & నిపుణుల సంప్రదింపు.",
            "hi-IN": "ग्राहक शिकायत दर्ज करें व विशेषज्ञ सहायता पाएं।",
        },
        confirm_prompts={
            "en-IN": "I hear you want to raise a customer grievance or complaint. Shall we prepare an official Grievance Petition together?",
            "te-IN": "మీకు సేవా లోపం లేదా ఫిర్యాదు నమోదు చేయాలని అర్థమైంది. అధికారిక ఫిర్యాదు పత్రాన్ని వాయిస్ ద్వారా సిద్ధం చేద్దామా?",
            "hi-IN": "समझ गया, आप कोई शिकायत या सेवा समस्या दर्ज करना चाहते हैं। क्या हम आधिकारिक शिकायत पत्र तैयार करें?",
        },
        tips={
            "en-IN": [
                "Include any receipt/reference number and exact incident date so the grievance desk cannot reject it as incomplete.",
                "Keep a copy of the generated Subashini Grievance PDF and ask for a dated acknowledgement stamp at the counter.",
                "Never include Debit/ATM PINs or netbanking passwords inside a bank complaint.",
            ],
            "te-IN": [
                "ఫిర్యాదు తిరస్కరణ కాకుండా ఉండటానికి రిఫరెన్స్/రసీదు నంబర్ మరియు తేదీ తప్పకుండా పేర్కొనండి.",
                "డౌన్‌లోడ్ చేసిన Subashini ఫిర్యాదు PDF ను ఇచ్చి కౌంటర్ వద్ద రసీదు స్టాంప్ తీసుకోండి.",
                "బ్యాంక్ ఫిర్యాదులో డెబిట్/ఏటీఎం పిన్ లేదా పాస్‌వర్డ్ ఎప్పుడూ చెప్పవద్దు.",
            ],
            "hi-IN": [
                "शिकायत दर्ज करते समय रसीद/रेफरेंस नंबर और घटना की तारीख अवश्य बताएं ताकि आवेदन अस्वीकार न हो।",
                "डाउनलोड की गई Subashini शिकायत PDF जमा कर काउंटर से पावती (रसीद) मुहर जरूर लें।",
                "बैंक शिकायत में कभी भी डेबिट पिन या पासवर्ड न लिखें।",
            ],
        },
        fields=(
            {
                "name": "full_name",
                "kind": "text",
                "labels": {"en-IN": "Complainant Full Name", "te-IN": "ఫిర్యాదుదారుని పూర్తి పేరు", "hi-IN": "शिकायतकर्ता का पूरा नाम"},
                "questions": {"en-IN": "Please tell me your full name.", "te-IN": "దయచేసి మీ పూర్తి పేరు చెప్పండి.", "hi-IN": "कृपया अपना पूरा नाम बताएं।"},
            },
            {
                "name": "contact_number",
                "kind": "phone",
                "labels": {"en-IN": "Mobile Number for Escalation Callback", "te-IN": "ఫోన్ నంబర్ (అధికారుల సంప్రదింపు కోసం)", "hi-IN": "संपर्क मोबाइल नंबर"},
                "questions": {"en-IN": "What 10-digit mobile number should the department call you back on?", "te-IN": "మీ సమస్య పరిష్కారం కోసం ఏ 10 అంకెల నంబర్‌కు కాల్ చేయాలి?", "hi-IN": "विभाग से कॉल या अपडेट के लिए आपका 10 अंकों का मोबाइल नंबर क्या है?"},
            },
            {
                "name": "service_sector",
                "kind": "text",
                "labels": {"en-IN": "Department / Company / Bank Branch Name", "te-IN": "విభాగం / సంస్థ / బ్యాంక్ బ్రాంచ్ పేరు", "hi-IN": "विभाग / कंपनी / बैंक शाखा का नाम"},
                "questions": {"en-IN": "Which bank, office, or company is this complaint against?", "te-IN": "ఈ ఫిర్యాదు ఏ బ్యాంక్, ఆఫీసు లేదా సంస్థపై ఉంది?", "hi-IN": "यह शिकायत किस बैंक, विभाग या कंपनी के विरुद्ध है?"},
            },
            {
                "name": "incident_date",
                "kind": "text",
                "labels": {"en-IN": "Incident Date & Reference / Receipt No. (if any)", "te-IN": "సంఘటన తేదీ & రిఫరెన్స్ నంబర్", "hi-IN": "घटना की तारीख और रसीद नंबर (यदि हो)"},
                "questions": {"en-IN": "When did this issue happen, and do you have any complaint or receipt number?", "te-IN": "ఈ సమస్య ఎప్పుడు జరిగింది? ఏదైనా రసీదు లేదా రిఫరెన్స్ నంబర్ ఉందా?", "hi-IN": "यह समस्या कब हुई थी और क्या कोई रसीद या रेफरेंस नंबर है?"},
            },
            {
                "name": "issue_summary",
                "kind": "text",
                "labels": {"en-IN": "Clear Description of Issue", "te-IN": "సమస్య పూర్తి వివరణ", "hi-IN": "समस्या का पूरा विवरण"},
                "questions": {"en-IN": "Please explain in your own words what problem you faced.", "te-IN": "మీకు జరిగిన అసలు సమస్య ఏమిటో మీ మాటల్లో స్పష్టంగా చెప్పండి.", "hi-IN": "कृपया अपने शब्दों में बताएं कि आपको क्या परेशानी हुई।"},
            },
            {
                "name": "expected_resolution",
                "kind": "text",
                "labels": {"en-IN": "Requested Action / Resolution", "te-IN": "మీరు కోరుతున్న పరిష్కారం", "hi-IN": "आप क्या समाधान चाहते हैं"},
                "questions": {"en-IN": "What resolution or action do you want from the office (for example refund, activation, or status update)?", "te-IN": "మీరు కార్యాలయం నుండి ఏ పరిష్కారం కోరుకుంటున్నారు (ఉదాహరణకు రీఫండ్, ఖాతా పునరుద్ధరణ లేదా పెన్షన్ విడుదల)?", "hi-IN": "आप कार्यालय से क्या समाधान चाहते हैं (जैसे रिफंड, खाता चालू करना, या पेंशन जारी करना)?"},
            },
        ),
    ),
}

_WORKFLOW_KEYWORDS: dict[str, tuple[str, ...]] = {
    "bank_account": (
        "open bank account",
        "open a bank account",
        "new bank account",
        "bank account",
        "savings account",
        "jan dhan",
        "zero balance account",
        "account opening",
        "khata",
        "బ్యాంక్ ఖాతా",
        "బ్యాంకు ఖాతా",
        "కొత్త ఖాతా",
        "खाता खुलवाना",
        "खाता खोलना",
        "बैंक खाता",
        "जन धन",
    ),
    "appointment": (
        "book appointment",
        "book an appointment",
        "appointment booking",
        "schedule appointment",
        "slot booking",
        "token booking",
        "doctor appointment",
        "appointment",
        "అపాయింట్‌మెంట్",
        "అపాయింట్మెంట్",
        "స్లాట్ బుకింగ్",
        "టోకెన్",
        "अपॉइंटमेंट",
        "स्लॉट बुक",
        "बुकिंग",
    ),
    "grievance": (
        "customer grievance",
        "file grievance",
        "grievance",
        "lodge complaint",
        "file complaint",
        "customer complaint",
        "complaint",
        "service problem",
        "pending issue",
        "escalation",
        "ఫిర్యాదు",
        "కస్టమర్ సమస్య",
        "గ్రీవెన్స్",
        "शिकायत",
        "कस्टमर शिकायत",
        "समस्या दर्ज",
    ),
}


def build_preset_schema(workflow_id: str, language_code: str) -> CustomFormSchema:
    preset = _GUIDED_PRESETS[workflow_id]
    lang = language_code if language_code in ("en-IN", "te-IN", "hi-IN") else "en-IN"
    fields = [
        CustomFormFieldSpec(
            name=f["name"],
            label=f["labels"].get(lang, f["labels"]["en-IN"]),
            question=f["questions"].get(lang, f["questions"]["en-IN"]),
            field_kind=f["kind"],
            required=True,
        )
        for f in preset.fields
    ]
    return CustomFormSchema(
        title=preset.titles.get(lang, preset.titles["en-IN"]),
        description=preset.descriptions.get(lang, preset.descriptions["en-IN"]),
        fields=fields,
    )


def get_guided_workflow(workflow_id: str, language_code: str) -> dict | None:
    preset = _GUIDED_PRESETS.get(workflow_id)
    if not preset:
        return None
    lang = language_code if language_code in ("en-IN", "te-IN", "hi-IN") else "en-IN"
    return {
        "workflow_id": preset.workflow_id,
        "category": preset.category,
        "badge": preset.badge,
        "title": preset.titles.get(lang, preset.titles["en-IN"]),
        "description": preset.descriptions.get(lang, preset.descriptions["en-IN"]),
        "confirm_prompt": preset.confirm_prompts.get(lang, preset.confirm_prompts["en-IN"]),
        "tips": preset.tips.get(lang, preset.tips["en-IN"]),
        "custom_schema": build_preset_schema(workflow_id, language_code),
    }


def list_guided_workflows(language_code: str = "en-IN") -> list[dict]:
    return [get_guided_workflow(wid, language_code) for wid in _GUIDED_PRESETS]  # type: ignore[misc]


def build_service_intake_schema(language_code: str, requested_topic: str = "") -> CustomFormSchema:
    """Create a structured Customer Service & Grievance intake form for any unlisted request."""
    lang = language_code if language_code in ("en-IN", "te-IN", "hi-IN") else "en-IN"
    titles = {
        "en-IN": "Customer Service & Grievance Request",
        "te-IN": "కస్టమర్ సేవ & ఫిర్యాదు అభ్యర్థన",
        "hi-IN": "ग्राहक सेवा एवं शिकायत अनुरोध",
    }
    descs = {
        "en-IN": "Collects your details so our available specialists can assist you.",
        "te-IN": "అందుబాటులో ఉన్న మా నిపుణులు మీకు సహాయం చేయడానికి వివరాలు సేకరిస్తుంది.",
        "hi-IN": "हमारे उपलब्ध विशेषज्ञ आपकी सहायता कर सकें इसके लिए विवरण एकत्र करता है।",
    }
    topic_hint = f" ({requested_topic.strip()[:80]})" if requested_topic and requested_topic.strip() else ""
    fields = [
        CustomFormFieldSpec(
            name="requested_service",
            label={
                "en-IN": "Service / Request Needed",
                "te-IN": "కావాల్సిన సేవ / సమస్య",
                "hi-IN": "आवश्यक सेवा / अनुरोध",
            }[lang],
            question={
                "en-IN": f"Please confirm or clarify the service you need{topic_hint}.",
                "te-IN": f"మీకు కావాల్సిన సేవను నిర్ధారించండి లేదా వివరించండి{topic_hint}.",
                "hi-IN": f"कृपया अपनी आवश्यक सेवा की पुष्टि करें या बताएं{topic_hint}।",
            }[lang],
            field_kind="text",
            required=True,
        ),
        CustomFormFieldSpec(
            name="full_name",
            label={"en-IN": "Full Name", "te-IN": "పూర్తి పేరు", "hi-IN": "पूरा नाम"}[lang],
            question={
                "en-IN": "Please tell me your full name.",
                "te-IN": "దయచేసి మీ పూర్తి పేరు చెప్పండి.",
                "hi-IN": "कृपया अपना पूरा नाम बताएं।",
            }[lang],
            field_kind="text",
            required=True,
        ),
        CustomFormFieldSpec(
            name="contact_number",
            label={"en-IN": "Mobile Number", "te-IN": "మొబైల్ నంబర్", "hi-IN": "मोबाइल नंबर"}[lang],
            question={
                "en-IN": "What 10-digit mobile number can our team reach you on?",
                "te-IN": "మా బృందం మిమ్మల్ని సంప్రదించడానికి 10 అంకెల మొబైల్ నంబర్ చెప్పండి.",
                "hi-IN": "हमारी टीम किस 10 अंकों के मोबाइल नंबर पर आपसे संपर्क करे?",
            }[lang],
            field_kind="phone",
            required=True,
        ),
        CustomFormFieldSpec(
            name="service_details",
            label={
                "en-IN": "Details & Branch / Locality",
                "te-IN": "వివరాలు & ప్రాంతం / కార్యాలయం",
                "hi-IN": "विवरण एवं क्षेत्र / कार्यालय",
            }[lang],
            question={
                "en-IN": "Please share any helpful details or location so our experts can handle your request.",
                "te-IN": "మా నిపుణులు త్వరగా సహాయం చేయడానికి మీ ప్రాంతం మరియు అదనపు వివరాలు చెప్పండి.",
                "hi-IN": "ताकि हमारे विशेषज्ञ आपकी सेवा सुनिश्चित कर सकें, कृपया स्थान और विवरण बताएं।",
            }[lang],
            field_kind="text",
            required=True,
        ),
    ]
    return CustomFormSchema(
        title=titles[lang],
        description=descs[lang],
        fields=fields,
    )


def detect_guided_workflow(transcript: str, language_code: str = "en-IN") -> dict | None:
    """Match spoken/typed requests for Bank Account Opening, Appointment Booking, or Grievance Desk."""
    clean = re.sub(r"\s+", " ", (transcript or "").strip()).lower()
    if not clean:
        return None
    # Preserve existing safety boundary for pure loan/unsupported inquiries
    if "bank loan" in clean or "loan" in clean:
        return None

    for wid, keywords in _WORKFLOW_KEYWORDS.items():
        for kw in keywords:
            if kw.isascii():
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", clean):
                    return get_guided_workflow(wid, language_code)
            elif kw in clean:
                return get_guided_workflow(wid, language_code)
    return None
