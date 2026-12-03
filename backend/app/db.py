from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .config import settings

COLUMNS = [
    "application_id", "session_id", "created_at", "applicant_json",
    "decision", "probability_default", "shap_top_json", "allowed_factors_json",
    "explanation_mode", "explanation_text", "llm_attempts", "llm_error",
    "police_verdicts_json", "consistency", "latency_ms",
]


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.AUDIT_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_conn()) as c, c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                application_id TEXT PRIMARY KEY,
                session_id TEXT,
                created_at TEXT,
                applicant_json TEXT,
                decision TEXT,
                probability_default REAL,
                shap_top_json TEXT,
                allowed_factors_json TEXT,
                explanation_mode TEXT,
                explanation_text TEXT,
                llm_attempts INTEGER DEFAULT 0,
                llm_error TEXT,
                police_verdicts_json TEXT,
                consistency REAL,
                latency_ms INTEGER DEFAULT 0
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS ix_session ON audit_log(session_id)")


def insert_record(rec: dict) -> None:
    with closing(_conn()) as c, c:
        c.execute(
            f"INSERT INTO audit_log ({','.join(COLUMNS)}) VALUES ({','.join('?' * len(COLUMNS))})",
            [rec.get(k) for k in COLUMNS],
        )


def get_record(application_id: str) -> dict | None:
    with closing(_conn()) as c, c:
        row = c.execute(
            "SELECT * FROM audit_log WHERE application_id = ?", (application_id,)
        ).fetchone()
        return dict(row) if row else None


def update_explanation(application_id: str, stage: dict) -> bool:
    with closing(_conn()) as c, c:
        cursor = c.execute(
            """UPDATE audit_log SET explanation_mode=?, explanation_text=?, consistency=?,
               police_verdicts_json=?, llm_attempts=llm_attempts+?, llm_error=?
               WHERE application_id=? AND explanation_mode='unavailable'""",
            (stage["mode"], stage["text"], stage["consistency"], dumps(stage["verdicts"]),
             stage["llm_attempts"], stage["llm_error"], application_id),
        )
        return cursor.rowcount == 1


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def loads(text: str | None):
    return json.loads(text) if text else None
