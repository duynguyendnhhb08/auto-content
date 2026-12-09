from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import DB_FILE


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_at TEXT NOT NULL,
                provider_used TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS generated_contents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                tone TEXT NOT NULL,
                model_used TEXT NOT NULL,
                created_at TEXT NOT NULL,
                content_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_scan(scanned_at: str, provider_used: str, payload: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO scans (scanned_at, provider_used, payload_json) VALUES (?, ?, ?)",
            (scanned_at, provider_used, json.dumps(payload, ensure_ascii=False)),
        )
        # Keep only the latest 30 scans
        conn.execute(
            "DELETE FROM scans WHERE id NOT IN (SELECT id FROM scans ORDER BY id DESC LIMIT 30)"
        )
        conn.commit()


def get_latest_scan() -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT payload_json FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])


def save_generated_content(
    keyword: str, tone: str, model_used: str, content: Dict[str, Any]
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO generated_contents (keyword, tone, model_used, created_at, content_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (keyword, tone, model_used, now, json.dumps(content, ensure_ascii=False)),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_generated_contents(limit: int = 30) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, keyword, tone, model_used, created_at, content_json
            FROM generated_contents
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        results = []
        for r in rows:
            results.append(
                {
                    "id": r["id"],
                    "keyword": r["keyword"],
                    "tone": r["tone"],
                    "model_used": r["model_used"],
                    "created_at": r["created_at"],
                    "content": json.loads(r["content_json"]),
                }
            )
        return results


def delete_generated_content(item_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM generated_contents WHERE id = ?", (item_id,))
        conn.commit()
        return cur.rowcount > 0
