"""Form schemas, field metadata, and multilingual prompts for Telugu, Hindi, and English."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.forms.locales import (
    FIELD_CONFIRM_TEMPLATES_EXTRA,
    FIELD_LABELS_EXTRA,
    FIELD_QUESTIONS_EXTRA,
    FIELD_SAMPLES_EXTRA,
    FORM_DESCRIPTIONS_EXTRA,
    FORM_TITLES_EXTRA,
    UI_MESSAGES_EXTRA,
)
from app.models import CustomFormSchema, FieldData, FieldStatus, FormType


@dataclass(frozen=True)
class FieldDefinition:
    name: str
    required: bool
    labels: dict[str, str]
    questions: dict[str, str]
    confirm_templates: dict[str, str]
    sample_utterances: dict[str, str]
    is_user_reported_symptom: bool = False
    explanations: dict[str, str] = field(default_factory=dict)


DEFAULT_FIELD_EXPLANATIONS: dict[str, dict[str, str]] = {
    "full_name": {
        "te-IN": "ఇక్కడ దరఖాస్తుదారు లేదా రోగి పూర్తి పేరు చెప్పాలి (రేషన్ కార్డు లేదా ఐడీ పత్రంపై ఉన్న పేరులాగే). అధికారిక నియమాలు మారవచ్చు కాబట్టి కౌంటర్ అధికారి వద్ద నిర్ధారించుకోండి.",
        "hi-IN": "यहाँ आवेदक या रोगी का पूरा नाम बताना है (जैसे आपके पहचान पत्र या राशन कार्ड पर लिखा है)। आधिकारिक योजना नियम अलग हो सकते हैं, कृपया काउंटर पर सत्यापित करें।",
        "en-IN": "Give the citizen's or patient's full legal name as written on their ration card or official ID so records match. Official scheme rules may vary, so please verify at the office counter.",
    },
    "age": {
        "te-IN": "పూర్తయిన వయస్సు సంవత్సరాలలో చెప్పండి. ఖచ్చితమైన సంవత్సరం తెలియకపోతే మీ వోటర్ ఐడీ లేదా పత్రాన్ని లైవ్ కెమెరాలో చూపించండి. అధికారిక నియమాలను కౌంటర్‌లో నిర్ధారించుకోండి.",
        "hi-IN": "पूर्ण वर्षों में आयु बताएं। यदि सटीक वर्ष याद नहीं है तो आप लाइव कैमरे से पहचान पत्र दिखा सकते हैं। पात्रता के आधिकारिक नियम काउंटर पर जांचें।",
        "en-IN": "Share age in completed years. If you are unsure, you can hold an ID card up to the live camera and we can read it together. Official age eligibility rules should be verified with the office counter.",
    },
    "address": {
        "te-IN": "మీరు ప్రస్తుతం నివసిస్తున్న ఇంటి నంబర్, వీధి మరియు గ్రామం లేదా నగరం పేరు చెప్పండి. అద్దె ఇంట్లో ఉంటే కూడా ప్రస్తుతం నివసిస్తున్న చిరునామా చెప్పవచ్చు; కొన్ని పథకాలు నివాస రుజువు అడగవచ్చు కాబట్టి కౌంటర్‌లో అడగండి.",
        "hi-IN": "जहाँ आप अभी रहते हैं, उस घर का नंबर, गली और शहर या गाँव बताएं। यदि आप किराये के घर में रहते हैं, तो भी वर्तमान पता बता सकते हैं — कुछ योजनाओं में स्थायी पते का प्रमाण मांग सकते हैं, कृपया अधिकारी से जांच करें।",
        "en-IN": "Share the house number, street, and village or town where the citizen currently lives. Even if living in a rented house, you can give the current residential address where notices or follow-ups reach; official scheme rules for proof of residence vary, so please verify at the office.",
    },
    "district": {
        "te-IN": "మీ ఇల్లు లేదా ప్రస్తుత నివాసం ఏ జిల్లాలో ఉందో ఆ జిల్లా పేరు చెప్పండి. సరైన స్థానిక కార్యాలయానికి దరఖాస్తు పంపడానికి ఇది ఉపయోగపడుతుంది.",
        "hi-IN": "जिस जिले में आपका घर या वर्तमान निवास आता है उसका नाम बताएं, ताकि आवेदन सही स्थानीय कार्यालय तक जा सके।",
        "en-IN": "Tell us the administrative district where your home is located so the form is routed to the right local office. Check with your local counter if you moved recently.",
    },
    "monthly_income": {
        "te-IN": "నెలకు చేతికి వచ్చే అంచనా ఆదాయం రూపాయలలో చెప్పండి (ఉదాహరణకు ₹2,500 లేదా పని లేకపోతే 0). అధికారిక ఆదాయ పరిమితి నియమాలను సంబంధిత అధికారి వద్ద సరిచూసుకోండి.",
        "hi-IN": "अनुमानित मासिक पारिवारिक या व्यक्तिगत आय रुपये में बताएं (जैसे 2500, या कोई आय न हो तो 0)। सटीक पात्रता सीमा की पुष्टि आधिकारिक कार्यालय से करें।",
        "en-IN": "Give your approximate monthly income in Indian rupees (for example 2500, or 0 if no regular earnings). We do not decide eligibility — official income limits should be verified with the issuing authority.",
    },
    "contact_number": {
        "te-IN": "అప్లికేషన్ లేదా ఆసుపత్రి సమాచారం కోసం అందుబాటులో ఉండే 10 అంకెల మొబైల్ నంబర్ చెప్పండి — కుటుంబ సభ్యుల నంబర్ అయినా చెప్పవచ్చు.",
        "hi-IN": "10 अंकों का वह मोबाइल नंबर बताएं जिस पर कार्यालय या अस्पताल से संपर्क किया जा सके — आप परिवार के किसी सदस्य का नंबर भी दे सकते हैं।",
        "en-IN": "Provide a 10-digit mobile number where updates or clinic calls can reach you — a trusted family member's number is also fine.",
    },
    "reason_for_visit": {
        "te-IN": "ఆసుపత్రి లేదా క్లినిక్‌కు ఎందుకు వచ్చారో సాధారణ మాటల్లో చెప్పండి — ఉదాహరణకు జ్వరం, బీపీ చెకప్ లేదా మోకాళ్ల నొప్పి.",
        "hi-IN": "सरल शब्दों में बताएं कि आप क्लिनिक या अस्पताल क्यों आए हैं — जैसे बुखार, बीपी जांच या घुटने का दर्द।",
        "en-IN": "Simply explain in your own words why you are visiting the clinic — for example a routine BP checkup, fever, or medicine refill.",
    },
    "reported_symptoms": {
        "te-IN": "మీకు ఎన్ని రోజులుగా ఎలాంటి ఇబ్బంది ఉందో చెప్పండి. ఇది డాక్టర్ కోసం నోట్ మాత్రమే; వైద్య నిర్ధారణ కాదు.",
        "hi-IN": "बताएं कि आपको कितने दिनों से क्या परेशानी हो रही है। यह केवल डॉक्टर की सहायता के लिए नोट है, चिकित्सीय निदान नहीं।",
        "en-IN": "Share what discomfort you are feeling and since when. This is recorded only as patient-reported notes for the doctor, not a medical diagnosis.",
    },
}


def get_field_explanation(field_def: FieldDefinition, language_code: str = "en-IN") -> str:
    """Return a plain-language, non-prescriptive explanation of why a field is asked."""
    lang = language_code if language_code in ("te-IN", "hi-IN", "en-IN") else "en-IN"
    if field_def.explanations.get(lang):
        return field_def.explanations[lang]
    if field_def.explanations.get("en-IN"):
        return field_def.explanations["en-IN"]
    by_name = DEFAULT_FIELD_EXPLANATIONS.get(field_def.name)
    if by_name:
        return by_name.get(lang, by_name["en-IN"])
    lbl = field_def.labels.get(language_code) or field_def.labels.get("en-IN", field_def.name)
    generic = {
        "te-IN": f"ఈ ఫారంలో '{lbl}' విభాగాన్ని పూర్తి చేయడానికి మీ సమాచారం అడుగుతున్నాము. అధికారిక నియమాల కోసం కౌంటర్ అధికారిని సంప్రదించండి.",
        "hi-IN": f"इस फॉर्म में '{lbl}' भरने के लिए यह जानकारी पूछी जा रही है। सटीक आधिकारिक नियमों की जांच काउंटर पर करें।",
        "en-IN": f"This asks for '{lbl}' to fill that box on your form. Official rules for what proof or value applies can vary, so please verify at the counter.",
    }
    return generic.get(lang, generic["en-IN"])


@dataclass(frozen=True)
class FormDefinition:
    form_type: FormType
    titles: dict[str, str]
    descriptions: dict[str, str]
    fields: tuple[FieldDefinition, ...]


PENSION_FIELDS: tuple[FieldDefinition, ...] = (
    FieldDefinition(
        name="full_name",
        required=True,
        labels={
            "te-IN": "పూర్తి పేరు",
            "hi-IN": "पूरा नाम",
            "en-IN": "Full Name",
        },
        questions={
            "te-IN": "మీ పూర్తి పేరు ఏమిటి?",
            "hi-IN": "आपका पूरा नाम क्या है?",
            "en-IN": "What is your full name?",
        },
        confirm_templates={
            "te-IN": "మీ పేరు {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपका नाम {value} सुना। क्या यह सही है?",
            "en-IN": "I heard your name as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "నా పేరు లక్ష్మి దేవి.",
            "hi-IN": "मेरा नाम लक्ष्मी देवी है।",
            "en-IN": "My name is Lakshmi Devi.",
        },
    ),
    FieldDefinition(
        name="age",
        required=True,
        labels={
            "te-IN": "వయస్సు",
            "hi-IN": "उम्र",
            "en-IN": "Age",
        },
        questions={
            "te-IN": "మీ వయస్సు ఎంత?",
            "hi-IN": "आपकी उम्र क्या है?",
            "en-IN": "What is your age?",
        },
        confirm_templates={
            "te-IN": "మీ వయస్సు {value} సంవత్సరాలు అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपकी उम्र {value} साल सुनी। क्या यह सही है?",
            "en-IN": "I heard your age as {value} years. Is this correct?",
        },
        sample_utterances={
            "te-IN": "నా వయస్సు 67 సంవత్సరాలు.",
            "hi-IN": "मेरी उम्र 67 साल है।",
            "en-IN": "I am 67 years old.",
        },
    ),
    FieldDefinition(
        name="address",
        required=True,
        labels={
            "te-IN": "చిరునామా",
            "hi-IN": "पता",
            "en-IN": "Address",
        },
        questions={
            "te-IN": "మీ పూర్తి చిరునామా చెప్పండి.",
            "hi-IN": "कृपया अपना पूरा पता बताएं।",
            "en-IN": "Please tell me your full address.",
        },
        confirm_templates={
            "te-IN": "మీ చిరునామా {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपका पता {value} सुना। क्या यह सही है?",
            "en-IN": "I heard your address as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "ఇంటి నంబర్ 4-12, గాంధీ నగర్, వరంగల్.",
            "hi-IN": "मकान नंबर 4-12, गांधी नगर, वारंगल।",
            "en-IN": "House number 4-12, Gandhi Nagar, Warangal.",
        },
    ),
    FieldDefinition(
        name="district",
        required=True,
        labels={
            "te-IN": "జిల్లా",
            "hi-IN": "जिला",
            "en-IN": "District",
        },
        questions={
            "te-IN": "మీ జిల్లా పేరు ఏమిటి?",
            "hi-IN": "आपके जिले का नाम क्या है?",
            "en-IN": "Which district do you live in?",
        },
        confirm_templates={
            "te-IN": "మీ జిల్లా {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपका जिला {value} सुना। क्या यह सही है?",
            "en-IN": "I heard your district as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "వరంగల్ జిల్లా.",
            "hi-IN": "मेरा जिला वारंगल है।",
            "en-IN": "Warangal district.",
        },
    ),
    FieldDefinition(
        name="monthly_income",
        required=True,
        labels={
            "te-IN": "నెలవారీ ఆదాయం (₹)",
            "hi-IN": "मासिक आय (₹)",
            "en-IN": "Monthly Income (₹)",
        },
        questions={
            "te-IN": "మీ నెలవారీ ఆదాయం రూపాయలలో ఎంత?",
            "hi-IN": "आपकी मासिक आय रुपये में कितनी है?",
            "en-IN": "What is your monthly income in rupees?",
        },
        confirm_templates={
            "te-IN": "మీ నెలవారీ ఆదాయం ₹{value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपकी मासिक आय ₹{value} सुनी। क्या यह सही है?",
            "en-IN": "I heard your monthly income as ₹{value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "నెలకు 2500 రూపాయలు.",
            "hi-IN": "महीने के 2500 रुपये।",
            "en-IN": "2500 rupees per month.",
        },
    ),
    FieldDefinition(
        name="contact_number",
        required=True,
        labels={
            "te-IN": "మొబైల్ నంబర్",
            "hi-IN": "मोबाइल नंबर",
            "en-IN": "Contact Number",
        },
        questions={
            "te-IN": "మీ 10 అంకెల మొబైల్ నంబర్ చెప్పండి.",
            "hi-IN": "कृपया अपना 10 अंकों का मोबाइल नंबर बताएं।",
            "en-IN": "Please tell me your 10-digit mobile number.",
        },
        confirm_templates={
            "te-IN": "మీ మొబైల్ నంబర్ {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपका मोबाइल नंबर {value} सुना। क्या यह सही है?",
            "en-IN": "I heard your contact number as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "9848012345",
            "hi-IN": "मेरा नंबर 9848012345 है।",
            "en-IN": "My phone number is 9848012345.",
        },
    ),
)

HOSPITAL_FIELDS: tuple[FieldDefinition, ...] = (
    FieldDefinition(
        name="full_name",
        required=True,
        labels={
            "te-IN": "రోగి పూర్తి పేరు",
            "hi-IN": "रोगी का पूरा नाम",
            "en-IN": "Full Name",
        },
        questions={
            "te-IN": "రోగి పూర్తి పేరు ఏమిటి?",
            "hi-IN": "रोगी का पूरा नाम क्या है?",
            "en-IN": "What is the patient's full name?",
        },
        confirm_templates={
            "te-IN": "పేరు {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने नाम {value} सुना। क्या यह सही है?",
            "en-IN": "I heard the patient's name as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "నా పేరు రాము నాయక్.",
            "hi-IN": "मेरा नाम रामू नायक है।",
            "en-IN": "My name is Ramu Naik.",
        },
    ),
    FieldDefinition(
        name="age",
        required=True,
        labels={
            "te-IN": "వయస్సు",
            "hi-IN": "उम्र",
            "en-IN": "Age",
        },
        questions={
            "te-IN": "వయస్సు ఎంత?",
            "hi-IN": "आपकी उम्र क्या है?",
            "en-IN": "What is the patient's age?",
        },
        confirm_templates={
            "te-IN": "వయస్సు {value} సంవత్సరాలు అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने उम्र {value} साल सुनी। क्या यह सही है?",
            "en-IN": "I heard the age as {value} years. Is this correct?",
        },
        sample_utterances={
            "te-IN": "62 సంవత్సరాలు.",
            "hi-IN": "62 साल।",
            "en-IN": "62 years.",
        },
    ),
    FieldDefinition(
        name="contact_number",
        required=True,
        labels={
            "te-IN": "మొబైల్ నంబర్",
            "hi-IN": "मोबाइल नंबर",
            "en-IN": "Contact Number",
        },
        questions={
            "te-IN": "మీ 10 అంకెల మొబైల్ నంబర్ చెప్పండి.",
            "hi-IN": "कृपया 10 अंकों का मोबाइल नंबर बताएं।",
            "en-IN": "Please provide a 10-digit contact number.",
        },
        confirm_templates={
            "te-IN": "మొబైల్ నంబర్ {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने मोबाइल नंबर {value} सुना। क्या यह सही है?",
            "en-IN": "I heard the contact number as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "9876543210",
            "hi-IN": "9876543210",
            "en-IN": "9876543210",
        },
    ),
    FieldDefinition(
        name="address",
        required=True,
        labels={
            "te-IN": "చిరునామా",
            "hi-IN": "पता",
            "en-IN": "Address",
        },
        questions={
            "te-IN": "మీ చిరునామా చెప్పండి.",
            "hi-IN": "कृपया अपना पता बताएं।",
            "en-IN": "What is your address?",
        },
        confirm_templates={
            "te-IN": "చిరునామా {value} అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने पता {value} सुना। क्या यह सही है?",
            "en-IN": "I heard the address as {value}. Is this correct?",
        },
        sample_utterances={
            "te-IN": "రామనగర్ కాలనీ, నల్గొండ.",
            "hi-IN": "रामनगर कॉलोनी, नलगोंडा।",
            "en-IN": "Ramnagar Colony, Nalgonda.",
        },
    ),
    FieldDefinition(
        name="reason_for_visit",
        required=True,
        labels={
            "te-IN": "ఆసుపత్రికి వచ్చిన కారణం",
            "hi-IN": "अस्पताल आने का कारण",
            "en-IN": "Reason for Visit",
        },
        questions={
            "te-IN": "మీరు ఆసుపత్రికి ఏ కారణంతో వచ్చారు?",
            "hi-IN": "आप अस्पताल किस कारण से आए हैं?",
            "en-IN": "What is the reason for your hospital visit?",
        },
        confirm_templates={
            "te-IN": "వచ్చిన కారణం '{value}' అని విన్నాను. ఇది సరైనదేనా?",
            "hi-IN": "मैंने आने का कारण '{value}' सुना। क्या यह सही है?",
            "en-IN": "I heard the reason for visit as '{value}'. Is this correct?",
        },
        sample_utterances={
            "te-IN": "రెగ్యులర్ బీపీ చెకప్ మరియు జ్వరం.",
            "hi-IN": "बीपी जांच और बुखार के लिए।",
            "en-IN": "Blood pressure checkup and fever.",
        },
    ),
    FieldDefinition(
        name="reported_symptoms",
        required=True,
        labels={
            "te-IN": "రోగి చెప్పిన లక్షణాలు (నిర్ధారణ కాదు)",
            "hi-IN": "रोगी द्वारा बताए गए लक्षण (चिकित्सकीय जांच शेष)",
            "en-IN": "User-Reported Symptoms (Not Medical Observation)",
        },
        questions={
            "te-IN": "మీకు ఎలాంటి ఆరోగ్య లక్షణాలు ఉన్నాయో చెప్పండి.",
            "hi-IN": "कृपया बताएं कि आपको क्या लक्षण महसूस हो रहे हैं।",
            "en-IN": "What symptoms are you experiencing?",
        },
        confirm_templates={
            "te-IN": "మీరు చెప్పిన లక్షణాలు '{value}' అని నమోదు చేశాను (ఇవి రోగి చెప్పిన వివరాలు మాత్రమే). ఇది సరైనదేనా?",
            "hi-IN": "मैंने आपके बताए लक्षण '{value}' नोट किए हैं (यह केवल रोगी द्वारा दी गई जानकारी है)। क्या यह सही है?",
            "en-IN": "I noted your reported symptoms as '{value}' (user-reported, awaiting doctor check). Is this correct?",
        },
        sample_utterances={
            "te-IN": "రెండు రోజులుగా జ్వరం మరియు తలనొప్పి ఉంది.",
            "hi-IN": "दो दिन से बुखार और सिरदर्द है।",
            "en-IN": "Fever and headache for two days.",
        },
        is_user_reported_symptom=True,
    ),
)

FORM_DEFINITIONS: dict[FormType, FormDefinition] = {
    FormType.PENSION: FormDefinition(
        form_type=FormType.PENSION,
        titles={
            "te-IN": "వృద్ధాప్య / సామాజిక పెన్షన్ దరఖాస్తు",
            "hi-IN": "वृद्धावस्था / सामाजिक पेंशन आवेदन",
            "en-IN": "Pension Application Form",
        },
        descriptions={
            "te-IN": "పేరు, వయస్సు, చిరునామా, జిల్లా, ఆదాయం మరియు ఫోన్ నంబర్ వివరాలతో పెన్షన్ ఫారం.",
            "hi-IN": "नाम, उम्र, पता, जिला, मासिक आय और मोबाइल नंबर के साथ पेंशन आवेदन।",
            "en-IN": "Complete your pension application step by step with voice guidance.",
        },
        fields=PENSION_FIELDS,
    ),
    FormType.HOSPITAL: FormDefinition(
        form_type=FormType.HOSPITAL,
        titles={
            "te-IN": "ఆసుపత్రి OPD రిజిస్ట్రేషన్ ఫారం",
            "hi-IN": "अस्पताल OPD पंजीकरण फॉर्म",
            "en-IN": "Hospital Registration Form",
        },
        descriptions={
            "te-IN": "రోగి పేరు, వయస్సు, ఫోన్, చిరునామా, వచ్చిన కారణం మరియు లక్షణాల నమోదు.",
            "hi-IN": "रोगी का नाम, उम्र, फोन, पता, आने का कारण और बताए गए लक्षण दर्ज करें।",
            "en-IN": "Register at the hospital clinic by speaking your details and symptoms.",
        },
        fields=HOSPITAL_FIELDS,
    ),
}

UI_MESSAGES: dict[str, dict[str, str]] = {
    "welcome": {
        "te-IN": "సుభాషిణికి స్వాగతం! తెలుగులో సహజంగా మాట్లాడి మీ ఫారం పూర్తి చేయండి.",
        "hi-IN": "सुभाषिनी में आपका स्वागत है! हिंदी में बोलकर अपना फॉर्म आसानी से भरें।",
        "en-IN": "Welcome to Subashini! Speak naturally to complete your form independently.",
    },
    "select_form": {
        "te-IN": "దయచేసి మీరు పూర్తి చేయాలనుకుంటున్న ఫారం ఎంచుకోండి.",
        "hi-IN": "कृपया वह फॉर्म चुनें जिसे आप भरना चाहते हैं।",
        "en-IN": "Please select the form you would like to complete.",
    },
    "repeat_unclear": {
        "te-IN": "క్షమించండి, స్పష్టంగా వినిపించలేదు. దయచేసి మళ్ళీ నెమ్మదిగా చెప్పండి.",
        "hi-IN": "क्षमा करें, स्पष्ट सुनाई नहीं दिया। कृपया फिर से धीरे-धीरे बोलें।",
        "en-IN": "Sorry, I could not hear that clearly. Please repeat slowly.",
    },
    "silence_retry": {
        "te-IN": "మీ మాట వినిపించలేదు. దయచేసి మైక్ నొక్కి మళ్ళీ చెప్పండి లేదా టైప్ చేయండి.",
        "hi-IN": "कोई आवाज़ सुनाई नहीं दी। कृपया माइक दबाकर फिर से बोलें या टाइप करें।",
        "en-IN": "I did not hear anything. Please tap the microphone and try again, or type your answer.",
    },
    "skipped_warning": {
        "te-IN": "ఈ ప్రశ్నను తర్వాత కోసం ఉంచాము. కానీ అవసరమైన వివరాలు పూర్తి చేసే వరకు ఫారం ఖరారు చేయలేము.",
        "hi-IN": "यह प्रश्न अभी के लिए छोड़ा गया है। लेकिन सभी आवश्यक जानकारी भरे बिना फॉर्म अंतिम रूप नहीं ले सकता।",
        "en-IN": "Marked as pending for now. Please note the form cannot be finalized until all required details are provided.",
    },
    "review_ready": {
        "te-IN": "అన్ని వివరాలు నమోదయ్యాయి. దయచేసి ఒకసారి సరిచూసి PDF డౌన్‌లోడ్ చేయండి.",
        "hi-IN": "सभी विवरण दर्ज हो गए हैं। कृपया जांच करें और PDF डाउनलोड करें।",
        "en-IN": "All details are collected. Please review everything carefully before generating your PDF.",
    },
    "review_incomplete": {
        "te-IN": "కొన్ని ముఖ్యమైన వివరాలు ఇంకా పూర్తికాలేదు. రివ్యూ పేజీలో వాటిని పూర్తి చేయండి.",
        "hi-IN": "कुछ आवश्यक जानकारी अभी अधूरी है। कृपया समीक्षा पृष्ठ पर इसे पूरा करें।",
        "en-IN": "Some required fields are still pending. Please complete them on the Review screen before finalizing.",
    },
    "pdf_completed": {
        "te-IN": "మీ ఫారం సిద్ధంగా ఉంది! మీరు ఇప్పుడు PDF డౌన్‌లోడ్ చేసుకోవచ్చు.",
        "hi-IN": "आपका फॉर्म तैयार है! अब आप PDF डाउनलोड कर सकते हैं।",
        "en-IN": "Your form document is ready! You can download the PDF now.",
    },
    "confirm_hint": {
        "te-IN": "సరిపోతే 'అవును' అని చెప్పండి, మార్చాలంటే 'కాదు' అని చెప్పండి.",
        "hi-IN": "सही हो तो 'हाँ' बोलें, बदलने के लिए 'नहीं' बोलें।",
        "en-IN": "Say 'Yes' to confirm or 'No' to try again.",
    },
    "ambiguous_confirm": {
        "te-IN": "మీరు 'అవును' అన్నారా లేదా 'కాదు' అన్నారా నాకు స్పష్టంగా అర్థం కాలేదు. దయచేసి స్పష్టంగా 'అవును' లేదా 'కాదు' అని చెప్పండి.",
        "hi-IN": "मुझे स्पष्ट नहीं हुआ कि यह सही है या नहीं। कृपया साफ़ शब्दों में 'हाँ' या 'नहीं' बोलें।",
        "en-IN": "I am not sure whether you meant Yes or No. Please say 'Yes' to confirm or 'No' to change it.",
    },
}


def _merge_extra_translations() -> None:
    """Attach regional language packs cleanly into FORM_DEFINITIONS and UI_MESSAGES."""
    for ftype, extra_titles in FORM_TITLES_EXTRA.items():
        FORM_DEFINITIONS[ftype].titles.update(extra_titles)
    for ftype, extra_descs in FORM_DESCRIPTIONS_EXTRA.items():
        FORM_DEFINITIONS[ftype].descriptions.update(extra_descs)

    for form_def in FORM_DEFINITIONS.values():
        for field in form_def.fields:
            fname = field.name
            if fname in FIELD_LABELS_EXTRA:
                field.labels.update(FIELD_LABELS_EXTRA[fname])
            if fname in FIELD_QUESTIONS_EXTRA:
                field.questions.update(FIELD_QUESTIONS_EXTRA[fname])
            if fname in FIELD_CONFIRM_TEMPLATES_EXTRA:
                field.confirm_templates.update(FIELD_CONFIRM_TEMPLATES_EXTRA[fname])
            if fname in FIELD_SAMPLES_EXTRA:
                field.sample_utterances.update(FIELD_SAMPLES_EXTRA[fname])

    for msg_key, langs_map in UI_MESSAGES_EXTRA.items():
        if msg_key in UI_MESSAGES:
            UI_MESSAGES[msg_key].update(langs_map)


_merge_extra_translations()

ALL_UI_LANGUAGES: frozenset[str] = frozenset(UI_MESSAGES["welcome"].keys())


def get_msg(key: str, language_code: str) -> str:
    lang = language_code if language_code in ALL_UI_LANGUAGES else "en-IN"
    return UI_MESSAGES[key][lang]


_DYNAMIC_CONFIRM_TEMPLATES: dict[str, str] = {
    "te-IN": "మీ {label} {value} అని విన్నాను. ఇది సరైనదేనా?",
    "hi-IN": "मैंने आपका {label} {value} सुना। क्या यह सही है?",
    "en-IN": "I heard your {label} as {value}. Is this correct?",
    "ta-IN": "உங்கள் {label} {value} என்று கேட்டேன். இது சரியா?",
    "kn-IN": "ನಿಮ್ಮ {label} {value} ಎಂದು ಕೇಳಿಸಿತು. ಇದು ಸರಿಯೇ?",
    "ml-IN": "നിങ്ങളുടെ {label} {value} എന്നാണ് കേട്ടത്. ഇത് ശരിയാണോ?",
    "bn-IN": "আপনার {label} {value} শুনলাম। এটি কি সঠিক?",
    "mr-IN": "तुमचे {label} {value} असे ऐकले. हे बरोबर आहे का?",
    "gu-IN": "તમારું {label} {value} સાંભળ્યું. શું તે સાચું છે?",
    "pa-IN": "ਤੁਹਾਡਾ {label} {value} ਸੁਣਿਆ। ਕੀ ਇਹ ਸਹੀ ਹੈ?",
    "or-IN": "ଆପଣଙ୍କର {label} {value} ଶୁଣିଲି। ଏହା ଠିକ୍ କି?",
    "as-IN": "আপোনাৰ {label} {value} শুনিছোঁ। এইটো সঠিক নে?",
    "ur-IN": "میں نے آپ کا {label} {value} سنا۔ کیا یہ درست ہے؟",
}


def build_confirm_template(label: str, language_code: str) -> str:
    """Return a localized confirmation template string accepting `.format(value=...)`."""
    lang = language_code if language_code in ALL_UI_LANGUAGES else "en-IN"
    tpl = _DYNAMIC_CONFIRM_TEMPLATES.get(lang, _DYNAMIC_CONFIRM_TEMPLATES["en-IN"])
    return tpl.replace("{label}", label)


def resolve_form_definition(
    form_type: FormType,
    language_code: str = "en-IN",
    custom_schema: CustomFormSchema | None = None,
) -> FormDefinition:
    """Resolve either a built-in form schema or an uploaded custom paper form schema."""
    if form_type != FormType.CUSTOM:
        return FORM_DEFINITIONS[form_type]
    if not custom_schema or not custom_schema.fields:
        raise ValueError("Custom form requires a valid uploaded form schema.")

    field_defs: list[FieldDefinition] = []
    for spec in custom_schema.fields:
        labels = {code: spec.label for code in ALL_UI_LANGUAGES}
        questions = {code: spec.question for code in ALL_UI_LANGUAGES}
        confirm_templates = {
            code: build_confirm_template(spec.label, code) for code in ALL_UI_LANGUAGES
        }
        samples = {code: "" for code in ALL_UI_LANGUAGES}
        field_defs.append(
            FieldDefinition(
                name=spec.name,
                required=spec.required,
                labels=labels,
                questions=questions,
                confirm_templates=confirm_templates,
                sample_utterances=samples,
                is_user_reported_symptom=False,
            )
        )
    titles = {code: custom_schema.title for code in ALL_UI_LANGUAGES}
    descriptions = {code: custom_schema.description for code in ALL_UI_LANGUAGES}
    return FormDefinition(
        form_type=FormType.CUSTOM,
        titles=titles,
        descriptions=descriptions,
        fields=tuple(field_defs),
    )


def get_form_definition(form_type: FormType) -> FormDefinition:
    return FORM_DEFINITIONS[form_type]


def resolve_field_definition(
    form_type: FormType,
    field_name: str,
    custom_schema: CustomFormSchema | None = None,
) -> FieldDefinition:
    form_def = resolve_form_definition(form_type, custom_schema=custom_schema)
    for field in form_def.fields:
        if field.name == field_name:
            return field
    raise KeyError(f"Unknown field '{field_name}' for form '{form_type.value}'")


def get_field_definition(form_type: FormType, field_name: str) -> FieldDefinition:
    return resolve_field_definition(form_type, field_name)


def build_initial_fields(
    form_type: FormType,
    language_code: str,
    custom_schema: CustomFormSchema | None = None,
) -> dict[str, FieldData]:
    lang = language_code if language_code in ALL_UI_LANGUAGES else "en-IN"
    form_def = resolve_form_definition(form_type, language_code=lang, custom_schema=custom_schema)
    fields: dict[str, FieldData] = {}
    for fdef in form_def.fields:
        fields[fdef.name] = FieldData(
            field_name=fdef.name,
            label=fdef.labels.get(lang, fdef.labels["en-IN"]),
            value=None,
            raw_transcript=None,
            confidence=0.0,
            status=FieldStatus.EMPTY,
            required=fdef.required,
            is_user_reported_symptom=fdef.is_user_reported_symptom,
        )
    return fields


def serialize_form_catalog() -> list[dict[str, Any]]:
    """Return metadata for available forms and their questions in all verified languages."""
    catalog: list[dict[str, Any]] = []
    for form_def in FORM_DEFINITIONS.values():
        catalog.append(
            {
                "form_type": form_def.form_type.value,
                "titles": form_def.titles,
                "descriptions": form_def.descriptions,
                "fields": [
                    {
                        "name": f.name,
                        "required": f.required,
                        "labels": f.labels,
                        "questions": f.questions,
                        "sample_utterances": f.sample_utterances,
                        "is_user_reported_symptom": f.is_user_reported_symptom,
                        "explanations": {
                            code: get_field_explanation(f, code)
                            for code in ("te-IN", "hi-IN", "en-IN")
                        },
                    }
                    for f in form_def.fields
                ],
            }
        )
    return catalog
