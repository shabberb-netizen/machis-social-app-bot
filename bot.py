import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import telebot
from telebot import types

from roleplay import (
    DEFAULT_CHARACTER,
    DEFAULT_TONE,
    DEFAULT_VIBE,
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

GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()

ADMIN_IDS: set[int] = {
    int(x.strip())
    for x in (os.getenv("ADMIN_IDS") or "").split(",")
    if x.strip().isdigit()
}

# Free VIP accounts (usernames normalized lowercase without '@')
FREE_USERNAMES: set[str] = {
    "basha061987",
    "basha7002",
    "Naru203400", 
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
user_prefs: dict[tuple[int, int], dict[str, object]] = defaultdict(
    lambda: {
        "mode": "roleplay",
        "character": "companion",
        "custom_name": "",
        "tone": DEFAULT_TONE,
        "lang": "te",
        "awaiting_prompt_photo": False,
    }
)


# ---------------------------------------------------------------------------
# SQLite Storage (Warnings, 28-Day Subscriptions, Daily Usage)
# ---------------------------------------------------------------------------
def init_db() -> None:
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
# UI Layout (Clean ReplyKeyboard Without Security Icons)
# ---------------------------------------------------------------------------
def _tick(label: str, active: bool) -> str:
    clean = label.replace("[✓] ", "")
    return f"[✓] {clean}" if active else clean


def build_menu_markup(prefs: dict[str, object]) -> types.ReplyKeyboardMarkup:
    mode = str(prefs.get("mode", "roleplay"))
    role_key = str(prefs.get("character", "companion"))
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
    role_key = str(prefs.get("character", "companion"))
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
# Gemini AI (Text + Image-to-Prompt)
# ---------------------------------------------------------------------------
def _get_gemini_client():
    if not GEMINI_API_KEY:
        return None
    try:
        from google import genai  # type: ignore

        return genai.Client(api_key=GEMINI_API_KEY)
    except Exception as exc:
        print(f"[gemini] init error: {exc}")
        return None


def generate_gemini_text(prompt: str, system_instruction: str = "") -> str | None:
    client = _get_gemini_client()
    if client is None:
        return None
    try:
        from google.genai import types as gtypes  # type: ignore

        config = (
            gtypes.GenerateContentConfig(system_instruction=system_instruction)
            if system_instruction
            else None
        )
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=config,
        )
        text = (getattr(resp, "text", None) or "").strip()
        return text or None
    except Exception as exc:
        print(f"[gemini] text error: {exc}")
        return None


def generate_image_to_prompt(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    client = _get_gemini_client()
    if client is None:
        return "GEMINI_API_KEY set nahi hai."
    try:
        from google.genai import types as gtypes  # type: ignore

        part = gtypes.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        instruction = (
            "Describe this image as a detailed AI image-generation prompt "
            "(subject, pose, lighting, camera, colors, mood), then add a short Hinglish summary."
        )
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[part, instruction],
        )
        text = (getattr(resp, "text", None) or "").strip()
        return text or "Prompt generate nahi ho saka."
    except Exception as exc:
        print(f"[gemini] vision error: {exc}")
        return f"Image-to-prompt error: {exc}"


# ---------------------------------------------------------------------------
# Internal Group Link Moderation (No UI Icons)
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
        print(f"[moderation] delete failed in {chat_id}: {exc}")

    warnings = increment_warning_count(chat_id, user_id)
    mention = format_user_mention(user)

    if warnings < MAX_LINK_WARNINGS:
        try:
            bot.send_message(
                chat_id,
                f"{mention} Warning {warnings}/{MAX_LINK_WARNINGS}: links allowed nahi hain.",
            )
        except Exception as exc:
            print(f"[moderation] warn failed in {chat_id}: {exc}")
    else:
        try:
            bot.ban_chat_member(chat_id, user_id)
            reset_warning_count(chat_id, user_id)
            bot.send_message(
                chat_id,
                f"{mention} ko {MAX_LINK_WARNINGS} warnings ke baad remove kar diya gaya.",
            )
        except Exception as exc:
            print(f"[moderation] ban failed in {chat_id}: {exc}")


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
    key = (message.chat.id, message.from_user.id)
    prefs = user_prefs[key]
    bot.send_message(
        message.chat.id,
        format_status_header(prefs),
        reply_markup=build_menu_markup(prefs),
    )


@bot.message_handler(commands=["roleplay", "rp"])
def handle_roleplay_cmd(message):
    parts = (message.text or "").split(maxsplit=2)
    key = (message.chat.id, message.from_user.id)
    prefs = user_prefs[key]
    prefs["mode"] = "roleplay"
    prefs["awaiting_prompt_photo"] = False
    if len(parts) > 1:
        prefs["character"] = resolve_character_key(parts[1])
    if len(parts) > 2:
        prefs["custom_name"] = sanitize_custom_name(parts[2])
    bot.send_message(
        message.chat.id,
        format_status_header(prefs),
        reply_markup=build_menu_markup(prefs),
    )


@bot.message_handler(commands=["buy", "stars", "unlock_id"])
def handle_buy(message):
    parts = (message.text or "").split()
    target_uid = message.from_user.id
    if len(parts) > 1 and parts[1].isdigit():
        target_uid = int(parts[1])
    _send_stars_invoice(message.chat.id, target_uid)


@bot.pre_checkout_query_handler(func=lambda q: True)
def handle_pre_checkout(query):
    bot.answer_pre_checkout_query(query.id, ok=True)


@bot.message_handler(content_types=["successful_payment"])
def handle_successful_payment(message):
    payload = message.successful_payment.invoice_payload or ""
    target_uid = message.from_user.id
    if payload.startswith("sub28:"):
        part = payload.split(":", 1)[1]
        if part.isdigit():
            target_uid = int(part)
    exp_iso = grant_subscription(target_uid, "stars28", SUB_DAYS)
    bot.reply_to(
        message,
        f"ID {target_uid} unlock ho gayi ({SUB_DAYS} days). Expiry (UTC): {exp_iso}",
    )


@bot.message_handler(commands=["status"])
def handle_status(message):
    user = message.from_user
    if is_vip_free_user(user):
        bot.reply_to(message, "Free VIP account (unlimited).")
        return
    sub = get_active_subscription(user.id)
    if sub:
        plan_code, exp = sub
        bot.reply_to(
            message,
            f"Active: {plan_code}\nExpires (UTC): {exp.strftime('%Y-%m-%d %H:%M')}",
        )
    else:
        bot.reply_to(
            message,
            f"Free limit: {FREE_DAILY_LIMIT}/day. 28-day pass ({STARS_PRICE} Stars): /buy",
        )


@bot.message_handler(commands=["unlock"])
def handle_admin_unlock(message):
    if message.from_user.id not in ADMIN_IDS:
        bot.reply_to(message, "Admin only.")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "Usage: /unlock <user_id> [days]")
        return
    target_uid = int(parts[1])
    days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else SUB_DAYS
    exp_iso = grant_subscription(target_uid, "manual", days)
    bot.reply_to(message, f"Unlocked {target_uid} for {days}d -> {exp_iso}")


