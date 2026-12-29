import io
import os
import re
import sqlite3
import threading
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
    list_characters,
    resolve_character_key,
    sanitize_custom_name,
)

# ---------------------------------------------------------------------------
# Config & Environment Variables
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
UPI_ID = (os.getenv("UPI_ID") or "your-upi@okaxis").strip()
UPI_NAME = (os.getenv("UPI_NAME") or "Machis Ruby Bot").strip()

DB_PATH = (os.getenv("BOT_DB_PATH") or os.getenv("WARNINGS_DB_PATH") or "bot_data.db").strip()

MAX_LINK_WARNINGS = 3
FREE_DAILY_LIMIT = 15

# Pricing plans (days, price_inr, label)
PLANS: dict[str, tuple[int, int, str]] = {
    "pro30": (30, 99, "Ruby + Machis Pro (30 Days)"),
    "group30": (30, 149, "Group Security Pro (30 Days)"),
    "saver90": (90, 249, "Saver Pack (90 Days)"),
}

# Unwanted link detection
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

# Per-user in-memory state (chat_id, user_id)
user_history: dict[tuple[int, int], list[str]] = defaultdict(list)
user_prefs: dict[tuple[int, int], dict[str, str]] = defaultdict(
    lambda: {
        "mode": "chat",  # "chat" (Machis) | "roleplay" (Ruby)
        "character": DEFAULT_CHARACTER,
        "custom_name": "",
        "tone": DEFAULT_TONE,
        "lang": "hi",
    }
)


# ---------------------------------------------------------------------------
# SQLite Database (Warnings + Subscriptions + Daily Usage)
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


def grant_subscription(user_id: int, plan_code: str, days: int) -> str:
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
    if user_id in ADMIN_IDS:
        return ("admin", datetime.now(timezone.utc) + timedelta(days=3650))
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


def check_and_consume_quota(user_id: int) -> tuple[bool, int]:
    if get_active_subscription(user_id) is not None:
        return (True, -1)
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT count FROM daily_usage WHERE user_id = ? AND day_key = ?",
                (user_id, day_key),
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
                (user_id, day_key, new_count),
            )
            conn.commit()
            return (True, FREE_DAILY_LIMIT - new_count)
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Gemini AI Helper (Text + Image-to-Prompt)
# ---------------------------------------------------------------------------
def _get_gemini_client():
    if not GEMINI_API_KEY:
        return None
    try:
        from google import genai  # type: ignore

        return genai.Client(api_key=GEMINI_API_KEY)
    except Exception as exc:
        print(f"[gemini] client init error: {exc}")
        return None


def generate_gemini_text(prompt: str, system_instruction: str = "") -> str | None:
    client = _get_gemini_client()
    if client is None:
        return None
    try:
        from google.genai import types as gtypes  # type: ignore

        config = None
        if system_instruction:
            config = gtypes.GenerateContentConfig(system_instruction=system_instruction)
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
        return (
            "GEMINI_API_KEY set nahi hai, isliye image-to-prompt offline mode mein hai. "
            "Railway Variables mein GEMINI_API_KEY add karein."
        )
    try:
        from google.genai import types as gtypes  # type: ignore

        part = gtypes.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        instruction = (
            "Analyze this image and return a clear, detailed AI image-generation prompt "
            "(subject, lighting, composition, camera/lens, colors, mood) in English, "
            "followed by a 1-line Hinglish summary."
        )
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[part, instruction],
        )
        text = (getattr(resp, "text", None) or "").strip()
        return text or "Image prompt generate nahi ho saka."
    except Exception as exc:
        print(f"[gemini] vision error: {exc}")
        return f"Image-to-prompt error: {exc}"


# ---------------------------------------------------------------------------
# Anti-Link Moderation Helpers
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


