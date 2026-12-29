import base64
import json
import os
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import telebot
from telebot import types

from roleplay import (
    DEFAULT_CHARACTER,
    DEFAULT_TONE,
    build_offline_roleplay_reply,
    build_roleplay_prompt,
    clean_roleplay_reply,
    get_persona_name,
    resolve_character_key,
    sanitize_custom_name,
)

# ---------------------------------------------------------------------------
# Environment & Config
# ---------------------------------------------------------------------------
BOT_TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or ""
).strip()
if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN ya TELEGRAM_BOT_TOKEN environment variable set nahi hai."
    )

GEMINI_API_KEY = (
    os.getenv("GEMINI_API_KEY")
    or os.getenv("GOOGLE_API_KEY")
    or ""
).strip()
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()

ADMIN_IDS: set[int] = {
    int(x.strip())
    for x in (os.getenv("ADMIN_IDS") or "").split(",")
    if x.strip().isdigit()
}

FREE_USERNAMES: set[str] = {
    "basha061987",
    "basha7002",
    "naru203400",
} | {
    u.strip().lstrip("@").lower()
    for u in (os.getenv("FREE_USERNAMES") or "").split(",")
    if u.strip()
}

DB_PATH = (
    os.getenv("BOT_DB_PATH")
    or os.getenv("WARNINGS_DB_PATH")
    or "bot_data.db"
).strip()

MAX_LINK_WARNINGS = 3
FREE_DAILY_LIMIT = 50
SUB_DAYS = 28
STARS_PRICE = 10

ROLE_BUTTONS: list[tuple[str, str]] = [
    ("brother", "Brother"),
    ("sister", "Sister"),
    ("father", "Father"),
    ("mother", "Mother"),
    ("aunty", "Aunty"),
    ("bhabi", "Bhabi"),
    ("wife", "Wife"),
    ("girlfriend", "Girlfriend"),
    ("boyfriend", "Boyfriend"),
    ("lover", "Lover"),
    ("companion", "Companion"),
]

LANG_BUTTONS: list[tuple[str, str, str]] = [
    ("hi", "हिंदी", "Hindi (हिंदी)"),
    ("te", "తెలుగు", "Telugu (తెలుగు)"),
    ("ta", "தமிழ்", "Tamil (தமிழ்)"),
    ("kn", "ಕನ್ನಡ", "Kannada (ಕನ್ನಡ)"),
    ("ml", "മലയാളം", "Malayalam (മലയാളം)"),
    ("en", "English", "English"),
]

LINK_REGEX = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|discord\.gg/|bit\.ly/|tinyurl\.com/)",
    re.IGNORECASE,
)
DOMAIN_REGEX = re.compile(
    r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[^\s]*)?\b",
    re.IGNORECASE,
)
ALLOWED_DOMAINS: set[str] = {
    d.strip().lower()
    for d in (os.getenv("ALLOWED_DOMAINS") or "").split(",")
    if d.strip()
}

bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None)
db_lock = threading.Lock()

user_history: dict[tuple[int, int], list[str]] = defaultdict(list)
user_prefs: dict[tuple[int, int], dict[str, object]] = {}


def _default_prefs() -> dict[str, object]:
    return {
        "mode": "roleplay",
        "character": resolve_character_key(DEFAULT_CHARACTER),
        "custom_name": "",
        "tone": DEFAULT_TONE,
        "lang": "te",
        "awaiting_prompt_photo": False,
    }


# ---------------------------------------------------------------------------
# Safe roleplay.py wrappers (handles lang / language signature mismatch)
# ---------------------------------------------------------------------------
def _make_system_prompt(
    mode: str,
    character_key: str,
    custom_name: str,
    lang_code: str,
    history: list[str],
) -> str:
    try:
        return build_roleplay_prompt(
            mode=mode,
            character_key=character_key,
            custom_name=custom_name,
            lang=lang_code,
            history=history,
        )
    except TypeError:
        try:
            return build_roleplay_prompt(
                mode=mode,
                character_key=character_key,
                custom_name=custom_name,
                language=lang_code,
                history=history,
            )
        except TypeError:
            role_label = custom_name or character_key
            recent = "\n".join(history[-6:])
            return (
                f"Mode: {mode}. Role: {role_label}. Language code: {lang_code}. "
                f"Reply naturally in that language.\n{recent}"
            )


def _make_offline_reply(
    user_text: str,
    character_key: str,
    custom_name: str,
    lang_code: str,
) -> str:
    try:
        return build_offline_roleplay_reply(
            user_text=user_text,
            character_key=character_key,
            custom_name=custom_name,
            lang=lang_code,
        )
    except TypeError:
        try:
            return build_offline_roleplay_reply(
                user_text=user_text,
                character_key=character_key,
                custom_name=custom_name,
                language=lang_code,
            )
        except TypeError:
            role_label = custom_name or character_key
            return f"{role_label}: Main abhi sun raha hoon — '{user_text}'"