# ---------------------------------------------------------------------------
# Photo Handler (Image-to-Prompt)
# ---------------------------------------------------------------------------
@bot.message_handler(content_types=["photo"])
def handle_photo(message):
    user = message.from_user
    allowed, _rem = check_and_consume_quota(user)
    if not allowed:
        bot.reply_to(
            message,
            f"28-day pass expire ya {FREE_DAILY_LIMIT}/day limit full. /buy ({STARS_PRICE} Stars)",
        )
        return

    key = (message.chat.id, user.id)
    prefs = user_prefs[key]
    prefs["awaiting_prompt_photo"] = False

    bot.send_chat_action(message.chat.id, "typing")
    photo = message.photo[-1]
    file_info = bot.get_file(photo.file_id)
    img_bytes = bot.download_file(file_info.file_path)
    out = generate_image_to_prompt(img_bytes, mime_type="image/jpeg")
    bot.send_message(message.chat.id, out, reply_markup=build_menu_markup(prefs))


# ---------------------------------------------------------------------------
# Menu Button Matching & Private Chat
# ---------------------------------------------------------------------------
def _normalize_btn(text: str) -> str:
    return text.replace("[✓]", "").strip().lower()


def _try_handle_menu_button(message, prefs: dict[str, object]) -> bool:
    norm = _normalize_btn(message.text or "")

    if norm == "chat":
        prefs["mode"] = "chat"
        prefs["awaiting_prompt_photo"] = False
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return True

    if norm == "roleplay":
        prefs["mode"] = "roleplay"
        prefs["awaiting_prompt_photo"] = False
        bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
        return True

    if norm == "prompt":
        prefs["awaiting_prompt_photo"] = True
        bot.send_message(
            message.chat.id,
            "Photo bhejein.",
            reply_markup=build_menu_markup(prefs),
        )
        return True

    for key, label in ROLE_BUTTONS:
        if norm == label.lower():
            prefs["character"] = key
            prefs["mode"] = "roleplay"
            prefs["awaiting_prompt_photo"] = False
            bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
            return True

    for code, label, _full in LANG_BUTTONS:
        if norm == label.lower():
            prefs["lang"] = code
            prefs["awaiting_prompt_photo"] = False
            bot.send_message(message.chat.id, format_status_header(prefs), reply_markup=build_menu_markup(prefs))
            return True

    return False


