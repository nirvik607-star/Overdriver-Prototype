"""Local SQLite store and <2ms enrichment from seed_waits.json."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

_BASE_DIR = Path(__file__).resolve().parent
_SEED_PATH = _BASE_DIR / "seed_waits.json"


def get_db_path() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./overdriver.db")
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///") :]
        p = Path(raw)
        if not p.is_absolute():
            p = _BASE_DIR.parent / p
        return str(p)
    return str(_BASE_DIR.parent / "overdriver.db")


def load_seed_data() -> dict[str, Any]:
    with _SEED_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


SEED_DATA: dict[str, Any] = load_seed_data()


def init_db() -> None:
    db_path = get_db_path()
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ingests (
                ingest_id TEXT PRIMARY KEY,
                platform TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                est_hourly_usd REAL NOT NULL,
                est_dollars_per_mile REAL NOT NULL,
                deadhead_miles_to_hotspot REAL NOT NULL,
                spoken_reason TEXT NOT NULL,
                raw_ocr_text TEXT NOT NULL,
                shift_id TEXT,
                source TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS shifts (
                shift_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                vehicle_cpm_usd REAL NOT NULL,
                shift_goal_usd REAL NOT NULL,
                shift_earned_usd REAL NOT NULL,
                miles_driven REAL NOT NULL,
                irs_tax_shield_usd REAL NOT NULL,
                shift_end_iso TEXT,
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS feedback (
                feedback_id TEXT PRIMARY KEY,
                ingest_id TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                merchant_name TEXT,
                notes TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                valid INTEGER NOT NULL,
                device_id TEXT,
                applied_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS merchant_waits (
                merchant_key TEXT PRIMARY KEY,
                avg_wait_min REAL NOT NULL,
                corridor TEXT NOT NULL,
                reports_count INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        for name, info in SEED_DATA.get("merchants", {}).items():
            conn.execute(
                """
                INSERT OR IGNORE INTO merchant_waits (merchant_key, avg_wait_min, corridor, reports_count)
                VALUES (?, ?, ?, 1)
                """,
                (name.lower(), float(info["avg_wait_min"]), str(info["corridor"])),
            )
        conn.commit()


def lookup_merchant_context(raw_ocr_text: str) -> tuple[str | None, float, float]:
    """Return (matched_merchant, avg_wait_min, corridor_traffic_multiplier) in <2ms."""
    lower = raw_ocr_text.lower()
    corridors = SEED_DATA.get("corridors", {})

    db_path = get_db_path()
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT merchant_key, avg_wait_min, corridor FROM merchant_waits").fetchall()
        for merchant_key, avg_wait_min, corridor in rows:
            if merchant_key in lower:
                mult = float(corridors.get(corridor, {}).get("traffic_multiplier", 1.15))
                return merchant_key, float(avg_wait_min), mult

    return None, 6.0, 1.15


def record_long_wait(merchant_name: str | None) -> None:
    if not merchant_name:
        return
    key = merchant_name.strip().lower()
    db_path = get_db_path()
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT avg_wait_min, reports_count FROM merchant_waits WHERE merchant_key = ?",
            (key,),
        ).fetchone()
        if row:
            new_count = int(row[1]) + 1
            new_avg = round((float(row[0]) * int(row[1]) + 20.0) / new_count, 1)
            conn.execute(
                "UPDATE merchant_waits SET avg_wait_min = ?, reports_count = ? WHERE merchant_key = ?",
                (new_avg, new_count, key),
            )
        else:
            conn.execute(
                "INSERT INTO merchant_waits (merchant_key, avg_wait_min, corridor, reports_count) VALUES (?, 18.0, 'route_9_marlboro', 1)",
                (key,),
            )
        conn.commit()
