from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path
from typing import Optional

from .models import CareerOSState
from .seed import build_aarav_seed, build_diya_seed, recompute_state_metrics

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "career_os.db"

_LOCK = threading.Lock()


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS kv_store (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    conn.commit()
    return conn


def get_api_key() -> str:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT value FROM kv_store WHERE key = 'gemini_api_key'").fetchone()
            if row and row[0].strip():
                return row[0].strip()
        finally:
            conn.close()
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def set_api_key(api_key: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO kv_store (key, value) VALUES ('gemini_api_key', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (api_key.strip(),),
            )
            conn.commit()
        finally:
            conn.close()


def load_state() -> CareerOSState:
    has_key = bool(get_api_key())
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT value FROM kv_store WHERE key = 'career_state'").fetchone()
            if row:
                state = CareerOSState.model_validate_json(row[0])
                state.gemini_configured = has_key
                return recompute_state_metrics(state)
        finally:
            conn.close()

    seed = build_aarav_seed(gemini_configured=has_key)
    save_state(seed)
    return seed


def save_state(state: CareerOSState) -> CareerOSState:
    state.gemini_configured = bool(get_api_key())
    recompute_state_metrics(state)
    payload = state.model_dump_json()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO kv_store (key, value) VALUES ('career_state', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (payload,),
            )
            conn.commit()
        finally:
            conn.close()
    return state


def reset_to_persona(persona_key: str) -> CareerOSState:
    has_key = bool(get_api_key())
    if persona_key == "diya-hs":
        state = build_diya_seed(gemini_configured=has_key)
    else:
        state = build_aarav_seed(gemini_configured=has_key)
    return save_state(state)