@bot.message_handler(func=lambda m: m.chat.type == "private", content_types=["text"])
def handle_private_text(message):
    user_text = (message.text or "").strip()
    if not user_text:
        return

    user = message.from_user
    key = (message.chat.id, user.id)
    prefs = user_prefs[key]

    if _try_handle_menu_button(message, prefs):
        return

    allowed, remaining = check_and_consume_quota(user)
    if not allowed:
        bot.reply_to(
            message,
            f"Lock active: {FREE_DAILY_LIMIT}/day limit full ya pass expire. /buy ({STARS_PRICE} Stars)",
        )
        return

    history = user_history[key]
    mode = str(prefs.get("mode", "roleplay"))
    lang_code = str(prefs.get("lang", "te"))
    role_key = str(prefs.get("character", DEFAULT_CHARACTER))
    custom_name = str(prefs.get("custom_name", ""))
    tone = str(prefs.get("tone", DEFAULT_TONE))

    lang_name_map = {
        "hi": "Hindi / Hinglish",
        "te": "Telugu",
        "ta": "Tamil",
        "kn": "Kannada",
        "ml": "Malayalam",
        "en": "English",
    }
    preferred_lang = lang_name_map.get(lang_code, "Telugu")

    bot.send_chat_action(message.chat.id, "typing")

    if mode == "roleplay":
        prompt, system_inst = build_roleplay_prompt(
            user_text=user_text,
            history=history,
            vibe=DEFAULT_VIBE,
            tone=tone,
            preferred_lang=preferred_lang,
            character_key=role_key,
            custom_name=custom_name,
            mode="roleplay",
        )
        ai_reply = generate_gemini_text(prompt, system_instruction=system_inst)
        if ai_reply and not ai_reply.lower().startswith("as an ai"):
            reply = clean_roleplay_reply(
                ai_reply,
                brand_name=get_persona_name("roleplay"),
                custom_name=custom_name,
            )
        else:
            raw_off = build_offline_roleplay_reply(
                user_text=user_text,
                character_key=role_key,
                custom_name=custom_name,
                tone=tone,
                history_len=len(history),
                lang_code=lang_code,
                include_prefix=True,
                mode="roleplay",
            )
            reply = clean_roleplay_reply(
                raw_off,
                brand_name=get_persona_name("roleplay"),
                custom_name=custom_name,
            )
        history.append(f"User: {user_text}")
        history.append(f"Ruby: {reply}")
    else:
        persona = get_persona_name("chat")
        ai_reply = generate_gemini_text(
            user_text,
            system_instruction=f"You are {persona}. Reply concisely in {preferred_lang}.",
        )
        reply = ai_reply or f"{persona}: Boliye, kya madad chahiye?"
        history.append(f"User: {user_text}")
        history.append(f"{persona}: {reply}")

    user_history[key] = history[-12:]

    if 0 <= remaining <= 3:
        reply = f"{reply}\n\n(Remaining: {remaining} — /buy)"

    bot.reply_to(message, reply)


if __name__ == "__main__":
    init_db()
    try:
        bot.remove_webhook()
    except Exception as exc:
        print(f"[startup] remove_webhook skipped: {exc}")

    print("Bot polling started...")
    while True:
        try:
            bot.infinity_polling(
                skip_pending=True,
                timeout=30,
                long_polling_timeout=30,
            )
        except Exception as exc:
            print(f"[polling] error: {exc} — retrying in 5s")
            time.sleep(5)
