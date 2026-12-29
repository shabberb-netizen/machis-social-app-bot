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
            row = conn.execute(
                "SELECT count FROM daily_usage WHERE user_id = ? AND day_key = ?",
                (user.id, day_key),
            ).fetchone()
            current = int(row[0]) if row else 0
            if current >= FREE_DAILY_LIMIT:
                return (False, 0)
            new_count = current + 1
            conn.execute(
                """
                INSERT INTO daily_usage (user_id, day_key, count)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, day_key)
                DO UPDATE SET count = excluded.count
                """,
                (user.id, day_key, new_count),
            )
            conn.commit()
            return (True, FREE_DAILY_LIMIT - new_count)
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# UI Layout (Clean ReplyKeyboard)
# ---------------------------------------------------------------------------
def _tick(label: str, active: bool) -> str:
    clean = label.replace("[✓] ", "")
    return f"[✓] {clean}" if active else clean


def build_menu_markup(prefs: dict[str, object]) -> types.ReplyKeyboardMarkup:
    mode = str(prefs.get("mode", "roleplay"))
    role_key = str(prefs.get("character", DEFAULT_CHARACTER))
    lang_code = str(prefs.get("lang", "te"))
    awaiting_prompt = bool(prefs.get("awaiting_prompt_photo", False))

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
    kb.row(
        types.KeyboardButton(_tick("Chat", mode == "chat")),
        types.KeyboardButton(_tick("Roleplay", mode == "roleplay")),
        types.KeyboardButton(_tick("Prompt", awaiting_prompt)),
    )

    role_btns = [
        types.KeyboardButton(_tick(label, role_key == key))
        for key, label in ROLE_BUTTONS
        if key != "companion"
    ]
    for i in range(0, len(role_btns), 3):
        kb.row(*role_btns[i : i + 3])
    kb.row(types.KeyboardButton(_tick("Companion", role_key == "companion")))

    lang_btns = [
        types.KeyboardButton(_tick(label, lang_code == code))
        for code, label, _full in LANG_BUTTONS
    ]
    for i in range(0, len(lang_btns), 3):
        kb.row(*lang_btns[i : i + 3])

    return kb


def format_status_header(prefs: dict[str, object]) -> str:
    mode = str(prefs.get("mode", "roleplay"))
    role_key = str(prefs.get("character", DEFAULT_CHARACTER))
    custom_name = str(prefs.get("custom_name", "")).strip()
    lang_code = str(prefs.get("lang", "te"))

    role_display = custom_name or role_key.title()
    lang_map = {code: full for code, _short, full in LANG_BUTTONS}
    lang_label = lang_map.get(lang_code, "Telugu (తెలుగు)")
    brand = get_persona_name(mode)

    return (
        f"{brand} | Mode: {mode} | Role: {role_key} ({role_display}) | "
        f"Language: {lang_label}"
    )


# ---------------------------------------------------------------------------
# Gemini AI (SDK + REST Fallback for Text & Image-to-Prompt)
# ---------------------------------------------------------------------------
def _gemini_rest_generate(parts: list[dict], system_instruction: str = "") -> str | None:
    if not GEMINI_API_KEY:
        return None
    models_to_try = [GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash"]
    seen: set[str] = set()

    for raw_model in models_to_try:
        model = (raw_model or "").removeprefix("models/").strip()
        if not model or model in seen:
            continue
        seen.add(model)

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={GEMINI_API_KEY}"
        )
        payload: dict[str, object] = {
            "contents": [{"role": "user", "parts": parts}],
        }
        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            candidates = data.get("candidates") or []
            if not candidates:
                continue
            content = candidates[0].get("content") or {}
            out_parts = content.get("parts") or []
            texts = [p.get("text", "") for p in out_parts if isinstance(p, dict)]
            joined = "".join(texts).strip()
            if joined:
                return joined
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="ignore")[:300]
            except Exception:
                pass
            print(f"[gemini-rest] HTTP {exc.code} ({model}): {body}", flush=True)
        except Exception as exc:
            print(f"[gemini-rest] error ({model}): {exc}", flush=True)
    return None