# ---------------------------------------------------------------------------
# Group Anti-Link Handler (Auto-Delete + 1st/2nd Warn + 3rd Ban)
# ---------------------------------------------------------------------------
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
        print(f"[anti-link] delete failed in {chat_id}: {exc}")

    warnings = increment_warning_count(chat_id, user_id)
    mention = format_user_mention(user)

    if warnings < MAX_LINK_WARNINGS:
        try:
            bot.send_message(
                chat_id,
                f"⚠️ {mention}, group mein links allowed nahi hain. "
                f"Warning {warnings}/{MAX_LINK_WARNINGS} — 3rd baar par block kar diya jayega.",
            )
        except Exception as exc:
            print(f"[anti-link] warn failed in {chat_id}: {exc}")
    else:
        try:
            bot.ban_chat_member(chat_id, user_id)
            reset_warning_count(chat_id, user_id)
            bot.send_message(
                chat_id,
                f"🚫 {mention} ko {MAX_LINK_WARNINGS} baar link share karne par group se block kar diya gaya hai.",
            )
        except Exception as exc:
            print(f"[anti-link] ban failed in {chat_id}: {exc}")


# ---------------------------------------------------------------------------
# Commands: Start, Mode Switch, Roleplay, Billing, Admin
# ---------------------------------------------------------------------------
@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    text = (
        "Namaste! Main Machis (general chat) aur Ruby (roleplay) bot hoon.\n\n"
        "Commands:\n"
        "• /chat — Machis general chat mode\n"
        "• /roleplay [role] [name] — Ruby roleplay mode (e.g. /roleplay wife Priya)\n"
        "• /roles — Available roles list\n"
        "• Photo bhejein — Image-to-Prompt\n"
        "• /buy — UPI subscription plans\n"
        "• /status — Apna plan aur daily quota check karein\n"
        "• Group mein unwanted links — Auto-delete, 2 warnings, 3rd ban"
    )
    bot.reply_to(message, text)


@bot.message_handler(commands=["roles"])
def handle_roles(message):
    lines = [f"• {key}: {cfg['label']}" for key, cfg in list_characters()]
    bot.reply_to(message, "Available Roles:\n" + "\n".join(lines))


@bot.message_handler(commands=["chat"])
def handle_chat_mode(message):
    key = (message.chat.id, message.from_user.id)
    user_prefs[key]["mode"] = "chat"
    bot.reply_to(message, f"{get_persona_name('chat')} mode active hai.")


@bot.message_handler(commands=["roleplay", "rp"])
def handle_roleplay_mode(message):
    parts = (message.text or "").split(maxsplit=2)
    key = (message.chat.id, message.from_user.id)
    prefs = user_prefs[key]
    prefs["mode"] = "roleplay"
    if len(parts) > 1:
        prefs["character"] = resolve_character_key(parts[1])
    if len(parts) > 2:
        prefs["custom_name"] = sanitize_custom_name(parts[2])
    role_label = prefs["custom_name"] or prefs["character"].title()
    bot.reply_to(
        message,
        f"{get_persona_name('roleplay')} roleplay active: {role_label} ({prefs['character']}).",
    )


@bot.message_handler(commands=["buy", "plan"])
def handle_buy(message):
    lines = [
        f"💳 Subscription Plans ({UPI_NAME}):",
        f"UPI ID: {UPI_ID}",
        "",
    ]
    for code, (days, price, label) in PLANS.items():
        lines.append(f"• {code} — {label}: ₹{price} ({days} days)")
    lines.append(
        f"\nPayment ke baad apna User ID ({message.from_user.id}) aur UTR/screenshot admin ko bhejein."
    )
    bot.reply_to(message, "\n".join(lines))


@bot.message_handler(commands=["status"])
def handle_status(message):
    uid = message.from_user.id
    sub = get_active_subscription(uid)
    if sub:
        plan_code, exp = sub
        bot.reply_to(
            message,
            f"✅ Active Plan: {plan_code}\nExpires (UTC): {exp.strftime('%Y-%m-%d %H:%M')}",
        )
    else:
        bot.reply_to(
            message,
            f"🆓 Free Tier (Daily limit: {FREE_DAILY_LIMIT} messages). Upgrade ke liye /buy use karein.",
        )


@bot.message_handler(commands=["approve"])
def handle_approve(message):
    if message.from_user.id not in ADMIN_IDS:
        bot.reply_to(message, "Yeh command sirf admin ke liye hai.")
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        bot.reply_to(message, "Usage: /approve <user_id> <days> [plan_code]")
        return
    target_uid = int(parts[1])
    days = int(parts[2])
    plan_code = parts[3] if len(parts) > 3 else "pro30"
    exp_iso = grant_subscription(target_uid, plan_code, days)
    bot.reply_to(
        message,
        f"✅ User {target_uid} ka plan '{plan_code}' ({days} days) active ho gaya. Expiry: {exp_iso}",
    )


# ---------------------------------------------------------------------------
# Image-to-Prompt Handler
# ---------------------------------------------------------------------------
@bot.message_handler(content_types=["photo"])
def handle_photo_to_prompt(message):
    uid = message.from_user.id
    allowed, _rem = check_and_consume_quota(uid)
    if not allowed:
        bot.reply_to(message, "Aaj ki free limit khatam ho gayi hai. Upgrade ke liye /buy use karein.")
        return

    bot.send_chat_action(message.chat.id, "typing")
    photo = message.photo[-1]
    file_info = bot.get_file(photo.file_id)
    img_bytes = bot.download_file(file_info.file_path)
    prompt_out = generate_image_to_prompt(img_bytes, mime_type="image/jpeg")
    bot.reply_to(message, prompt_out)


# ---------------------------------------------------------------------------
# Text Chat & Roleplay Handler (Private Chat)
# ---------------------------------------------------------------------------
@bot.message_handler(func=lambda m: m.chat.type == "private", content_types=["text"])
def handle_private_text(message):
    user_text = (message.text or "").strip()
    if not user_text:
        return

    uid = message.from_user.id
    allowed, remaining = check_and_consume_quota(uid)
    if not allowed:
        bot.reply_to(
            message,
            f"Free daily limit ({FREE_DAILY_LIMIT}) poori ho gayi hai. Unlimited access ke liye /buy karein.",
        )
        return

    key = (message.chat.id, uid)
    prefs = user_prefs[key]
    history = user_history[key]
    mode = prefs["mode"]

    bot.send_chat_action(message.chat.id, "typing")

    if mode == "roleplay":
        role_key = prefs["character"]
        custom_name = prefs["custom_name"]
        tone = prefs["tone"]
        prompt, system_inst = build_roleplay_prompt(
            user_text=user_text,
            history=history,
            vibe=DEFAULT_VIBE,
            tone=tone,
            preferred_lang="Hinglish",
            character_key=role_key,
            custom_name=custom_name,
            mode="roleplay",
        )
        ai_reply = generate_gemini_text(prompt, system_instruction=system_inst)
        if ai_reply and not ai_reply.lower().startswith("as an ai"):
            reply = clean_roleplay_reply(ai_reply, brand_name=get_persona_name("roleplay"), custom_name=custom_name)
        else:
            raw_off = build_offline_roleplay_reply(
                user_text=user_text,
                character_key=role_key,
                custom_name=custom_name,
                tone=tone,
                history_len=len(history),
                lang_code=prefs["lang"],
                include_prefix=True,
                mode="roleplay",
            )
            reply = clean_roleplay_reply(raw_off, brand_name=get_persona_name("roleplay"), custom_name=custom_name)
        history.append(f"User: {user_text}")
        history.append(f"Ruby: {reply}")
        user_history[key] = history[-12:]
    else:
        persona = get_persona_name("chat")
        ai_reply = generate_gemini_text(
            user_text,
            system_instruction=f"You are {persona}, a helpful, concise Indian assistant.",
        )
        reply = ai_reply or f"{persona}: Maine aapka message padh liya — boliye, kya madad chahiye?"
        history.append(f"User: {user_text}")
        history.append(f"{persona}: {reply}")
        user_history[key] = history[-12:]

    if remaining >= 0 and remaining <= 2:
        reply = f"{reply}\n\n(Free messages bache: {remaining} — /buy)"

    bot.reply_to(message, reply)


if __name__ == "__main__":
    init_db()
    print("Bot polling started...")
    bot.infinity_polling(skip_pending=True)
