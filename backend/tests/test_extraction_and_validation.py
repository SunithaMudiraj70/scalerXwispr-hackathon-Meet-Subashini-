"""Tests for deterministic field extraction and validation rules."""

from __future__ import annotations

from app.forms.extractor import DeterministicExtractor, detect_intent
from app.models import FormType


def test_telugu_hindi_english_name_extraction_preserves_identity() -> None:
    extractor = DeterministicExtractor()

    te = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="నా పేరు లక్ష్మి దేవి.",
        language_code="te-IN",
    )
    assert te.success is True
    assert te.value == "లక్ష్మి దేవి"
    assert te.preserved_transcript == "నా పేరు లక్ష్మి దేవి."

    hi = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="मेरा नाम रामू नायक है।",
        language_code="hi-IN",
    )
    assert hi.success is True
    assert hi.value == "रामू नायक"

    en = extractor.extract_field(
        form_type=FormType.HOSPITAL,
        field_name="full_name",
        transcript="My name is Sita Rao",
        language_code="en-IN",
    )
    assert en.success is True
    assert en.value == "Sita Rao"


def test_contact_number_validation_rejects_invalid_numbers() -> None:
    extractor = DeterministicExtractor()

    too_short = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="98480123",
        language_code="en-IN",
    )
    assert too_short.success is False

    bad_prefix = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="1234567890",
        language_code="en-IN",
    )
    assert bad_prefix.success is False

    valid_with_country_code = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="+91 98480-12345",
        language_code="te-IN",
    )
    assert valid_with_country_code.success is True
    assert valid_with_country_code.value == "9848012345"


def test_age_and_income_extraction_including_indic_numerals() -> None:
    extractor = DeterministicExtractor()

    age_res = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="age",
        transcript="मेरी उम्र ६७ साल है",
        language_code="hi-IN",
    )
    assert age_res.success is True
    assert age_res.value == 67

    hi_word_age = extractor.extract_field(
        form_type=FormType.HOSPITAL,
        field_name="age",
        transcript="मेरी उम्र बासठ साल है।",
        language_code="hi-IN",
    )
    assert hi_word_age.success is True
    assert hi_word_age.value == 62

    te_word_age = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="age",
        transcript="నా వయస్సు అరవై ఏడు సంవత్సరాలు.",
        language_code="te-IN",
    )
    assert te_word_age.success is True
    assert te_word_age.value == 67

    en_word_age = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="age",
        transcript="I am sixty five years old",
        language_code="en-IN",
    )
    assert en_word_age.success is True
    assert en_word_age.value == 65

    young_pension = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="age",
        transcript="45",
        language_code="en-IN",
    )
    assert young_pension.success is True
    assert young_pension.warning_message is not None

    income_res = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="monthly_income",
        transcript="3 thousand rupees",
        language_code="en-IN",
    )
    assert income_res.success is True
    assert income_res.value == 3000


def test_symptom_field_adds_unverified_warning() -> None:
    extractor = DeterministicExtractor()
    res = extractor.extract_field(
        form_type=FormType.HOSPITAL,
        field_name="reported_symptoms",
        transcript="Fever and cough since yesterday",
        language_code="en-IN",
    )
    assert res.success is True
    assert res.warning_message is not None
    assert "User-reported symptoms only" in res.warning_message


def test_multilingual_intent_detection() -> None:
    assert detect_intent("అవును.") == "yes"
    assert detect_intent("हाँ") == "yes"
    assert detect_intent("కాదు") == "no"
    assert detect_intent("नहीं") == "no"
    assert detect_intent("తర్వాత") == "skip"


def test_telugu_conversational_fillers_and_prefixes_stripped() -> None:
    extractor = DeterministicExtractor()

    dist_res = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="district",
        transcript="జిల్లా పేరు వచ్చేసి రంగారెడ్డి జిల్లా, ఉప్పల్ మండలం.",
        language_code="te-IN",
    )
    assert dist_res.success is True
    assert dist_res.value == "రంగారెడ్డి"

    addr_res = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="address",
        transcript="నా అడ్రస్ లోకల్ నగర్ పద్మావతి కాలనీ, స్ట్రీట్ నెంబర్ 10, ఉప్పల్ హైదరాబాద్",
        language_code="te-IN",
    )
    assert addr_res.success is True
    assert addr_res.value == "లోకల్ నగర్ పద్మావతి కాలనీ, స్ట్రీట్ నెంబర్ 10, ఉప్పల్ హైదరాబాద్"

    name_res = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="నా పేరు వచ్చేసి మొదుకోజు సునీత అండి.",
        language_code="te-IN",
    )
    assert name_res.success is True
    assert name_res.value == "మొదుకోజు సునీత"

    reason_res = extractor.extract_field(
        form_type=FormType.HOSPITAL,
        field_name="reason_for_visit",
        transcript="నా కడుపులో చాలా మంటగా ఉంది, 2 రోజుల నుంచి వాంతులు కూడా అవుతున్నాయి, అందుకే వచ్చాను.",
        language_code="te-IN",
    )
    assert reason_res.success is True
    assert reason_res.value == "కడుపులో చాలా మంటగా ఉంది, 2 రోజుల నుంచి వాంతులు కూడా అవుతున్నాయి"


def test_rural_compound_numbers_dialects_and_double_digits() -> None:
    extractor = DeterministicExtractor()

    te_income = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="monthly_income",
        transcript="నెలకు రెండు వేల ఐదు వందలు అండి",
        language_code="te-IN",
    )
    assert te_income.success is True
    assert te_income.value == 2500

    hi_income = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="monthly_income",
        transcript="अढ़ाई हजार रुपये",
        language_code="hi-IN",
    )
    assert hi_income.success is True
    assert hi_income.value == 2500

    rural_dist = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="district",
        transcript="మాది కరీంనగర్ జిల్లా అండి",
        language_code="te-IN",
    )
    assert rural_dist.success is True
    assert rural_dist.value == "కరీంనగర్"

    phone_double = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="contact_number",
        transcript="double nine eight four eight zero one two three four",
        language_code="en-IN",
    )
    assert phone_double.success is True
    assert phone_double.value == "9984801234"


def test_spoken_spelling_normalization_and_inline_correction() -> None:
    from app.forms.extractor import detect_spoken_language_switch, parse_turn_intent
    from app.models import ConversationState

    extractor = DeterministicExtractor()

    dotted_name = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="S. U. N. I. T. H. A.",
        language_code="en-IN",
    )
    assert dotted_name.success is True
    assert dotted_name.value == "Sunitha"

    double_letter_name = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="spelling is S R double E D H A R",
        language_code="en-IN",
    )
    assert double_letter_name.success is True
    assert double_letter_name.value == "Sreedhar"

    phonetic_name = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="A for Apple, K for Kite, H for Hat, I for India, L for Lion, A for Apple",
        language_code="en-IN",
    )
    assert phonetic_name.success is True
    assert phonetic_name.value == "Akhila"

    multiword_spelled = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="S U N I T H A space R A O",
        language_code="en-IN",
    )
    assert multiword_spelled.success is True
    assert multiword_spelled.value == "Sunitha Rao"

    initials_preserved = extractor.extract_field(
        form_type=FormType.PENSION,
        field_name="full_name",
        transcript="K. V. Rao",
        language_code="en-IN",
    )
    assert initials_preserved.success is True
    assert initials_preserved.value == "K. V. Rao"

    spelled_place = extractor.extract_field(
        form_type=FormType.CUSTOM,
        field_name="locality",
        transcript="U. P. P. A. L.",
        language_code="en-IN",
        field_kind="text",
    )
    assert spelled_place.success is True
    assert spelled_place.value == "Uppal"

    spoken_email = extractor.extract_field(
        form_type=FormType.CUSTOM,
        field_name="email_id",
        transcript="s u n i t h a dot k at gmail dot com",
        language_code="en-IN",
        field_kind="text",
    )
    assert spoken_email.success is True
    assert spoken_email.value == "sunitha.k@gmail.com"

    inline_rej = parse_turn_intent(
        "No, it is S U N I T H A",
        language_code="en-IN",
        state=ConversationState.CONFIRM,
    )
    assert inline_rej.intent == "no"
    assert inline_rej.inline_value == "S U N I T H A"

    # Spelling out English letters on a Telugu form must not switch the UI to English
    lang_check = detect_spoken_language_switch(
        "S U N I T H A",
        current_language="te-IN",
        detected_stt_lang="en-IN",
        stt_confidence=0.95,
    )
    assert lang_check.target_language is None