def generate_gemini_text(prompt: str, system_instruction: str = "") -> str | None:
    if not GEMINI_API_KEY:
        print("[gemini] GEMINI_API_KEY missing", flush=True)
        return None

    models_to_try = [GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash"]
    seen: set[str] = set()

    for raw_model in models_to_try:
        model = (raw_model or "").removeprefix("models/").strip()
        if not model or model in seen:
            continue
        seen.add(model)

        try:
            from google import genai  # type: ignore
            from google.genai import types as gtypes  # type: ignore

            client = genai.Client(api_key=GEMINI_API_KEY)
            config = (
                gtypes.GenerateContentConfig(system_instruction=system_instruction)
                if system_instruction
                else None
            )
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
            text = (getattr(resp, "text", None) or "").strip()
            if text:
                return text
        except Exception as exc:
            print(f"[gemini-sdk] text error ({model}): {exc}", flush=True)

    return _gemini_rest_generate(
        parts=[{"text": prompt}],
        system_instruction=system_instruction,
    )


def generate_image_to_prompt(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    if not GEMINI_API_KEY:
        return "GEMINI_API_KEY set nahi hai."

    instruction = (
        "Describe this image as a detailed AI image-generation prompt "
        "(subject, pose, lighting, camera, colors, mood), then add a short Hinglish summary."
    )

    models_to_try = [GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash"]
    seen: set[str] = set()
    b64 = base64.b64encode(image_bytes).decode("ascii")

    for raw_model in models_to_try:
        model = (raw_model or "").removeprefix("models/").strip()
        if not model or model in seen:
            continue
        seen.add(model)

        try:
            from google import genai  # type: ignore
            from google.genai import types as gtypes  # type: ignore

            client = genai.Client(api_key=GEMINI_API_KEY)
            part = gtypes.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            resp = client.models.generate_content(
                model=model,
                contents=[part, instruction],
            )
            text = (getattr(resp, "text", None) or "").strip()
            if text:
                return text
        except Exception as exc:
            print(f"[gemini-sdk] vision error ({model}): {exc}", flush=True)

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={GEMINI_API_KEY}"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": mime_type, "data": b64}},
                        {"text": instruction},
                    ],
                }
            ]
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            candidates = data.get("candidates") or []
            if candidates:
                parts = (candidates[0].get("content") or {}).get("parts") or []
                joined = "".join(
                    p.get("text", "") for p in parts if isinstance(p, dict)
                ).strip()
                if joined:
                    return joined
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="ignore")[:250]
            except Exception:
                pass
            print(
                f"[gemini-rest] vision HTTP {exc.code} ({model}): {body}",
                flush=True,
            )
        except Exception as exc:
            print(f"[gemini-rest] vision error ({model}): {exc}", flush=True)

    return (
        "Prompt generate nahi ho saka. "
        "Railway logs mein [gemini-rest] vision HTTP check karein."
    )


# ---------------------------------------------------------------------------
# Internal Group Link Moderation
# ---------------------------------------------------------------------------
def _is_allowed_url(url_or_text: str) -> bool:
    if not ALLOWED_DOMAINS:
        return False
    low = url_or_text.lower()
    return any(domain in low for domain in ALLOWED_DOMAINS)


def has_unwanted_link(message) -> bool:
    text = message.text or message.caption or ""
    entities = (message.entities or []) + (message.caption_entities or [])

    for entity in entities:
        if entity.type == "url":
            raw_url = text[entity.offset : entity.offset + entity.length]
            if not _is_allowed_url(raw_url):
                return True
        elif entity.type == "text_link" and entity.url:
            if not _is_allowed_url(entity.url):
                return True

    for match in LINK_REGEX.finditer(text):
        if not _is_allowed_url(text[match.start() :]):
            return True

    for match in DOMAIN_REGEX.finditer(text):
        candidate = match.group(0)
        if "@" in text[max(0, match.start() - 1) : match.start() + 1]:
            continue
        if not _is_allowed_url(candidate):
            return True

    return False