# ---------------------------------------------------------------------------
# SQLite Storage (Warnings, Subscriptions, Daily Usage, User Settings)
# ---------------------------------------------------------------------------
def init_db() -> None:
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS link_warnings (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    warnings INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    user_id INTEGER PRIMARY KEY,
                    plan_code TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_usage (
                    user_id INTEGER NOT NULL,
                    day_key TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, day_key)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_settings (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'roleplay',
                    character_key TEXT NOT NULL DEFAULT 'girlfriend',
                    custom_name TEXT NOT NULL DEFAULT '',
                    lang TEXT NOT NULL DEFAULT 'te',
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def get_prefs(chat_id: int, user_id: int) -> dict[str, object]:
    key = (chat_id, user_id)
    if key in user_prefs:
        return user_prefs[key]

    prefs = _default_prefs()
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                """
                SELECT mode, character_key, custom_name, lang
                FROM user_settings
                WHERE chat_id = ? AND user_id = ?
                """,
                (chat_id, user_id),
            ).fetchone()
            if row:
                prefs["mode"] = row[0] if row[0] in ("chat", "roleplay") else "roleplay"
                prefs["character"] = resolve_character_key(row[1])
                prefs["custom_name"] = sanitize_custom_name(row[2])
                prefs["lang"] = row[3] or "te"
        finally:
            conn.close()

    user_prefs[key] = prefs
    return prefs


def save_prefs(chat_id: int, user_id: int, prefs: dict[str, object]) -> None:
    user_prefs[(chat_id, user_id)] = prefs
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                """
                INSERT INTO user_settings (chat_id, user_id, mode, character_key, custom_name, lang)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id)
                DO UPDATE SET
                    mode = excluded.mode,
                    character_key = excluded.character_key,
                    custom_name = excluded.custom_name,
                    lang = excluded.lang
                """,
                (
                    chat_id,
                    user_id,
                    str(prefs.get("mode", "roleplay")),
                    str(prefs.get("character", DEFAULT_CHARACTER)),
                    str(prefs.get("custom_name", "")),
                    str(prefs.get("lang", "te")),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def increment_warning_count(chat_id: int, user_id: int) -> int:
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                """
                INSERT INTO link_warnings (chat_id, user_id, warnings)
                VALUES (?, ?, 1)
                ON CONFLICT(chat_id, user_id)
                DO UPDATE SET warnings = warnings + 1
                """,
                (chat_id, user_id),
            )
            conn.commit()
            row = conn.execute(
                "SELECT warnings FROM link_warnings WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
            return int(row[0]) if row else 1
        finally:
            conn.close()


def reset_warning_count(chat_id: int, user_id: int) -> None:
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                "DELETE FROM link_warnings WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            conn.commit()
        finally:
            conn.close()


def grant_subscription(user_id: int, plan_code: str, days: int = SUB_DAYS) -> str:
    now = datetime.now(timezone.utc)
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT expires_at FROM subscriptions WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            base_time = now
            if row:
                try:
                    existing = datetime.fromisoformat(row[0])
                    if existing.tzinfo is None:
                        existing = existing.replace(tzinfo=timezone.utc)
                    if existing > now:
                        base_time = existing
                except ValueError:
                    pass
            new_expiry = (base_time + timedelta(days=days)).isoformat()
            conn.execute(
                """
                INSERT INTO subscriptions (user_id, plan_code, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id)
                DO UPDATE SET plan_code = excluded.plan_code, expires_at = excluded.expires_at
                """,
                (user_id, plan_code, new_expiry),
            )
            conn.commit()
            return new_expiry
        finally:
            conn.close()


def get_active_subscription(user_id: int) -> tuple[str, datetime] | None:
    now = datetime.now(timezone.utc)
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT plan_code, expires_at FROM subscriptions WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if not row:
                return None
            try:
                exp = datetime.fromisoformat(row[1])
            except ValueError:
                return None
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp > now:
                return (row[0], exp)
            return None
        finally:
            conn.close()


def is_vip_free_user(user) -> bool:
    if not user:
        return False
    if user.id in ADMIN_IDS:
        return True
    uname = (getattr(user, "username", None) or "").strip().lstrip("@").lower()
    return bool(uname and uname in FREE_USERNAMES)


def check_and_consume_quota(user) -> tuple[bool, int]:
    if is_vip_free_user(user):
        return (True, -1)
    if get_active_subscription(user.id) is not None:
        return (True, -1)

    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn
