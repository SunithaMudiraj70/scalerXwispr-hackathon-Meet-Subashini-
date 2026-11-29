"""SQLite persistence layer for BoloForm sessions with token hashing and PII expiry."""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from app.models import (
    AssistanceMetadata,
    ConversationState,
    CustomFormSchema,
    FieldData,
    FormType,
)

logger = logging.getLogger("boloform.database")


class SessionCleanupError(Exception):
    """Raised when deleting a session record or its generated PDF fails."""


def _utc_now(now: datetime | None = None) -> datetime:
    return now or datetime.now(timezone.utc)


def hash_session_token(token: str) -> str:
    """Hash a session bearer token with SHA-256 before persistence."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_session_token(token: str, stored_hash: str) -> bool:
    """Verify a presented bearer token in constant time."""
    if not token or not stored_hash:
        return False
    return secrets.compare_digest(hash_session_token(token), stored_hash)


def _validate_pdf_filename(pdf_filename: str) -> str:
    """Reject directory separators or traversal segments in stored PDF filenames."""
    if (
        not pdf_filename
        or "/" in pdf_filename
        or "\\" in pdf_filename
        or ".." in pdf_filename
        or Path(pdf_filename).name != pdf_filename
    ):
        raise SessionCleanupError("Invalid PDF artifact path.")
    return pdf_filename


def _safe_remove_pdf(
    pdf_output_dir: str,
    pdf_filename: str | None,
    *,
    raise_on_error: bool = False,
) -> bool:
    """Remove only the session's generated PDF inside pdf_output_dir, preventing traversal."""
    if not pdf_filename:
        return True
    try:
        clean_name = _validate_pdf_filename(pdf_filename)
        pdf_dir = Path(pdf_output_dir).resolve()
        candidate = (pdf_dir / clean_name).resolve()
        if candidate.parent != pdf_dir:
            raise SessionCleanupError("Resolved PDF path escaped output directory.")
        if candidate.is_file():
            candidate.unlink()
        return True
    except SessionCleanupError:
        if raise_on_error:
            raise
        logger.warning("Skipped unsafe PDF artifact path during background purge.")
        return False
    except OSError as exc:
        logger.warning("Failed to delete PDF artifact during cleanup (%s).", exc.__class__.__name__)
        if raise_on_error:
            raise SessionCleanupError(
                f"Failed to delete generated PDF ({exc.__class__.__name__})."
            ) from exc
        return False


