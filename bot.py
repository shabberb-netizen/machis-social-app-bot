import os
import re
import sqlite3
import threading
from collections import defaultdict

import telebot

from roleplay import (
    DEFAULT_CHARACTER,
    DEFAULT_TONE,
    build_offline_roleplay_reply,
    build_roleplay_prompt,
    clean_roleplay_reply,
    get_persona_name,
    resolve_character_key,
)

BOT_TOKEN = (
    os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
).strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable set nahi hai.")

MAX_LINK_WARNINGS = 3
DB_PATH = os.getenv("WARNINGS_DB_PATH", "link_warnings.db")

# Unwanted / external links detect karne ke liye patterns
LINK_REGEX = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|discord\.gg/|bit\.ly/|tinyurl\.com/)",
    re.IGNORECASE,
)
DOMAIN_REGEX = re.compile(
    r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[^\s]*)?\b",
    re.IGNORECASE,
)

# Agar kisi domain ko allow karna ho to yahan add karein (lowercase)
ALLOWED_DOMAINS: set[str] = set()

bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None)
db_lock = threading.Lock()
user_history: dict[tuple[int, int], list[str]] = defaultdict(list)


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
            conn.commit()
        finally:
            conn.close()


def get_warning_count(chat_id: int, user_id: int) -> int:
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT warnings FROM link_warnings WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
            return int(row[0]) if row else 0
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


def _is_allowed_url(url_or_text: str) -> bool:
    if not ALLOWED_DOMAINS:
        return False
    low = url_or_text.lower()
    return any(domain in low for domain in ALLOWED_DOMAINS)


def has_unwanted_link(message) -> bool:
    text = message.text or message.caption or ""
    entities = (message.entities or []) + (message.caption_entities or [])

    # 1. Telegram entities check (url / text_link)
    for entity in entities:
        if entity.type == "url":
            raw_url = text[entity.offset : entity.offset + entity.length]
            if not _is_allowed_url(raw_url):
                return True
        elif entity.type == "text_link" and entity.url:
            if not _is_allowed_url(entity.url):
                return True

    # 2. Explicit link regex check
    for match in LINK_REGEX.finditer(text):
        snippet = text[match.start() :]
        if not _is_allowed_url(snippet):
            return True

    # 3. Plain domain check (e.g. example.com/xyz)
    for match in DOMAIN_REGEX.finditer(text):
        candidate = match.group(0)
        if "@" in text[max(0, match.start() - 1) : match.start() + 1]:
            continue
        if not _is_allowed_url(candidate):
            return True

    return False


def is_group_admin(chat_id: int, user_id: int) -> bool:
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

    # 1. Unwanted link message turant delete karein
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception as exc:
        print(f"[anti-link] delete failed in {chat_id}: {exc}")

    # 2. Warning count update karein (1st, 2nd warning -> 3rd ban)
    warnings = increment_warning_count(chat_id, user_id)
    mention = format_user_mention(user)

    if warnings < MAX_LINK_WARNINGS:
        try:
            bot.send_message(
                chat_id,
                f"⚠️ {mention}, group mein links allowed nahi hain. "
                f"Warning {warnings}/{MAX_LINK_WARNINGS} — 3rd baar link bhejne par block kar diya jayega.",
            )
        except Exception as exc:
            print(f"[anti-link] warning send failed in {chat_id}: {exc}")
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


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    persona = get_persona_name("chat")
    bot.reply_to(
        message,
        f"Namaste! Main {persona} hoon. General chat ke liye {persona} aur roleplay ke liye Ruby active hai.",
    )


@bot.message_handler(commands=["rp"])
def handle_rp_command(message):
    parts = (message.text or "").split(maxsplit=2)
    role_key = resolve_character_key(parts[1] if len(parts) > 1 else DEFAULT_CHARACTER)
    prompt_text = parts[2] if len(parts) > 2 else "Hi"

    key = (message.chat.id, message.from_user.id)
    history = user_history[key]

    # Yahan aap apna LLM call laga sakte hain; fallback offline roleplay reply hai:
    _prompt, _system = build_roleplay_prompt(
        user_text=prompt_text,
        history=history,
        tone=DEFAULT_TONE,
        character_key=role_key,
        mode="roleplay",
    )
    reply = build_offline_roleplay_reply(
        user_text=prompt_text,
        character_key=role_key,
        tone=DEFAULT_TONE,
        history_len=len(history),
        lang_code="hi",
        include_prefix=True,
        mode="roleplay",
    )
    reply = clean_roleplay_reply(reply, brand_name=get_persona_name("roleplay"))
    history.append(f"User: {prompt_text}")
    history.append(f"Ruby: {reply}")
    user_history[key] = history[-12:]
    bot.reply_to(message, reply)


@bot.message_handler(func=lambda m: m.chat.type == "private", content_types=["text"])
def handle_private_chat(message):
    text = (message.text or "").strip()
    if not text:
        return
    persona = get_persona_name("chat")
    bot.reply_to(message, f"{persona}: Maine aapka message padh liya — boliye, kya madad chahiye?")


if __name__ == "__main__":
    init_db()
    print("Bot polling started...")
    bot.infinity_polling(skip_pending=True)
