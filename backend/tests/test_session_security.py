"""Security regression tests for session tokens, isolation, deletion, expiry purge, and CORS."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import hash_session_token
from app.main import create_app


def _make_app(tmp_path, **overrides):
    settings = Settings(
        database_path=str(tmp_path / "sec.db"),
        pdf_output_dir=str(tmp_path / "pdfs"),
        sarvam_api_key="",
        app_demo_mode=True,
        **overrides,
    )
    app = create_app(settings)
    return app, TestClient(app), settings


def _complete_pension(client: TestClient, sid: str, headers: dict[str, str]) -> dict:
    for field, val in {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "address": "Gandhi Nagar, Warangal",
        "district": "Warangal",
        "monthly_income": "2500",
        "contact_number": "9848012345",
    }.items():
        res = client.patch(
            f"/api/sessions/{sid}/fields/{field}",
            json={"value": val, "confirm": True},
            headers=headers,
        )
        assert res.status_code == 200
    gen = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    )
    assert gen.status_code == 200
    return gen.json()


def test_session_listing_is_disabled(tmp_path) -> None:
    _, client, _ = _make_app(tmp_path)
    res = client.get("/api/sessions")
    assert res.status_code in (404, 405)


def test_session_creation_returns_token_and_stores_only_hash(tmp_path) -> None:
    _, client, settings = _make_app(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"language_code": "te-IN", "form_type": "pension"},
    )
    assert created.status_code == 200
    body = created.json()
    token = body.get("access_token")
    assert token and len(token) >= 32

    # Confirm raw token is never stored in SQLite; only its SHA-256 hash is persisted
    conn = sqlite3.connect(settings.database_path)
    row = conn.execute(
        "SELECT access_token_hash FROM sessions WHERE session_id = ?",
        (body["session_id"],),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] != token
    assert row[0] == hash_session_token(token)

    # Subsequent GET /api/sessions/{id} never leaks access_token
    fetched = client.get(
        f"/api/sessions/{body['session_id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert fetched.status_code == 200
    assert "access_token" not in fetched.json()


def test_authorization_enforced_across_all_session_endpoints(tmp_path) -> None:
    _, client, _ = _make_app(tmp_path)
    s1 = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    s2 = client.post("/api/sessions", json={"language_code": "hi-IN", "form_type": "hospital"}).json()

    sid1, tok1 = s1["session_id"], s1["access_token"]
    tok2 = s2["access_token"]
    h1 = {"Authorization": f"Bearer {tok1}"}
    wrong_headers = {"Authorization": f"Bearer {tok2}"}

    _complete_pension(client, sid1, h1)

    protected_calls = [
        ("GET", f"/api/sessions/{sid1}", None),
        ("POST", f"/api/sessions/{sid1}/language", {"language_code": "te-IN"}),
        ("POST", f"/api/sessions/{sid1}/form", {"form_type": "hospital"}),
        ("POST", f"/api/sessions/{sid1}/turn", {"transcript": "Hello"}),
        ("PATCH", f"/api/sessions/{sid1}/fields/full_name", {"value": "Other"}),
        ("POST", f"/api/sessions/{sid1}/review", None),
        ("POST", f"/api/sessions/{sid1}/generate-pdf", {"user_confirmed": True}),
        ("GET", f"/api/sessions/{sid1}/pdf", None),
        ("GET", f"/api/sessions/{sid1}/export.json", None),
        ("DELETE", f"/api/sessions/{sid1}", None),
    ]

    for method, path, payload in protected_calls:
        # Missing token rejected
        missing = client.request(method, path, json=payload)
        assert missing.status_code == 401, f"{method} {path} allowed missing token"

        # Another session's token rejected without leaking existence
        wrong = client.request(method, path, json=payload, headers=wrong_headers)
        assert wrong.status_code == 401, f"{method} {path} allowed wrong token"

        # Nonexistent session with bogus token returns identical 401 (no enumeration oracle)
        ghost_path = path.replace(sid1, "00000000-0000-0000-0000-000000000000")
        ghost = client.request(method, ghost_path, json=payload, headers=wrong_headers)
        assert ghost.status_code == 401
        assert ghost.json() == wrong.json()


def test_delete_session_removes_db_record_and_only_its_pdf(tmp_path) -> None:
    _, client, settings = _make_app(tmp_path)
    created = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, token = created["session_id"], created["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    completed = _complete_pension(client, sid, headers)
    pdf_path = Path(settings.pdf_output_dir) / completed["pdf_filename"]
    assert pdf_path.is_file()

    # Unrelated file in pdf_output_dir must never be touched
    unrelated = Path(settings.pdf_output_dir) / "keep_me.pdf"
    unrelated.write_bytes(b"%PDF-1.4 unrelated")

    # Wrong token cannot delete
    assert client.delete(f"/api/sessions/{sid}", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert pdf_path.is_file()

    # Valid token deletes DB record and PDF
    deleted = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert not pdf_path.exists()
    assert unrelated.is_file()

    # Deleted session data cannot be retrieved
    assert client.get(f"/api/sessions/{sid}", headers=headers).status_code == 401
    assert client.get(f"/api/sessions/{sid}/pdf", headers=headers).status_code == 401


def test_expired_sessions_purged_while_active_sessions_preserved(tmp_path) -> None:
    app, client, settings = _make_app(tmp_path, session_retention_hours=24.0)
    repo = app.state.repo

    expired_sess = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    active_sess = client.post("/api/sessions", json={"language_code": "te-IN", "form_type": "hospital"}).json()

    exp_id, exp_tok = expired_sess["session_id"], expired_sess["access_token"]
    act_id, act_tok = active_sess["session_id"], active_sess["access_token"]

    exp_completed = _complete_pension(client, exp_id, {"Authorization": f"Bearer {exp_tok}"})
    exp_pdf = Path(settings.pdf_output_dir) / exp_completed["pdf_filename"]
    assert exp_pdf.is_file()

    # Deterministic expiry in the past without waiting real wall-clock time
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    repo.set_expires_at(exp_id, past_iso)

    # Accessing expired session rejects it and purges it + its PDF
    assert client.get(
        f"/api/sessions/{exp_id}",
        headers={"Authorization": f"Bearer {exp_tok}"},
    ).status_code == 401
    assert not exp_pdf.exists()
    assert repo.get_session(exp_id) is None

    # Active session remains completely intact
    act_get = client.get(
        f"/api/sessions/{act_id}",
        headers={"Authorization": f"Bearer {act_tok}"},
    )
    assert act_get.status_code == 200
    assert act_get.json()["session_id"] == act_id


def test_cors_rejects_wildcard_and_requires_explicit_production_origins(tmp_path) -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(
            database_path=str(tmp_path / "c1.db"),
            pdf_output_dir=str(tmp_path / "p1"),
            cors_origins="*",
        ).get_cors_origins()

    with pytest.raises(ValueError, match="production"):
        Settings(
            database_path=str(tmp_path / "c2.db"),
            pdf_output_dir=str(tmp_path / "p2"),
            app_env="production",
            cors_origins="",
        ).get_cors_origins()

    app, client, _ = _make_app(tmp_path)
    # Allowed localhost origin passes preflight without wildcard or credentials=true
    preflight = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert preflight.headers.get("access-control-allow-credentials") is None

    # Disallowed origin does not receive Allow-Origin
    blocked = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_readonly_and_completion_do_not_extend_expiry_and_sliding_is_capped(tmp_path) -> None:
    app, client, _ = _make_app(tmp_path, session_retention_hours=24.0)
    repo = app.state.repo

    created = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, token = created["session_id"], created["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    completed = _complete_pension(client, sid, headers)
    exp_after_complete = completed["expires_at"]

    # Read-only operations must not extend expires_at
    assert client.get(f"/api/sessions/{sid}", headers=headers).json()["expires_at"] == exp_after_complete
    assert client.get(f"/api/sessions/{sid}/pdf", headers=headers).status_code == 200
    assert client.get(f"/api/sessions/{sid}/export.json", headers=headers).status_code == 200
    assert client.get(f"/api/sessions/{sid}", headers=headers).json()["expires_at"] == exp_after_complete

    # move_to_review must not extend expires_at
    rev = client.post(f"/api/sessions/{sid}/review", headers=headers).json()
    assert rev["expires_at"] == exp_after_complete

    # Sliding expiry on active edits cannot exceed created_at + 2 * retention_hours (48h)
    future_now = datetime.fromisoformat(completed["created_at"]) + timedelta(hours=40)
    row = repo.get_session(sid)
    assert row is not None
    updated = repo.update_session(
        sid,
        state=row["state"],
        language_code=row["language_code"],
        form_type=row["form_type"],
        current_field=row["current_field"],
        pending_confirmation_field=row["pending_confirmation_field"],
        assistant_message=row["assistant_message"],
        fields=row["fields"],
        is_demo=row["is_demo"],
        pdf_filename=row["pdf_filename"],
        extend_expiry=True,
        now=future_now,
    )
    max_ceiling = datetime.fromisoformat(completed["created_at"]) + timedelta(hours=48)
    assert datetime.fromisoformat(updated["expires_at"]) <= max_ceiling


def test_delete_session_absent_pdf_and_multiple_pdfs_per_session(tmp_path) -> None:
    _, client, settings = _make_app(tmp_path)

    # 1. Delete session with no PDF generated (PDF absent)
    s_empty = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    res_empty = client.delete(
        f"/api/sessions/{s_empty['session_id']}",
        headers={"Authorization": f"Bearer {s_empty['access_token']}"},
    )
    assert res_empty.status_code == 200
    assert res_empty.json()["deleted"] is True

    # 2. Generate pension PDF, switch form to hospital, generate hospital PDF, then delete -> both PDFs removed
    s_multi = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, token = s_multi["session_id"], s_multi["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    pension_done = _complete_pension(client, sid, headers)
    pension_pdf = Path(settings.pdf_output_dir) / pension_done["pdf_filename"]
    assert pension_pdf.is_file()

    client.post(f"/api/sessions/{sid}/form", json={"form_type": "hospital"}, headers=headers)
    for field, val in {
        "full_name": "Lakshmi Devi",
        "age": "67",
        "contact_number": "9848012345",
        "address": "Gandhi Nagar",
        "reason_for_visit": "Checkup",
        "reported_symptoms": "Fever",
    }.items():
        client.patch(f"/api/sessions/{sid}/fields/{field}", json={"value": val, "confirm": True}, headers=headers)
    hosp_done = client.post(
        f"/api/sessions/{sid}/generate-pdf",
        json={"user_confirmed": True},
        headers=headers,
    ).json()
    hosp_pdf = Path(settings.pdf_output_dir) / hosp_done["pdf_filename"]
    assert hosp_pdf.is_file()

    del_res = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert del_res.status_code == 200
    assert not pension_pdf.exists()
    assert not hosp_pdf.exists()


def test_delete_session_handles_file_db_failures_and_path_traversal(tmp_path, monkeypatch) -> None:
    app, client, settings = _make_app(tmp_path)
    repo = app.state.repo

    created = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, token = created["session_id"], created["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    completed = _complete_pension(client, sid, headers)
    pdf_path = Path(settings.pdf_output_dir) / completed["pdf_filename"]
    assert pdf_path.is_file()

    # File deletion failure must return 500 and NOT delete SQLite row
    def failing_unlink(self, *args, **kwargs):
        raise PermissionError("Simulated locked PDF file")

    monkeypatch.setattr(Path, "unlink", failing_unlink)
    fail_file = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert fail_file.status_code == 500
    assert repo.get_session(sid) is not None

    # Restore unlink and test path traversal rejection
    monkeypatch.undo()
    outside = tmp_path / "outside_secret.pdf"
    outside.write_bytes(b"do-not-delete")
    with repo._connect() as conn:
        conn.execute(
            "UPDATE sessions SET pdf_filename = ? WHERE session_id = ?",
            ("../outside_secret.pdf", sid),
        )
    trav_res = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert trav_res.status_code == 500
    assert outside.is_file()

    # Restore valid filename, simulate SQLite deletion error inside DELETE -> returns 500
    with repo._connect() as conn:
        conn.execute(
            "UPDATE sessions SET pdf_filename = ? WHERE session_id = ?",
            (completed["pdf_filename"], sid),
        )

    orig_connect = repo._connect
    from contextlib import contextmanager

    @contextmanager
    def failing_delete_connect():
        with orig_connect() as conn:
            class _FailDeleteConn:
                def __init__(self, inner):
                    self._inner = inner

                def execute(self, sql, params=()):
                    if sql.strip().upper().startswith("DELETE"):
                        raise sqlite3.OperationalError("Simulated DB lock on DELETE")
                    return self._inner.execute(sql, params)

                def __getattr__(self, item):
                    return getattr(self._inner, item)

            yield _FailDeleteConn(conn)

    monkeypatch.setattr(repo, "_connect", failing_delete_connect)
    db_fail = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert db_fail.status_code == 500


def test_concurrent_pdf_download_and_deletion(tmp_path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    _, client, _ = _make_app(tmp_path)
    created = client.post("/api/sessions", json={"language_code": "en-IN", "form_type": "pension"}).json()
    sid, token = created["session_id"], created["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    _complete_pension(client, sid, headers)

    def do_download() -> int:
        return client.get(f"/api/sessions/{sid}/pdf", headers=headers).status_code

    def do_delete() -> int:
        return client.delete(f"/api/sessions/{sid}", headers=headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_dl = pool.submit(do_download)
        fut_del = pool.submit(do_delete)
        dl_status = fut_dl.result()
        del_status = fut_del.result()

    # Download either succeeded before delete (200) or was cleanly rejected/not found (401/404)
    assert dl_status in (200, 401, 404)
    # Delete either succeeded (200) or hit transient Windows file lock during concurrent read (500)
    assert del_status in (200, 500)
    if del_status == 200:
        assert client.get(f"/api/sessions/{sid}/pdf", headers=headers).status_code == 401