class SessionRepository:
    """Manages CRUD, authorization hashes, temporary OCR scans, and expiry purge."""

    def __init__(
        self,
        db_path: str,
        retention_hours: float = 24.0,
        ocr_candidate_ttl_minutes: float = 30.0,
    ) -> None:
        self.db_path = db_path
        self.retention_hours = retention_hours
        self.ocr_candidate_ttl_minutes = ocr_candidate_ttl_minutes
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    access_token_hash TEXT,
                    state TEXT NOT NULL,
                    language_code TEXT NOT NULL,
                    form_type TEXT,
                    current_field TEXT,
                    pending_confirmation_field TEXT,
                    assistant_message TEXT NOT NULL,
                    fields_json TEXT NOT NULL,
                    is_demo INTEGER NOT NULL DEFAULT 1,
                    pdf_filename TEXT,
                    pdf_files_json TEXT NOT NULL DEFAULT '[]',
                    custom_schema_json TEXT,
                    assistance_json TEXT,
                    error_hint TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT
                )
                """
            )
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if "access_token_hash" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN access_token_hash TEXT")
            if "expires_at" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT")
            if "pdf_files_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN pdf_files_json TEXT NOT NULL DEFAULT '[]'")
            if "custom_schema_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN custom_schema_json TEXT")
            if "assistance_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN assistance_json TEXT")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ocr_scans (
                    scan_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    form_type TEXT NOT NULL,
                    language_code TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    is_demo INTEGER NOT NULL DEFAULT 1,
                    document_kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    advisory_warning TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ocr_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    scan_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    field_name TEXT NOT NULL,
                    candidate_value TEXT NOT NULL,
                    source_snippet TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    bbox_json TEXT,
                    decision_status TEXT NOT NULL DEFAULT 'pending',
                    decided_value TEXT,
                    decided_at TEXT,
                    FOREIGN KEY (scan_id) REFERENCES ocr_scans(scan_id) ON DELETE CASCADE,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ocr_scans_session ON ocr_scans(session_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ocr_candidates_scan ON ocr_candidates(scan_id)"
            )

    def create_session(
        self,
        session_id: str,
        access_token_hash: str,
        state: ConversationState,
        language_code: str,
        form_type: FormType | None,
        current_field: str | None,
        assistant_message: str,
        fields: dict[str, FieldData],
        is_demo: bool = True,
        custom_schema: CustomFormSchema | None = None,
        assistance: AssistanceMetadata | None = None,
        now: datetime | None = None,
    ) -> dict:
        current_dt = _utc_now(now)
        now_iso = current_dt.isoformat()
        expires_iso = (current_dt + timedelta(hours=self.retention_hours)).isoformat()
        serialized = json.dumps(
            {k: v.model_dump(mode="json") for k, v in fields.items()},
            ensure_ascii=False,
        )
        custom_schema_json = (
            custom_schema.model_dump_json() if custom_schema is not None else None
        )
        assistance_json = (assistance or AssistanceMetadata()).model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, access_token_hash, state, language_code, form_type, current_field,
                    pending_confirmation_field, assistant_message, fields_json,
                    is_demo, pdf_filename, pdf_files_json, custom_schema_json, assistance_json, error_hint, created_at, updated_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    access_token_hash,
                    state.value,
                    language_code,
                    form_type.value if form_type else None,
                    current_field,
                    None,
                    assistant_message,
                    serialized,
                    1 if is_demo else 0,
                    None,
                    "[]",
                    custom_schema_json,
                    assistance_json,
                    None,
                    now_iso,
                    now_iso,
                    expires_iso,
                ),
            )
        return self.get_session(session_id)  # type: ignore[return-value]

    def get_session(self, session_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update_session(
        self,
        session_id: str,
        *,
        state: ConversationState,
        language_code: str,
        form_type: FormType | None,
        current_field: str | None,
        pending_confirmation_field: str | None,
        assistant_message: str,
        fields: dict[str, FieldData],
        is_demo: bool,
        pdf_filename: str | None = None,
        custom_schema: CustomFormSchema | None = None,
        assistance: AssistanceMetadata | None = None,
        error_hint: str | None = None,
        extend_expiry: bool = True,
        now: datetime | None = None,
    ) -> dict | None:
        existing = self.get_session(session_id)
        if not existing:
            return None

        current_dt = _utc_now(now)
        now_iso = current_dt.isoformat()

        # Sliding expiry applies only to active form edits, capped at 2x retention_hours from creation.
        expires_iso = existing.get("expires_at")
        if extend_expiry:
            created_dt = datetime.fromisoformat(existing["created_at"])
            max_expiry_dt = created_dt + timedelta(hours=self.retention_hours * 2)
            sliding_dt = current_dt + timedelta(hours=self.retention_hours)
            expires_iso = min(sliding_dt, max_expiry_dt).isoformat()

        pdf_files: list[str] = list(existing.get("pdf_files") or [])
        if pdf_filename and pdf_filename not in pdf_files:
            pdf_files.append(pdf_filename)

        effective_schema = custom_schema if custom_schema is not None else existing.get("custom_schema")
        custom_schema_json = (
            effective_schema.model_dump_json() if effective_schema is not None else None
        )
        effective_assistance = assistance if assistance is not None else existing.get("assistance")
        assistance_json = (
            effective_assistance.model_dump_json()
            if effective_assistance is not None
            else AssistanceMetadata().model_dump_json()
        )

        serialized = json.dumps(
            {k: v.model_dump(mode="json") for k, v in fields.items()},
            ensure_ascii=False,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET state = ?,
                    language_code = ?,
                    form_type = ?,
                    current_field = ?,
                    pending_confirmation_field = ?,
                    assistant_message = ?,
                    fields_json = ?,
                    is_demo = ?,
                    pdf_filename = ?,
                    pdf_files_json = ?,
                    custom_schema_json = ?,
                    assistance_json = ?,
                    error_hint = ?,
                    updated_at = ?,
                    expires_at = ?
                WHERE session_id = ?
                """,
                (
                    state.value,
                    language_code,
                    form_type.value if form_type else None,
                    current_field,
                    pending_confirmation_field,
                    assistant_message,
                    serialized,
                    1 if is_demo else 0,
                    pdf_filename,
                    json.dumps(pdf_files),
                    custom_schema_json,
                    assistance_json,
                    error_hint,
                    now_iso,
                    expires_iso,
                    session_id,
                ),
            )
        return self.get_session(session_id)

    def delete_session(self, session_id: str, pdf_output_dir: str) -> bool:
        """Delete all PDFs belonging to the session and then delete the SQLite row."""
        row = self.get_session(session_id)
        if not row:
            return False

        targets = set(row.get("pdf_files") or [])
        if row.get("pdf_filename"):
            targets.add(row["pdf_filename"])

        for fname in targets:
            _safe_remove_pdf(pdf_output_dir, fname, raise_on_error=True)

        try:
            with self._connect() as conn:
                conn.execute("DELETE FROM ocr_candidates WHERE session_id = ?", (session_id,))
                conn.execute("DELETE FROM ocr_scans WHERE session_id = ?", (session_id,))
                cur = conn.execute(
                    "DELETE FROM sessions WHERE session_id = ?",
                    (session_id,),
                )
            return cur.rowcount > 0
        except sqlite3.Error as exc:
            logger.warning("Failed to delete session record (%s).", exc.__class__.__name__)
            raise SessionCleanupError("Failed to delete session data from database.") from exc

    def purge_expired_sessions(
        self,
        pdf_output_dir: str,
        now: datetime | None = None,
    ) -> int:
        """Delete expired SQLite session records, temporary OCR scans, and associated PDFs."""
        cutoff_iso = _utc_now(now).isoformat()
        try:
            with self._connect() as conn:
                expired_rows = conn.execute(
                    """
                    SELECT session_id, pdf_filename, pdf_files_json
                    FROM sessions
                    WHERE expires_at IS NOT NULL AND expires_at <= ?
                    """,
                    (cutoff_iso,),
                ).fetchall()
                if not expired_rows:
                    return 0

                purged_ids: list[str] = []
                for row in expired_rows:
                    targets = set(json.loads(row["pdf_files_json"] or "[]"))
                    if row["pdf_filename"]:
                        targets.add(row["pdf_filename"])
                    all_removed = True
                    for fname in targets:
                        if not _safe_remove_pdf(pdf_output_dir, fname, raise_on_error=False):
                            all_removed = False
                    if all_removed:
                        purged_ids.append(row["session_id"])

                if purged_ids:
                    placeholders = ",".join("?" for _ in purged_ids)
                    conn.execute(
                        f"DELETE FROM ocr_candidates WHERE session_id IN ({placeholders})",
                        purged_ids,
                    )
                    conn.execute(
                        f"DELETE FROM ocr_scans WHERE session_id IN ({placeholders})",
                        purged_ids,
                    )
                    conn.execute(
                        f"DELETE FROM sessions WHERE session_id IN ({placeholders})",
                        purged_ids,
                    )
            return len(purged_ids)
        except sqlite3.Error as exc:
            logger.warning("Failed to purge expired sessions (%s).", exc.__class__.__name__)
            return 0

    def create_ocr_scan(
        self,
        *,
        session_id: str,
        scan_id: str,
        form_type: FormType,
        language_code: str,
        provider: str,
        is_demo: bool,
        document_kind: str,
        candidates: list[dict],
        advisory_warning: str | None = None,
        now: datetime | None = None,
    ) -> dict:
        """Persist temporary server-side OCR candidates, superseding prior pending scans."""
        current_dt = _utc_now(now)
        now_iso = current_dt.isoformat()
        ttl_dt = current_dt + timedelta(minutes=self.ocr_candidate_ttl_minutes)

        with self._connect() as conn:
            sess_row = conn.execute(
                "SELECT session_id, expires_at FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not sess_row:
                raise KeyError(f"Session '{session_id}' does not exist.")

            sess_expires_raw = sess_row["expires_at"]
            if sess_expires_raw:
                sess_expires_dt = datetime.fromisoformat(sess_expires_raw)
                if sess_expires_dt <= current_dt:
                    raise ValueError("Cannot store OCR scan for an expired session.")
                effective_expires_dt = min(ttl_dt, sess_expires_dt)
            else:
                effective_expires_dt = ttl_dt

            expires_iso = effective_expires_dt.isoformat()

            # Supersede any prior pending scan for this session and scrub pending candidate text.
            prior_pending = conn.execute(
                "SELECT scan_id FROM ocr_scans WHERE session_id = ? AND status = 'pending'",
                (session_id,),
            ).fetchall()
            if prior_pending:
                prior_ids = [r["scan_id"] for r in prior_pending]
                placeholders = ",".join("?" for _ in prior_ids)
                conn.execute(
                    f"""
                    UPDATE ocr_scans
                    SET status = 'superseded', updated_at = ?
                    WHERE scan_id IN ({placeholders})
                    """,
                    [now_iso, *prior_ids],
                )
                conn.execute(
                    f"""
                    UPDATE ocr_candidates
                    SET decision_status = 'superseded', candidate_value = '', source_snippet = ''
                    WHERE scan_id IN ({placeholders}) AND decision_status = 'pending'
                    """,
                    prior_ids,
                )

            conn.execute(
                """
                INSERT INTO ocr_scans (
                    scan_id, session_id, form_type, language_code, provider, is_demo,
                    document_kind, status, advisory_warning, created_at, updated_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
                """,
                (
                    scan_id,
                    session_id,
                    form_type.value,
                    language_code,
                    provider,
                    1 if is_demo else 0,
                    document_kind,
                    advisory_warning,
                    now_iso,
                    now_iso,
                    expires_iso,
                ),
            )

            for idx, item in enumerate(candidates, start=1):
                cand_id = item.get("candidate_id") or f"{scan_id[:8]}-{idx}"
                bbox_json = json.dumps(item["bbox"]) if item.get("bbox") is not None else None
                conn.execute(
                    """
                    INSERT INTO ocr_candidates (
                        candidate_id, scan_id, session_id, field_name, candidate_value,
                        source_snippet, confidence, bbox_json, decision_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                    """,
                    (
                        cand_id,
                        scan_id,
                        session_id,
                        item["field_name"],
                        str(item["candidate_value"]),
                        str(item["source_snippet"]),
                        float(item["confidence"]),
                        bbox_json,
                    ),
                )

        result = self.get_ocr_scan(session_id, scan_id, now=current_dt)
        assert result is not None
        return result

    def get_ocr_scan(
        self,
        session_id: str,
        scan_id: str,
        *,
        now: datetime | None = None,
    ) -> dict | None:
        """Fetch an OCR scan scoped strictly to session_id without extending its TTL."""
        current_dt = _utc_now(now)
        now_iso = current_dt.isoformat()
        with self._connect() as conn:
            scan_row = conn.execute(
                "SELECT * FROM ocr_scans WHERE scan_id = ? AND session_id = ?",
                (scan_id, session_id),
            ).fetchone()
            if not scan_row:
                return None

            status = scan_row["status"]
            if status == "pending" and scan_row["expires_at"] <= now_iso:
                status = "expired"
                conn.execute(
                    "UPDATE ocr_scans SET status = 'expired', updated_at = ? WHERE scan_id = ?",
                    (now_iso, scan_id),
                )
                conn.execute(
                    """
                    UPDATE ocr_candidates
                    SET decision_status = 'expired', candidate_value = '', source_snippet = ''
                    WHERE scan_id = ? AND decision_status = 'pending'
                    """,
                    (scan_id,),
                )

            cand_rows = conn.execute(
                "SELECT * FROM ocr_candidates WHERE scan_id = ? AND session_id = ? ORDER BY candidate_id",
                (scan_id, session_id),
            ).fetchall()

        return {
            "scan_id": scan_row["scan_id"],
            "session_id": scan_row["session_id"],
            "form_type": FormType(scan_row["form_type"]),
            "language_code": scan_row["language_code"],
            "provider": scan_row["provider"],
            "is_demo": bool(scan_row["is_demo"]),
            "document_kind": scan_row["document_kind"],
            "status": status,
            "advisory_warning": scan_row["advisory_warning"],
            "created_at": scan_row["created_at"],
            "updated_at": scan_row["updated_at"],
            "expires_at": scan_row["expires_at"],
            "candidates": [
                {
                    "candidate_id": c["candidate_id"],
                    "field_name": c["field_name"],
                    "candidate_value": c["candidate_value"],
                    "source_snippet": c["source_snippet"],
                    "confidence": float(c["confidence"]),
                    "bbox": json.loads(c["bbox_json"]) if c["bbox_json"] else None,
                    "decision_status": c["decision_status"],
                    "decided_value": c["decided_value"],
                    "decided_at": c["decided_at"],
                }
                for c in cand_rows
            ],
        }

    def cancel_ocr_scan(
        self,
        session_id: str,
        scan_id: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Cancel a pending OCR scan and scrub pending candidate values without modifying session fields."""
        now_iso = _utc_now(now).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE ocr_scans
                SET status = 'cancelled', updated_at = ?
                WHERE scan_id = ? AND session_id = ? AND status = 'pending'
                """,
                (now_iso, scan_id, session_id),
            )
            if cur.rowcount == 0:
                return False
            conn.execute(
                """
                UPDATE ocr_candidates
                SET decision_status = 'cancelled', candidate_value = '', source_snippet = ''
                WHERE scan_id = ? AND session_id = ? AND decision_status = 'pending'
                """,
                (scan_id, session_id),
            )
            return True

    def purge_expired_ocr_scans(self, now: datetime | None = None) -> int:
        """Delete expired OCR scan and candidate rows atomically."""
        cutoff_iso = _utc_now(now).isoformat()
        try:
            with self._connect() as conn:
                expired = conn.execute(
                    "SELECT scan_id FROM ocr_scans WHERE expires_at <= ?",
                    (cutoff_iso,),
                ).fetchall()
                if not expired:
                    return 0
                scan_ids = [r["scan_id"] for r in expired]
                placeholders = ",".join("?" for _ in scan_ids)
                conn.execute(
                    f"DELETE FROM ocr_candidates WHERE scan_id IN ({placeholders})",
                    scan_ids,
                )
                conn.execute(
                    f"DELETE FROM ocr_scans WHERE scan_id IN ({placeholders})",
                    scan_ids,
                )
                return len(scan_ids)
        except sqlite3.Error as exc:
            logger.warning("Failed to purge expired OCR scans (%s).", exc.__class__.__name__)
            return 0

    def record_ocr_decisions(
        self,
        *,
        session_id: str,
        scan_id: str,
        decisions: list[dict],
        mark_scan_completed: bool = True,
        now: datetime | None = None,
    ) -> None:
        """Persist candidate decisions atomically and transition scan status."""
        now_iso = _utc_now(now).isoformat()
        with self._connect() as conn:
            for item in decisions:
                conn.execute(
                    """
                    UPDATE ocr_candidates
                    SET decision_status = ?, decided_value = ?, decided_at = ?
                    WHERE candidate_id = ? AND scan_id = ? AND session_id = ?
                    """,
                    (
                        item["decision_status"],
                        item.get("decided_value"),
                        now_iso,
                        item["candidate_id"],
                        scan_id,
                        session_id,
                    ),
                )
            if mark_scan_completed:
                conn.execute(
                    """
                    UPDATE ocr_scans
                    SET status = 'completed', updated_at = ?
                    WHERE scan_id = ? AND session_id = ? AND status = 'pending'
                    """,
                    (now_iso, scan_id, session_id),
                )

    def set_expires_at(self, session_id: str, expires_at_iso: str) -> None:
        """Update expiry timestamp directly (used by retention tests)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET expires_at = ? WHERE session_id = ?",
                (expires_at_iso, session_id),
            )

    def get_analytics_summary(self) -> dict:
        """Compute non-PII aggregate usage telemetry directly from persisted sessions & scans."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT state, language_code, form_type, assistance_json, created_at, updated_at FROM sessions"
            ).fetchall()
            ocr_count_row = conn.execute("SELECT COUNT(*) AS cnt FROM ocr_scans").fetchone()
            ocr_scans_count = int(ocr_count_row["cnt"]) if ocr_count_row else 0

        total_sessions = len(rows)
        completed_sessions = 0
        assisted_sessions = 0
        citizen_direct_sessions = 0
        durations_sec: list[float] = []
        languages_breakdown: dict[str, int] = {}
        forms_breakdown: dict[str, int] = {}

        for row in rows:
            lang = row["language_code"] or "en-IN"
            languages_breakdown[lang] = languages_breakdown.get(lang, 0) + 1
            ftype = row["form_type"]
            if ftype:
                forms_breakdown[ftype] = forms_breakdown.get(ftype, 0) + 1
            raw_assist = row["assistance_json"] if "assistance_json" in row.keys() else None
            is_assisted = False
            if raw_assist:
                try:
                    is_assisted = json.loads(raw_assist).get("assistance_mode") == "assisted"
                except Exception:
                    is_assisted = False
            if is_assisted:
                assisted_sessions += 1
            else:
                citizen_direct_sessions += 1

            if row["state"] == ConversationState.COMPLETED.value:
                completed_sessions += 1
                try:
                    start_dt = datetime.fromisoformat(row["created_at"])
                    end_dt = datetime.fromisoformat(row["updated_at"])
                    delta = max(0.0, (end_dt - start_dt).total_seconds())
                    durations_sec.append(delta)
                except Exception:
                    pass

        completion_rate = (
            round((completed_sessions / total_sessions) * 100.0, 1) if total_sessions else 0.0
        )
        avg_completion_seconds = (
            round(sum(durations_sec) / len(durations_sec), 1) if durations_sec else None
        )
        return {
            "total_sessions": total_sessions,
            "completed_sessions": completed_sessions,
            "completion_rate_percent": completion_rate,
            "avg_completion_seconds": avg_completion_seconds,
            "languages_breakdown": languages_breakdown,
            "forms_breakdown": forms_breakdown,
            "assisted_sessions_count": assisted_sessions,
            "citizen_direct_sessions_count": citizen_direct_sessions,
            "ocr_scans_count": ocr_scans_count,
        }

    def _row_to_dict(self, row: sqlite3.Row) -> dict:
        raw_fields = json.loads(row["fields_json"])
        fields = {k: FieldData(**v) for k, v in raw_fields.items()}
        pdf_files = json.loads(row["pdf_files_json"] or "[]")
        raw_custom = row["custom_schema_json"] if "custom_schema_json" in row.keys() else None
        custom_schema = CustomFormSchema(**json.loads(raw_custom)) if raw_custom else None
        raw_assistance = row["assistance_json"] if "assistance_json" in row.keys() else None
        assistance = (
            AssistanceMetadata(**json.loads(raw_assistance))
            if raw_assistance
            else AssistanceMetadata()
        )
        return {
            "session_id": row["session_id"],
            "access_token_hash": row["access_token_hash"],
            "state": ConversationState(row["state"]),
            "language_code": row["language_code"],
            "form_type": FormType(row["form_type"]) if row["form_type"] else None,
            "current_field": row["current_field"],
            "pending_confirmation_field": row["pending_confirmation_field"],
            "assistant_message": row["assistant_message"],
            "fields": fields,
            "is_demo": bool(row["is_demo"]),
            "pdf_filename": row["pdf_filename"],
            "pdf_files": pdf_files,
            "custom_schema": custom_schema,
            "assistance": assistance,
            "error_hint": row["error_hint"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "expires_at": row["expires_at"],
        }
