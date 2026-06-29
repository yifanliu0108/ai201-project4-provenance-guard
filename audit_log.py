import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "audit.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                content_id TEXT PRIMARY KEY,
                creator_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                attribution TEXT NOT NULL,
                confidence REAL NOT NULL,
                llm_score REAL NOT NULL,
                stylometric_score REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'classified',
                appeal_reasoning TEXT,
                appeal_timestamp TEXT,
                text_preview TEXT
            )
        """)


def write_submission(
    content_id: str,
    creator_id: str,
    attribution: str,
    confidence: float,
    llm_score: float,
    stylometric_score: float,
    text: str,
) -> dict:
    entry = {
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "stylometric_score": stylometric_score,
        "status": "classified",
        "text_preview": text[:120],
    }
    with _connect() as conn:
        conn.execute(
            """INSERT INTO audit_log
               (content_id, creator_id, timestamp, attribution, confidence,
                llm_score, stylometric_score, status, text_preview)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                entry["content_id"],
                entry["creator_id"],
                entry["timestamp"],
                entry["attribution"],
                entry["confidence"],
                entry["llm_score"],
                entry["stylometric_score"],
                entry["status"],
                entry["text_preview"],
            ),
        )
    return entry


def update_appeal(content_id: str, creator_reasoning: str) -> dict | None:
    appeal_ts = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM audit_log WHERE content_id = ?", (content_id,)
        ).fetchone()
        if not row:
            return None

        conn.execute(
            """UPDATE audit_log
               SET status = 'under_review',
                   appeal_reasoning = ?,
                   appeal_timestamp = ?
               WHERE content_id = ?""",
            (creator_reasoning, appeal_ts, content_id),
        )
        updated = dict(conn.execute(
            "SELECT * FROM audit_log WHERE content_id = ?", (content_id,)
        ).fetchone())
    return updated


def get_log(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