def is_group_admin(chat_id: int, user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


def format_user_mention(user) -> str:
    if getattr(user, "username", None):
        return f"@{user.username}"
    return (getattr(user, "first_name", None) or "User").strip()


@bot.message_handler(
    func=lambda m: m.chat.type in ("group", "supergroup") and has_unwanted_link(m),
    content_types=["text", "photo", "video", "document", "animation", "audio", "voice"],
)
def handle_group_link_moderation(message):
    user = message.from_user
    if not user:
        return

    chat_id = message.chat.id
    user_id = user.id
    if is_group_admin(chat_id, user_id):
        return

    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception as exc:
        print(f"[moderation] delete failed in {chat_id}: {exc}", flush=True)

    warnings = increment_warning_count(chat_id, user_id)
    mention = format_user_mention(user)

    if warnings < MAX_LINK_WARNINGS:
        try:
            bot.send_message(
                chat_id,
                f"{mention} Warning {warnings}/{MAX_LINK_WARNINGS}: links allowed nahi hain.",
            )
        except Exception as exc:
            print(f"[moderation] warn failed in {chat_id}: {exc}", flush=True)
    else:
        try:
            bot.ban_chat_member(chat_id, user_id)
            reset_warning_count(chat_id, user_id)
            bot.send_message(
                chat_id,
                f"{mention} ko {MAX_LINK_WARNINGS} warnings ke baad remove kar diya gaya.",
            )
        except Exception as exc:
            print(f"[moderation] ban failed in {chat_id}: {exc}", flush=True)


# ---------------------------------------------------------------------------
# Commands & Telegram Stars 28-Day Unlock
# ---------------------------------------------------------------------------
def _send_stars_invoice(chat_id: int, target_user_id: int) -> None:
    prices = [types.LabeledPrice(label="28 Days Access", amount=STARS_PRICE)]
    bot.send_invoice(
        chat_id=chat_id,
        title="28 Days Pass",
        description=f"ID {target_user_id} ke liye {SUB_DAYS} days unlock ({STARS_PRICE} Stars).",
        invoice_payload=f"sub28:{target_user_id}",
        provider_token="",
        currency="XTR",
        prices=prices,
    )


@bot.message_handler(commands=["start", "menu", "help"])
def handle_start(message):
    user = message.from_user
    if not user:
        return
    prefs = get_prefs(message.chat.id, user.id)
    bot.send_message(
        message.chat.id,
        format_status_header(prefs),
        reply_markup=build_menu_markup(prefs),
    )


@bot.message_handler(commands=["roleplay", "rp"])
def handle_roleplay_cmd(message):
    user = message.from_user
    if not user:
        return
    parts = (message.text or "").split(maxsplit=2)
    prefs = get_prefs(message.chat.id, user.id)
    prefs["mode"] = "roleplay"
    prefs["awaiting_prompt_photo"] = False
    if len(parts) > 1:
        prefs["character"] = resolve_character_key(parts[1])
    if len(parts) > 2:
        prefs["custom_name"] = sanitize_custom_name(parts[2])
    save_prefs(message.chat.id, user.id, prefs)
    bot.send_message(
        message.chat.id,
        format_status_header(prefs),
        reply_markup=build_menu_markup(prefs),
    )


@bot.message_handler(commands=["buy", "stars", "unlock_id"])
def handle_buy(message):
    user = message.from_user
    if not user:
        return
    parts = (message.text or "").split()
    target_user_id = user.id
    if len(parts) > 1:
        raw_id = parts[1].strip()
        if raw_id.isdigit():
            target_user_id = int(raw_id)
        else:
            bot.reply_to(message, "Usage: /unlock_id <numeric_user_id>")
            return
    _send_stars_invoice(message.chat.id, target_user_id)


@bot.message_handler(commands=["status"])
def handle_status(message):
    user = message.from_user
    if not user:
        return
    prefs = get_prefs(message.chat.id, user.id)
    sub = get_active_subscription(user.id)
    if is_vip_free_user(user):
        plan_text = "VIP / Admin (Unlimited)"
    elif sub:
        plan_text = f"{sub[0]} (till {sub[1].strftime('%Y-%m-%d')})"
    else:
        plan_text = f"Free ({FREE_DAILY_LIMIT}/day)"

    bot.send_message(
        message.chat.id,
        f"{format_status_header(prefs)}\nPlan: {plan_text}",
        reply_markup=build_menu_markup(prefs),
    )


@bot.pre_checkout_query_handler(func=lambda q: True)
def handle_pre_checkout(pre_checkout_query):
    bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@bot.message_handler(content_types=["successful_payment"])
def handle_successful_payment(message):
    user = message.from_user
    if not user:
        return
    payment = message.successful_payment
    payload = (payment.invoice_payload or "").strip()
    target_id = user.id
    if payload.startswith("sub28:"):
        raw = payload.split(":", 1)[1].strip()
        if raw.isdigit():
            target_id = int(raw)

    expiry = grant_subscription(target_id, "stars_28d", SUB_DAYS)
    bot.send_message(
        message.chat.id,
        f"Payment received! ID {target_id} ka {SUB_DAYS}-day pass active hai (expiry: {expiry[:10]}).",
    )


# ---------------------------------------------------------------------------
# Photo -> Prompt Handler
# ---------------------------------------------------------------------------
@bot.message_handler(content_types=["photo"])
def handle_photo(message):
    user = message.from_user
    if not user:
        return

    prefs = get_prefs(message.chat.id, user.id)
    allowed, _rem = check_and_consume_quota(user)
    if not allowed:
        bot.reply_to(message, "Aaj ki free limit khatam ho gayi. /buy use karein.")
        return

    try:
        photo = message.photo[-1]
        file_info = bot.get_file(photo.file_id)
        img_bytes = bot.download_file(file_info.file_path)
    except Exception as exc:
        print(f"[photo] download failed: {exc}", flush=True)
        bot.reply_to(message, "Photo download nahi ho saki, dobara bhejein.")
        return

    prefs["awaiting_prompt_photo"] = False
    save_prefs(message.chat.id, user.id, prefs)

    bot.send_chat_action(message.chat.id, "typing")
    result = generate_image_to_prompt(img_bytes, "image/jpeg")
    bot.reply_to(message, result, reply_markup=build_menu_markup(prefs))


# ---------------------------------------------------------------------------
# ReplyKeyboard Buttons & Text Chat / Roleplay
# ---------------------------------------------------------------------------
ROLE_LABEL_TO_KEY = {label.lower(): key for key, label in ROLE_BUTTONS}
LANG_LABEL_TO_CODE = {short.lower(): code for code, short, _full in LANG_BUTTONS}


def _strip_tick(text: str) -> str:
    return text.replace("[✓] ", "").strip()


@bot.message_handler(func=lambda m: bool(m.text), content_types=["text"])
def handle_text(message):
    user = message.from_user
    if not user:
        return

    raw_text = (message.text or "").strip()
    clean_text = _strip_tick(raw_text)
    low = clean_text.lower()

    prefs = get_prefs(message.chat.id, user.id)

    # Menu toggles
    if low == "chat":
        prefs["mode"] = "chat"
        prefs["awaiting_prompt_photo"] = False
        save_prefs(message.chat.id, user.id, prefs)
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return

    if low == "roleplay":
        prefs["mode"] = "roleplay"
        prefs["awaiting_prompt_photo"] = False
        save_prefs(message.chat.id, user.id, prefs)
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return

    if low == "prompt":
        prefs["awaiting_prompt_photo"] = True
        save_prefs(message.chat.id, user.id, prefs)
        bot.send_message(
            message.chat.id,
            "Ek photo bhejein, main uska AI prompt bana dunga.",
            reply_markup=build_menu_markup(prefs),
        )
        return

    if low in ROLE_LABEL_TO_KEY:
        prefs["mode"] = "roleplay"
        prefs["character"] = ROLE_LABEL_TO_KEY[low]
        prefs["awaiting_prompt_photo"] = False
        save_prefs(message.chat.id, user.id, prefs)
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return

    if low in LANG_LABEL_TO_CODE:
        prefs["lang"] = LANG_LABEL_TO_CODE[low]
        save_prefs(message.chat.id, user.id, prefs)
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return

    # Quota check
    allowed, _rem = check_and_consume_quota(user)
    if not allowed:
        bot.reply_to(message, "Aaj ki free limit khatam ho gayi. /buy use karein.")
        return

    history_key = (message.chat.id, user.id)
    history = user_history[history_key]
    history.append(f"User: {clean_text}")
    user_history[history_key] = history[-10:]

    mode = str(prefs.get("mode", "roleplay"))
    char_key = str(prefs.get("character", DEFAULT_CHARACTER))
    custom_name = str(prefs.get("custom_name", ""))
    lang_code = str(prefs.get("lang", "te"))

    system_prompt = _make_system_prompt(
        mode=mode,
        character_key=char_key,
        custom_name=custom_name,
        lang_code=lang_code,
        history=history,
    )

    bot.send_chat_action(message.chat.id, "typing")
    reply = generate_gemini_text(clean_text, system_instruction=system_prompt)
    if not reply:
        reply = _make_offline_reply(
            user_text=clean_text,
            character_key=char_key,
            custom_name=custom_name,
            lang_code=lang_code,
        )

    reply = clean_roleplay_reply(reply)
    history.append(f"Assistant: {reply}")
    user_history[history_key] = history[-10:]

    bot.reply_to(message, reply, reply_markup=build_menu_markup(prefs))


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    init_db()
    print("[bot] starting polling...", flush=True)
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
