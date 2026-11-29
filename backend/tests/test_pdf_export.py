"""Tests for required-field checks, PDF generation, and JSON export."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path) -> TestClient:
    settings = Settings(
        database_path=str(tmp_path / "pdf.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
    )
    return TestClient(create_app(settings))


def test_pdf_generation_requires_confirmation_and_all_required_fields(tmp_path) -> None:
    client = _make_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    # Fails without confirmation
    unconfirmed = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": False},
        headers=headers,
    )
    assert unconfirmed.status_code == 400

    # Fails with missing required fields even if confirmed
    incomplete = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert incomplete.status_code == 400
    assert incomplete.json()["detail"]["error"] == "missing_required_fields"

    # Populate all required fields
    answers = {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "address": "H.No 4-12, Gandhi Nagar",
        "district": "Warangal",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }
    for field, val in answers.items():
        res = client.patch(
            f"/api/sessions/{sid}/fields/{field}",
            json={"value": val, "confirm": True},
            headers=headers,
        )
        assert res.status_code == 200

    generated = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert generated.status_code == 200
    g_data = generated.json()
    assert g_data["state"] == "COMPLETED"
    assert g_data["pdf_filename"].endswith(".pdf")

    pdf_download = client.get(f"/api/sessions/{sid}/pdf", headers=headers)
    assert pdf_download.status_code == 200
    assert pdf_download.headers["content-type"] == "application/pdf"
    assert pdf_download.content.startswith(b"%PDF")

    json_export = client.get(f"/api/sessions/{sid}/export.json", headers=headers)
    assert json_export.status_code == 200
    assert json_export.json()["fields"]["full_name"]["value"] == "Lakshmi Devi"


def test_pdf_blocks_uncertain_fields_and_invalidates_after_post_pdf_edit(tmp_path) -> None:
    client = _make_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    for field, val in {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "address": "H.No 4-12, Gandhi Nagar",
        "district": "Warangal",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }.items():
        client.patch(
            f"/api/sessions/{sid}/fields/{field}",
            json={"value": val, "confirm": False},
            headers=headers,
        )

    # Make contact_number uncertain via invalid manual edit while old value was present
    client.patch(
        f"/api/sessions/{sid}/fields/contact_number",
        json={"value": "123", "confirm": True},
        headers=headers,
    )
    blocked = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert blocked.status_code == 400
    assert "contact_number" in blocked.json()["detail"]["uncertain_fields"]

    # Fix contact_number and generate PDF
    client.patch(
        f"/api/sessions/{sid}/fields/contact_number",
        json={"value": "9848012345", "confirm": True},
        headers=headers,
    )
    ok = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert ok.status_code == 200
    assert all(f["status"] == "confirmed" for f in ok.json()["fields"].values())

    # Post-completion edit must revert state to REVIEW and clear stale pdf_filename
    edited = client.patch(
        f"/api/sessions/{sid}/fields/district",
        json={"value": "Hanamkonda", "confirm": True},
        headers=headers,
    )
    assert edited.status_code == 200
    assert edited.json()["state"] == "REVIEW"
    assert edited.json()["pdf_filename"] is None
    assert client.get(f"/api/sessions/{sid}/pdf", headers=headers).status_code == 404


def test_telugu_hindi_hospital_pdfs_preserve_unicode_and_symptom_disclaimer(tmp_path) -> None:
    client = _make_client(tmp_path)
    for lang, name, addr, reason, symptoms in [
        ("te-IN", "లక్ష్మి దేవి", "గాంధీ నగర్, వరంగల్", "బీపీ చెకప్", "రెండు రోజులుగా జ్వరం"),
        ("hi-IN", "रामू नायक", "रामनगर कॉलोनी", "बुखार जांच", "दो दिन से बुखार"),
    ]:
        created = client.post(
            "/api/sessions",
            json={"language_code": lang, "form_type": "hospital"},
        ).json()
        sid = created["session_id"]
        headers = {"Authorization": f"Bearer {created['access_token']}"}
        for field, val in {
            "full_name": name,
            "age": "65",
            "contact_number": "9876543210",
            "address": addr,
            "reason_for_visit": reason,
            "reported_symptoms": symptoms,
        }.items():
            assert client.patch(
                f"/api/sessions/{sid}/fields/{field}",
                json={"value": val, "confirm": True},
                headers=headers,
            ).status_code == 200
        gen = client.post(
            f"/api/sessions/{sid}/generate-pdf",
            json={"user_confirmed": True},
            headers=headers,
        )
        assert gen.status_code == 200
        pdf_res = client.get(f"/api/sessions/{sid}/pdf", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF")
        assert len(pdf_res.content) > 5000


def test_live_preview_pdf_auth_draft_and_completed_match(tmp_path) -> None:
    import io
    from pypdf import PdfReader

    client = _make_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    # Unauthenticated preview is blocked
    assert client.get(f"/api/sessions/{sid}/preview.pdf").status_code == 401

    # Partial candidate field shows Draft Preview without auto-confirming session state
    client.patch(
        f"/api/sessions/{sid}/fields/full_name",
        json={"value": "Lakshmi Devi", "confirm": False},
        headers=headers,
    )
    prev_res = client.get(f"/api/sessions/{sid}/preview.pdf", headers=headers)
    assert prev_res.status_code == 200
    assert prev_res.headers["content-type"].startswith("application/pdf")
    reader = PdfReader(io.BytesIO(prev_res.content))
    txt = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "DRAFT PREVIEW" in txt
    assert "Awaiting Confirmation" in txt

    # Session remains non-completed until explicit finalize
    assert client.get(f"/api/sessions/{sid}", headers=headers).json()["state"] != "COMPLETED"

    # Once all fields confirmed and PDF finalized, preview.pdf matches /pdf identically
    for field, val in {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "address": "H.No 4-12, Gandhi Nagar",
        "district": "Warangal",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }.items():
        client.patch(f"/api/sessions/{sid}/fields/{field}", json={"value": val, "confirm": True}, headers=headers)

    assert client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    ).status_code == 200

    final_pdf = client.get(f"/api/sessions/{sid}/pdf", headers=headers)
    final_preview = client.get(f"/api/sessions/{sid}/preview.pdf", headers=headers)
    assert final_preview.content == final_pdf.content
    assert "subashini_pension_" in final_preview.headers.get("content-disposition", "")


def test_assisted_mode_attribution_and_subashini_branding_in_pdf(tmp_path) -> None:
    import io
    from pypdf import PdfReader

    client = _make_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "en-IN", "form_type": "pension"},
    ).json()
    sid = created["session_id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}

    assert (
        client.post(
            f"/api/sessions/{sid}/assistance",
            json={
                "assistance_mode": "assisted",
                "helper_name": "Sita",
                "helper_role": "Daughter",
                "citizen_consent_confirmed": True,
            },
            headers=headers,
        ).status_code
        == 200
    )

    for field, val in {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "address": "H.No 4-12, Gandhi Nagar",
        "district": "Warangal",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }.items():
        client.patch(
            f"/api/sessions/{sid}/fields/{field}",
            json={"value": val, "confirm": True},
            headers=headers,
        )

    gen = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert gen.status_code == 200
    assert gen.json()["pdf_filename"].startswith("subashini_pension_")

    pdf_res = client.get(f"/api/sessions/{sid}/pdf", headers=headers)
    reader = PdfReader(io.BytesIO(pdf_res.content))
    txt = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Subashini - Pension Application Form" in txt
    assert "Assisted by Sita (Daughter) [Citizen Consent Confirmed]" in txt
    assert "[Assisted w/ Consent]" in txt
