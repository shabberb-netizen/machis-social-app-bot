import asyncio
import base64
from collections import defaultdict
from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import re
import time
import requests

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Update,
)
from telegram.constants import ChatAction, ChatType
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)

from prompt_engine import PromptEngine
from roleplay import (
    DEFAULT_CHARACTER,
    DEFAULT_VIBE,
    build_roleplay_prompt,
    clean_roleplay_reply,
    get_character_config,
    list_characters,
    looks_robotic,
    resolve_character_key,
    sanitize_custom_name,
    update_memory_after_turn,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)

MAINTENANCE_FILE = BASE_DIR / "bot_updating.flag"
LANG_STATE_FILE = DATA_DIR / "user_languages.json"
USERS_FILE = DATA_DIR / "known_users.json"
ROLEPLAY_STATE_FILE = DATA_DIR / "roleplay_profiles.json"
USAGE_STATE_FILE = DATA_DIR / "usage_stars.json"
WARNINGS_STATE_FILE = DATA_DIR / "group_warnings.json"
CODES_FILE = BASE_DIR / "prompt_codes.json"
FALLBACK_CODES_FILE = BASE_DIR / "prompt_code.json"

BRAND_NAME = "Machis"
LOG_CHAT_ID = os.getenv("LOG_CHAT_ID", "").strip()

# --- Quota & Telegram Stars Config ---
FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "50"))
DAY_PASS_LIMIT = int(os.getenv("DAY_PASS_LIMIT", "200"))
DAY_PASS_STARS = int(os.getenv("DAY_PASS_STARS", "2"))

STARS_PRICE = int(os.getenv("STARS_PRICE", "20"))
STAR_PASS_DAYS = int(os.getenv("STAR_PASS_DAYS", "30"))

# --- Security & Image Config ---
MAX_LINK_WARNINGS = int(os.getenv("MAX_LINK_WARNINGS", "3"))
STABILITY_API_KEY = os.getenv("STABILITY_API_KEY", "").strip()
STABILITY_URL = "https://api.stability.ai/v2beta/stable-image/generate/core"
BLOCKED_IMAGE_WORDS = {
    "nsfw",
    "nudity",
    "nude",
    "violence",
    "gore",
    "blood",
    "hate",
    "harass",
    "abuse",
    "illegal",
    "weapon",
    "bomb",
}
LINK_PATTERN = re.compile(
    r"(https?://|t\.me/|telegram\.me/|telegram\.dog/|www\.|discord\.gg/|bit\.ly/|tinyurl\.com/)",
    re.IGNORECASE,
)


def _parse_owner_ids() -> set[int]:
    raw = os.getenv("OWNER_IDS", "").strip()
    ids: set[int] = {6807954930, 2034005188, 7705404550}
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def _parse_owner_usernames() -> set[str]:
    defaults = {"basha061987", "basha7002", "Naru203400"}
    raw = os.getenv("OWNER_USERNAMES", "").strip()
    for part in raw.split(","):
        cleaned = part.strip().lstrip("@").lower()
        if cleaned:
            defaults.add(cleaned)
    return defaults


OWNER_IDS: set[int] = _parse_owner_ids()
OWNER_USERNAMES: set[str] = _parse_owner_usernames()

SUPPORTED_LANGUAGES = {
    "hi": "Hindi (हिंदी)",
    "te": "Telugu (తెలుగు)",
    "ta": "Tamil (தமிழ்)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "en": "English",
    "hinglish": "Hinglish",
    "auto": "Auto (Indian languages)",
}

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("machis_bot")

BOT_TOKEN = (
    os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or ""
).strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

try:
    from model import get_model_config
    _cfg = get_model_config()
    TEXT_MODEL = _cfg["text_model"]
    IMAGE_MODEL = _cfg["image_model"]
except Exception:
    TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
    IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
CLEAN_PLAIN_TEXT_RULE = (
    " Output plain text only. Never use **, ***, ###, ---, or > blockquotes."
)
GEMINI_TIMEOUT_SEC = 25.0
prompt_engine = PromptEngine(CODES_FILE if CODES_FILE.exists() else FALLBACK_CODES_FILE)


def _current_day_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _now_ts() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def is_bot_updating() -> bool:
    env_flag = os.getenv("BOT_UPDATING", "").strip().lower() in {"1", "true", "yes", "on"}
    return env_flag or MAINTENANCE_FILE.exists()


def _load_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8-sig").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_dict(path: Path, data: dict) -> None:
    try:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed saving %s: %s", path.name, exc)


# --- Group Warnings / Link Security ---
WARNINGS_LOCK = asyncio.Lock()


def _contains_unwanted_link(text: str, entities=None) -> bool:
    if text and LINK_PATTERN.search(text):
        return True
    if entities:
        for ent in entities:
            if ent.type in {"url", "text_link"}:
                return True
    return False


async def _is_chat_admin(update: Update, uid: int) -> bool:
    chat = update.effective_chat
    if not chat or chat.type == ChatType.PRIVATE:
        return True
    username = update.effective_user.username if update.effective_user else None
    if is_owner_free(uid, username):
        return True
    try:
        member = await chat.get_member(uid)
        return member.status in {"administrator", "creator"}
    except Exception:
        return False


async def _record_warning(chat_id: int, uid: int) -> int:
    async with WARNINGS_LOCK:
        data = _load_json_dict(WARNINGS_STATE_FILE)
        chat_key = str(chat_id)
        user_key = str(uid)
        chat_map = data.get(chat_key)
        if not isinstance(chat_map, dict):
            chat_map = {}
        count = int(chat_map.get(user_key, 0)) + 1
        chat_map[user_key] = count
        data[chat_key] = chat_map
        _save_json_dict(WARNINGS_STATE_FILE, data)
        return count


async def _reset_warning(chat_id: int, uid: int) -> None:
    async with WARNINGS_LOCK:
        data = _load_json_dict(WARNINGS_STATE_FILE)
        chat_key = str(chat_id)
        user_key = str(uid)
        chat_map = data.get(chat_key)
        if isinstance(chat_map, dict) and user_key in chat_map:
            del chat_map[user_key]
            data[chat_key] = chat_map
            _save_json_dict(WARNINGS_STATE_FILE, data)


async def enforce_group_security(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    msg = update.message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user:
        return False
    if chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return False
    if await _is_chat_admin(update, user.id):
        return False

    text = msg.text or msg.caption or ""
    entities = list(msg.entities or []) + list(msg.caption_entities or [])
    if not _contains_unwanted_link(text, entities):
        return False

    try:
        await msg.delete()
    except Exception as exc:
        logger.warning("Could not delete link message: %s", exc)

    warnings = await _record_warning(chat.id, user.id)
    mention = user.mention_html() if user.first_name else f"User {user.id}"

    if warnings >= MAX_LINK_WARNINGS:
        try:
            await chat.ban_member(user.id)
            await _reset_warning(chat.id, user.id)
            await context.bot.send_message(
                chat_id=chat.id,
                text=f"{mention} ko {MAX_LINK_WARNINGS} link warnings ke baad group se remove kar diya gaya hai.",
                parse_mode="HTML",
            )
            await log_activity(context, update, "GROUP_BAN_LINK", f"Banned uid={user.id}")
        except Exception as exc:
            logger.warning("Ban failed: %s", exc)
            await context.bot.send_message(
                chat_id=chat.id,
                text=f"{mention}: {MAX_LINK_WARNINGS} warnings poori ho gayi hain. Admins please remove karein.",
                parse_mode="HTML",
            )
    else:
        left = MAX_LINK_WARNINGS - warnings
        await context.bot.send_message(
            chat_id=chat.id,
            text=(
                f"{mention}, is group mein links allowed nahi hain. "
                f"Warning {warnings}/{MAX_LINK_WARNINGS} ({left} baaki)."
            ),
            parse_mode="HTML",
        )
        await log_activity(context, update, "GROUP_WARN_LINK", f"Warn {warnings} uid={user.id}")
    return True


def _load_user_langs() -> dict[str, str]:
    return _load_json_dict(LANG_STATE_FILE)


def _save_user_lang(user_id: int, lang_code: str) -> None:
    state = _load_user_langs()
    state[str(user_id)] = lang_code
    _save_json_dict(LANG_STATE_FILE, state)


def get_user_lang(user_id: int) -> str:
    lang = _load_user_langs().get(str(user_id), "hi")
    return lang if lang in SUPPORTED_LANGUAGES else "hi"


def _load_known_users() -> set[int]:
    if not USERS_FILE.exists():
        return set()
    try:
        data = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {int(x) for x in data}
    except Exception:
        pass
    return set()


def track_user(uid: int) -> int:
    users = _load_known_users()
    users.add(int(uid))
    try:
        USERS_FILE.write_text(json.dumps(sorted(users)), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed to save known users: %s", exc)
    return len(users)


def _load_roleplay_profiles() -> dict[str, dict[str, str]]:
    return _load_json_dict(ROLEPLAY_STATE_FILE)


def get_roleplay_profile(uid: int) -> dict[str, str]:
    prof = _load_roleplay_profiles().get(str(uid), {})
    if not isinstance(prof, dict):
        prof = {}
    char_key = resolve_character_key(prof.get("character") or DEFAULT_CHARACTER)
    custom_name = sanitize_custom_name(prof.get("name"))
    return {"character": char_key, "name": custom_name}


def save_roleplay_profile(
    uid: int, character: str | None = None, name: str | None = None
) -> dict[str, str]:
    all_profiles = _load_roleplay_profiles()
    current = get_roleplay_profile(uid)
    if character is not None:
        current["character"] = resolve_character_key(character)
    if name is not None:
        current["name"] = sanitize_custom_name(name)
    all_profiles[str(uid)] = current
    _save_json_dict(ROLEPLAY_STATE_FILE, all_profiles)
    return current


# --- Usage & Stars Quota ---
USAGE_LOCK = asyncio.Lock()


def _get_user_usage_record(data: dict, uid: int) -> dict:
    key = str(uid)
    rec = data.get(key)
    if not isinstance(rec, dict):
        rec = {}
    day = _current_day_key()
    if rec.get("day") != day:
        rec["day"] = day
        rec["count"] = 0
    rec.setdefault("count", 0)
    rec.setdefault("day_pass_until", 0)
    rec.setdefault("paid_until", 0)
    rec.setdefault("stars_paid_total", 0)
    rec.setdefault("activation_logs", [])
    data[key] = rec
    return rec


def is_owner_free(uid: int, username: str | None = None) -> bool:
    if int(uid) in OWNER_IDS:
        return True
    if username is not None and username.strip().lstrip("@").lower() in OWNER_USERNAMES:
        return True
    return False


def get_quota_status(uid: int, username: str | None = None) -> dict:
    if is_owner_free(uid, username):
        return {
            "unlimited": True,
            "monthly_active": True,
            "day_pass_active": False,
            "used": 0,
            "limit": FREE_DAILY_LIMIT,
            "remaining": 999999,
            "paid_until": 0,
        }
    data = _load_json_dict(USAGE_STATE_FILE)
    rec = _get_user_usage_record(data, uid)
    now = _now_ts()
    paid_until = int(rec.get("paid_until") or 0)
    day_pass_until = int(rec.get("day_pass_until") or 0)
    monthly_active = paid_until > now
    day_pass_active = day_pass_until > now and not monthly_active
    limit = DAY_PASS_LIMIT if day_pass_active else FREE_DAILY_LIMIT
    used = int(rec.get("count") or 0)
    remaining = 999999 if monthly_active else max(0, limit - used)
    return {
        "unlimited": False,
        "monthly_active": monthly_active,
        "day_pass_active": day_pass_active,
        "used": used,
        "limit": limit,
        "remaining": remaining,
        "paid_until": paid_until if monthly_active else day_pass_until,
    }


async def check_and_consume_quota(uid: int, username: str | None = None) -> tuple[bool, dict]:
    if is_owner_free(uid, username):
        return True, get_quota_status(uid, username)
    async with USAGE_LOCK:
        data = _load_json_dict(USAGE_STATE_FILE)
        rec = _get_user_usage_record(data, uid)
        now = _now_ts()
        paid_until = int(rec.get("paid_until") or 0)
        day_pass_until = int(rec.get("day_pass_until") or 0)
        used = int(rec.get("count") or 0)

        if paid_until > now:
            rec["count"] = used + 1
            _save_json_dict(USAGE_STATE_FILE, data)
            return True, {
                "unlimited": False,
                "monthly_active": True,
                "day_pass_active": False,
                "used": rec["count"],
                "limit": FREE_DAILY_LIMIT,
                "remaining": 999999,
                "paid_until": paid_until,
            }

        if day_pass_until > now:
            if used < DAY_PASS_LIMIT:
                rec["count"] = used + 1
                _save_json_dict(USAGE_STATE_FILE, data)
                return True, {
                    "unlimited": False,
                    "monthly_active": False,
                    "day_pass_active": True,
                    "used": rec["count"],
                    "limit": DAY_PASS_LIMIT,
                    "remaining": max(0, DAY_PASS_LIMIT - rec["count"]),
                    "paid_until": day_pass_until,
                }
            return False, {
                "unlimited": False,
                "monthly_active": False,
                "day_pass_active": True,
                "used": used,
                "limit": DAY_PASS_LIMIT,
                "remaining": 0,
                "paid_until": day_pass_until,
            }

        if used < FREE_DAILY_LIMIT:
            rec["count"] = used + 1
            _save_json_dict(USAGE_STATE_FILE, data)
            return True, {
                "unlimited": False,
                "monthly_active": False,
                "day_pass_active": False,
                "used": rec["count"],
                "limit": FREE_DAILY_LIMIT,
                "remaining": max(0, FREE_DAILY_LIMIT - rec["count"]),
                "paid_until": 0,
            }
        return False, {
            "unlimited": False,
            "monthly_active": False,
            "day_pass_active": False,
            "used": used,
            "limit": FREE_DAILY_LIMIT,
            "remaining": 0,
            "paid_until": 0,
        }


async def grant_stars_pass(uid: int, stars_amount: int, plan_type: str, charge_id: str) -> int:
    async with USAGE_LOCK:
        data = _load_json_dict(USAGE_STATE_FILE)
        rec = _get_user_usage_record(data, uid)
        now = _now_ts()
        if plan_type == "day":
            current_until = int(rec.get("day_pass_until") or 0)
            base = current_until if current_until > now else now
            new_until = base + 86400
            rec["day_pass_until"] = new_until
        else:
            current_until = int(rec.get("paid_until") or 0)
            base = current_until if current_until > now else now
            new_until = base + (STAR_PASS_DAYS * 86400)
            rec["paid_until"] = new_until

        rec["stars_paid_total"] = int(rec.get("stars_paid_total") or 0) + int(stars_amount)
        logs = rec.get("activation_logs")
        if not isinstance(logs, list):
            logs = []
        logs.append(
            {
                "ts": now,
                "plan": plan_type,
                "stars": int(stars_amount),
                "charge_id": charge_id,
                "until": new_until,
            }
        )
        rec["activation_logs"] = logs[-20:]
        _save_json_dict(USAGE_STATE_FILE, data)
        return new_until


async def send_day_pass_invoice(message_target, uid: int) -> None:
    prices = [LabeledPrice(label=f"{BRAND_NAME} 1-Day Pass ({DAY_PASS_LIMIT} msgs)", amount=DAY_PASS_STARS)]
    await message_target.reply_invoice(
        title=f"{BRAND_NAME} 1-Day Access",
        description=(
            f"Sirf {DAY_PASS_STARS} Telegram Stars mein aaj ke liye {DAY_PASS_LIMIT} messages ki limit unlock karein."
        ),
        payload=f"stars_day:{uid}:{_current_day_key()}",
        provider_token="",
        currency="XTR",
        prices=prices,
    )


async def send_monthly_pass_invoice(message_target, uid: int) -> None:
    prices = [LabeledPrice(label=f"{BRAND_NAME} Monthly Pass ({STAR_PASS_DAYS} days)", amount=STARS_PRICE)]
    await message_target.reply_invoice(
        title=f"{BRAND_NAME} Monthly Access",
        description=(
            f"{STARS_PRICE} Telegram Stars se {STAR_PASS_DAYS} din unlimited chat, roleplay aur image unlock karein."
        ),
        payload=f"stars_monthly:{uid}:{_current_day_key()}",
        provider_token="",
        currency="XTR",
        prices=prices,
    )


async def send_quota_limit_prompt(update: Update, uid: int) -> None:
    if not update.message:
        return
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"1-Day Pass ({DAY_PASS_STARS}★ - {DAY_PASS_LIMIT} msgs)",
                    callback_data="stars:buy_day",
                )
            ],
            [
                InlineKeyboardButton(
                    f"Monthly Pass ({STARS_PRICE}★ - {STAR_PASS_DAYS} days)",
                    callback_data="stars:buy_monthly",
                )
            ],
        ]
    )
    msg_text = (
        f"Aapki aaj ki limit ({FREE_DAILY_LIMIT} free messages) poori ho gayi hai.\n"
        "Aage baat karne ke liye neeche se apna pass chunein:"
    )
    await update.message.reply_text(msg_text, reply_markup=kb)


# --- User State ---
USER_MODE: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}
USER_LOCKS: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

# Image Studio State:
# stage: None | "prompt_wait_photo" | "prompt_wait_text" | "swap_wait_face" | "swap_wait_dress"
IMAGE_STUDIO_STATE: dict[int, dict] = {}
IMAGE_MENU_OPEN: dict[int, bool] = {}


def _reset_image_studio(uid: int) -> None:
    IMAGE_STUDIO_STATE[uid] = {
        "submode": None,
        "stage": None,
        "base_photo": None,
        "face_photo": None,
        "dress_photo": None,
    }


async def log_activity(
    context: ContextTypes.DEFAULT_TYPE,
    update: Update,
    action: str,
    detail: str = "",
) -> None:
    if not LOG_CHAT_ID:
        return
    try:
        log_chat_id = int(LOG_CHAT_ID)
    except ValueError:
        return
    user = update.effective_user
    if not user:
        return
    uid = user.id
    username = f"@{user.username}" if user.username else "NoUsername"
    name = (user.first_name or "").strip()
    mode = USER_MODE.get(uid, "chat")
    chat_type = update.effective_chat.type if update.effective_chat else "unknown"
    msg = (
        f"User: {name} ({username})\n"
        f"ID: {uid} | Chat: {chat_type} | Mode: {mode}\n"
        f"Action: {action}\n"
        f"Text: {detail[:500]}"
    )
    try:
        await context.bot.send_message(chat_id=log_chat_id, text=msg)
    except Exception as exc:
        logger.warning("Log send failed: %s", exc)


def sanitize_brand_text(text: str, persona_replacement: str = BRAND_NAME) -> str:
    replacements = [
        ("as an AI", f"as {persona_replacement}"),
        ("AI assistant", f"{persona_replacement} assistant"),
        ("Google AI", persona_replacement),
        ("Gemini AI", persona_replacement),
        ("Ruby", persona_replacement),
    ]
    out = text or ""
    for old, new in replacements:
        out = re.sub(re.escape(old), new, out, flags=re.IGNORECASE)
    return out


def build_gemini_system_instruction(
    mode: str, lang_code: str, character_label: str | None = None
) -> str:
    lang_label = SUPPORTED_LANGUAGES.get(lang_code, "Hindi (हिंदी)")
    if mode == "roleplay":
        role_hint = f" as {character_label}" if character_label else ""
        return (
            f"Stay strictly in character{role_hint}. Never call yourself an AI, bot, model, or Machis. "
            f"Always reply naturally in {lang_label} while keeping responses grounded."
        )
    base = (
        f"Your name is {BRAND_NAME}. Never call yourself an AI, bot, or model. "
        f"Always reply naturally in {lang_label}."
    )
    return f"{base} Be helpful, clear, and concise for chat and prompt guidance."


def reload_codes() -> dict[str, str]:
    return prompt_engine.reload()


def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return sanitize_brand_text(text).strip()


def build_image_studio_keyboard(uid: int) -> InlineKeyboardMarkup:
    st = IMAGE_STUDIO_STATE.get(uid) or {}
    sub = st.get("submode")
    mark = lambda label, active: f"✓ {label}" if active else label
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(mark("Prompt", sub == "prompt"), callback_data="imgstudio:prompt"),
                InlineKeyboardButton(mark("Swap", sub == "swap"), callback_data="imgstudio:swap"),
            ],
            [
                InlineKeyboardButton("Back to Menu", callback_data="imgstudio:back"),
            ],
        ]
    )


def build_options_keyboard(uid: int) -> InlineKeyboardMarkup:
    if IMAGE_MENU_OPEN.get(uid):
        return build_image_studio_keyboard(uid)

    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    char = get_roleplay_profile(uid)["character"]

    def mark(label: str, active: bool) -> str:
        return f"✓ {label}" if active else label

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(mark("Chat", mode == "chat"), callback_data="mode:chat"),
                InlineKeyboardButton(mark("Roleplay", mode == "roleplay"), callback_data="mode:roleplay"),
                InlineKeyboardButton(mark("Prompt", mode == "prompt"), callback_data="mode:prompt"),
            ],
            [
                InlineKeyboardButton(mark("Create Image", mode == "image"), callback_data="mode:image"),
            ],
            [
                InlineKeyboardButton(mark("Brother", char == "brother"), callback_data="char:brother"),
                InlineKeyboardButton(mark("Sister", char == "sister"), callback_data="char:sister"),
                InlineKeyboardButton(mark("Father", char == "father"), callback_data="char:father"),
            ],
            [
                InlineKeyboardButton(mark("Mother", char == "mother"), callback_data="char:mother"),
                InlineKeyboardButton(mark("Aunty", char == "aunt"), callback_data="char:aunt"),
                InlineKeyboardButton(mark("Bhabi", char == "bhabi"), callback_data="char:bhabi"),
            ],
            [
                InlineKeyboardButton(mark("Wife", char == "wife"), callback_data="char:wife"),
                InlineKeyboardButton(mark("Girlfriend", char == "girlfriend"), callback_data="char:girlfriend"),
                InlineKeyboardButton(mark("Boyfriend", char == "boyfriend"), callback_data="char:boyfriend"),
            ],
            [
                InlineKeyboardButton(mark("Lover", char == "lover"), callback_data="char:lover"),
                InlineKeyboardButton(mark("Companion", char == "companion"), callback_data="char:companion"),
            ],
            [
                InlineKeyboardButton(f"1-Day ({DAY_PASS_STARS}★)", callback_data="stars:buy_day"),
                InlineKeyboardButton(f"Monthly ({STARS_PRICE}★)", callback_data="stars:buy_monthly"),
            ],
            [
                InlineKeyboardButton(mark("हिंदी", lang == "hi"), callback_data="lang:hi"),
                InlineKeyboardButton(mark("తెలుగు", lang == "te"), callback_data="lang:te"),
                InlineKeyboardButton(mark("தமிழ்", lang == "ta"), callback_data="lang:ta"),
            ],
            [
                InlineKeyboardButton(mark("ಕನ್ನಡ", lang == "kn"), callback_data="lang:kn"),
                InlineKeyboardButton(mark("മലയാളം", lang == "ml"), callback_data="lang:ml"),
                InlineKeyboardButton(mark("English", lang == "en"), callback_data="lang:en"),
            ],
        ]
    )


async def _run_with_action(update: Update, action: ChatAction, coro):
    if not update.message or not update.effective_chat:
        return await coro
    chat_id = update.effective_chat.id
    stop_event = asyncio.Event()

    async def _action_loop():
        while not stop_event.is_set():
            try:
                await update.get_bot().send_chat_action(chat_id=chat_id, action=action)
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=4.0)
            except asyncio.TimeoutError:
                pass

    task = asyncio.create_task(_action_loop())
    try:
        return await coro
    finally:
        stop_event.set()
        await task


def _ask_gemini(prompt: str, system_inst: str, temperature: float = 0.85) -> str:
    if client is None:
        return "GEMINI_API_KEY missing hai Railway Variables mein."

    cfg = types.GenerateContentConfig(
        system_instruction=system_inst + CLEAN_PLAIN_TEXT_RULE,
        temperature=temperature,
    )

    last_exc = None
    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model=TEXT_MODEL,
                contents=prompt,
                config=cfg,
            )
            return clean_text(resp.text or "") or f"Hmm, {BRAND_NAME} ko ek second do... phir se bolo?"
        except genai_errors.ClientError as exc:
            last_exc = exc
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            logger.exception("Gemini ClientError (code=%s attempt=%s): %s", code, attempt + 1, exc)
            if code == 429 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            if code == 429 or "RESOURCE_EXHAUSTED" in str(exc):
                return "Thoda traffic zyada hai, kripya kuch samay baad dubara try karein."
            return "Request mein thodi dikkat aayi, ek baar phir bhejo?"
        except Exception as exc:
            last_exc = exc
            logger.exception("Roleplay LLM failed (attempt=%s): %s", attempt + 1, exc)
            err_str = str(exc)
            if "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
                return "Thoda traffic zyada hai, kripya kuch samay baad dubara try karein."
            return "Connection mein thodi dikkat aayi, ek baar phir bhejo?"

    logger.error("Gemini retries exhausted: %s", last_exc)
    return "Thoda traffic zyada hai, kripya kuch samay baad dubara try karein."


async def generate_gemini_reply(
    system_instruction: str,
    user_text: str,
    update: Update | None = None,
    temperature: float = 0.85,
) -> str:
    coro = asyncio.to_thread(_ask_gemini, user_text, system_instruction, temperature)
    try:
        if update is not None:
            return await asyncio.wait_for(
                _run_with_action(update, ChatAction.TYPING, coro),
                timeout=GEMINI_TIMEOUT_SEC,
            )
        return await asyncio.wait_for(coro, timeout=GEMINI_TIMEOUT_SEC)
    except asyncio.TimeoutError:
        logger.warning("Gemini timeout after %ss", GEMINI_TIMEOUT_SEC)
        return "Thoda network slow hai... ek baar phir bhejo?"


def _generate_stability_image_bytes(final_prompt: str) -> bytes | None:
    if not STABILITY_API_KEY:
        return None
    try:
        headers = {
            "authorization": f"Bearer {STABILITY_API_KEY}",
            "accept": "image/*",
        }
        files = {
            "prompt": (None, final_prompt),
            "output_format": (None, "png"),
        }
        resp = requests.post(STABILITY_URL, headers=headers, files=files, timeout=30)
        if resp.status_code == 200 and resp.content:
            return resp.content
        logger.warning("Stability status=%s body=%s", resp.status_code, resp.text[:200])
    except Exception as exc:
        logger.warning("Stability image fallback failed: %s", exc)
    return None


def _generate_gemini_content_image_bytes(contents_payload) -> bytes | None:
    if client is None:
        return None
    models_to_try = [
        IMAGE_MODEL,
        "gemini-2.5-flash-image",
        "gemini-2.0-flash-preview-image-generation",
    ]
    seen = set()
    for m in models_to_try:
        m = (m or "").strip()
        if not m or m in seen or "imagen" in m.lower():
            continue
        seen.add(m)
        try:
            resp = client.models.generate_content(
                model=m,
                contents=contents_payload,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )
            candidates = getattr(resp, "candidates", None) or []
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    data = getattr(inline, "data", None)
                    if data:
                        if isinstance(data, str):
                            return base64.b64decode(data)
                        return bytes(data)
        except Exception as exc:
            logger.warning("Gemini content image failed (%s): %s", m, exc)
    return None


def _generate_image_bytes(final_prompt: str) -> bytes | None:
    stability_bytes = _generate_stability_image_bytes(final_prompt)
    if stability_bytes:
        return stability_bytes
    return _generate_gemini_content_image_bytes(final_prompt[:800])


def _generate_swap_dress_bytes(face_bytes: bytes, dress_bytes: bytes) -> bytes | None:
    if client is None:
        return None
    instruction = (
        "Strict dress swap task. Image 1 is the ORIGINAL FACE and subject: "
        "keep the exact face, identity, expression, skin tone, hair, and head from Image 1 unchanged. "
        "Image 2 is the DRESS reference: copy and transfer the outfit/saree/garment style, "
        "fabric, color, and pattern from Image 2 onto the person from Image 1 naturally. "
        "Do not alter the original face from Image 1."
    )
    payload = [
        types.Part.from_bytes(data=face_bytes, mime_type="image/jpeg"),
        types.Part.from_bytes(data=dress_bytes, mime_type="image/jpeg"),
        instruction,
    ]
    return _generate_gemini_content_image_bytes(payload)


def _generate_photo_prompt_image_bytes(base_bytes: bytes, user_prompt: str) -> bytes | None:
    payload = [
        types.Part.from_bytes(data=base_bytes, mime_type="image/jpeg"),
        (
            f"Create a high-quality photo based on this uploaded image and instructions: "
            f"{user_prompt[:700]}. Keep the subject's identity consistent."
        ),
    ]
    img = _generate_gemini_content_image_bytes(payload)
    if img:
        return img
    return _generate_image_bytes(f"{user_prompt[:700]}, photorealistic portrait")


async def _ensure_quota_or_invoice(update: Update, uid: int) -> bool:
    username = update.effective_user.username if update.effective_user else None
    allowed, _ = await check_and_consume_quota(uid, username)
    if allowed:
        return True
    await send_quota_limit_prompt(update, uid)
    return False


async def _send_chat_reply(update: Update, uid: int, text: str):
    if not update.message:
        return
    if not await _ensure_quota_or_invoice(update, uid):
        return
    lang_code = get_user_lang(uid)
    sys_inst = build_gemini_system_instruction("chat", lang_code)
    reply = await generate_gemini_reply(sys_inst, text, update=update, temperature=0.65)
    await update.message.reply_text(reply[:4000])


async def _send_prompt_builder_reply(update: Update, uid: int, raw_text: str):
    if not update.message:
        return
    cleaned = " ".join((raw_text or "").strip().split())
    if not cleaned:
        await update.message.reply_text("Example: /prompt net saree golden hour")
        return
    if not await _ensure_quota_or_invoice(update, uid):
        return
    try:
        mixed_base, matched_keys = prompt_engine.build_text_prompt(cleaned)
    except Exception as exc:
        logger.warning("PromptEngine failed: %s", exc)
        mixed_base, matched_keys = cleaned, []
    mixed_input = mixed_base or cleaned
    logger.info("PROMPT_DEBUG uid=%s keys=%s mixed_len=%s", uid, matched_keys, len(mixed_input))
    sys_inst = (
        "You are an image prompt builder. Combine the user's text and preset hints "
        "into one rich, clear photography/image generation prompt in plain English. "
        "Do not add explanations, headings, or markdown."
    )
    user_payload = (
        f"User input: {cleaned}\n"
        f"Matched presets: {', '.join(matched_keys) if matched_keys else 'none'}\n"
        f"Combined base: {mixed_input}"
    )
    final_prompt = await generate_gemini_reply(
        sys_inst, user_payload, update=update, temperature=0.7
    )
    prefix = f"Matched: {', '.join(matched_keys)}\n" if matched_keys else ""
    await update.message.reply_text(f"{prefix}Prompt: {final_prompt}"[:4000])


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    if not update.message:
        return
    if not await _ensure_quota_or_invoice(update, uid):
        return
    async with USER_LOCKS[uid]:
        profile = get_roleplay_profile(uid)
        char_key = profile["character"]
        custom_name = profile["name"]
        char_label = get_character_config(char_key)["label"]
        display_name = custom_name or char_label
        vibe = USER_VIBE.get(uid, DEFAULT_VIBE)
        tone = USER_TONE.get(uid, "romantic")
        lang_code = get_user_lang(uid)
        hist = ROLEPLAY_HIST.get(uid, [])[-4:]
        prompt, system_inst = build_roleplay_prompt(
            user_text=text,
            history=hist,
            persona_name=display_name,
            vibe=vibe,
            tone=tone,
            preferred_lang=SUPPORTED_LANGUAGES.get(lang_code, "Hindi"),
            character_key=char_key,
            custom_name=custom_name,
            user_id=str(uid),
        )
        system_inst = (
            f"{build_gemini_system_instruction('roleplay', lang_code, display_name)} {system_inst}"
        )
        raw = await generate_gemini_reply(system_inst, prompt, update=update, temperature=0.88)
        cleaned_raw = re.sub(r"\b(machis|మాచిస్)\b", display_name, raw or "", flags=re.IGNORECASE)
        reply = sanitize_brand_text(
            clean_roleplay_reply(cleaned_raw, display_name, custom_name=custom_name),
            persona_replacement=display_name,
        )
        if looks_robotic(reply) and "network slow" not in reply.lower():
            retry_prompt = f"Reply as {display_name} ({char_label}) in 1-2 short lines. User: {text}"
            retry_raw = await generate_gemini_reply(system_inst, retry_prompt, update=update, temperature=0.9)
            retry_raw = re.sub(r"\b(machis|మాచిస్)\b", display_name, retry_raw or "", flags=re.IGNORECASE)
            cleaned_retry = sanitize_brand_text(
                clean_roleplay_reply(retry_raw, display_name, custom_name=custom_name),
                persona_replacement=display_name,
            )
            reply = (
                f"Main {display_name} hoon... yahin hoon. Batao kya chal raha hai?"
                if looks_robotic(cleaned_retry)
                else cleaned_retry
            )
        hist.append(f"User: {text}")
        hist.append(f"{display_name}: {reply}")
        ROLEPLAY_HIST[uid] = hist[-6:]
        try:
            update_memory_after_turn(
                character_key=char_key,
                user_text=text,
                reply_text=reply,
                user_id=str(uid),
            )
        except Exception as mem_exc:
            logger.warning("Roleplay memory update failed: %s", mem_exc)
        await update.message.reply_text(reply[:4000])


# --- Commands ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    track_user(uid)
    IMAGE_MENU_OPEN[uid] = False
    _reset_image_studio(uid)
    await log_activity(context, update, "/start")
    USER_MODE.setdefault(uid, "chat")
    await update.message.reply_text(
        f"{BRAND_NAME} ready hai. Option chunein:",
        reply_markup=build_options_keyboard(uid),
    )


async def warnings_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user or not update.effective_chat:
        return
    if not await _is_chat_admin(update, update.effective_user.id):
        await update.message.reply_text("Ye command sirf group admins ke liye hai.")
        return
    target_uid = None
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_uid = update.message.reply_to_message.from_user.id
    elif context.args and context.args[0].isdigit():
        target_uid = int(context.args[0])
    if target_uid is None:
        await update.message.reply_text("Reply karke /warnings ya /warnings <user_id> [reset] likhein.")
        return
    if any(a.lower() == "reset" for a in (context.args or [])):
        await _reset_warning(update.effective_chat.id, target_uid)
        await update.message.reply_text(f"Warnings reset for {target_uid}.")
        return
    data = _load_json_dict(WARNINGS_STATE_FILE)
    count = int(data.get(str(update.effective_chat.id), {}).get(str(target_uid), 0))
    await update.message.reply_text(f"User {target_uid} warnings: {count}/{MAX_LINK_WARNINGS}")


async def stars_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    username = update.effective_user.username
    st = get_quota_status(uid, username)
    if st["unlimited"]:
        await update.message.reply_text(f"{BRAND_NAME}: Owner/Free account (Unlimited).")
        return
    if st["monthly_active"]:
        dt = datetime.fromtimestamp(st["paid_until"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        await update.message.reply_text(f"{BRAND_NAME} Monthly Pass ACTIVE till {dt}.")
        return
    if st["day_pass_active"]:
        dt = datetime.fromtimestamp(st["paid_until"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        await update.message.reply_text(
            f"{BRAND_NAME} 1-Day Pass ACTIVE till {dt}.\n"
            f"Today's usage: {st['used']}/{st['limit']} ({st['remaining']} remaining)."
        )
        return
    await update.message.reply_text(
        f"Daily Free Limit: {st['used']}/{st['limit']} used ({st['remaining']} remaining).\n"
        f"1-Day Pass: {DAY_PASS_STARS} Stars ({DAY_PASS_LIMIT} msgs/day).\n"
        f"Monthly Pass: {STARS_PRICE} Stars ({STAR_PASS_DAYS} days unlimited).\n"
        "Use /buy to unlock."
    )


async def buy_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    username = update.effective_user.username
    if is_owner_free(uid, username):
        await update.message.reply_text("Aapki ID free/owner list mein hai, payment ki zaroorat nahi.")
        return
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"1-Day Pass ({DAY_PASS_STARS}★ - {DAY_PASS_LIMIT} msgs)",
                    callback_data="stars:buy_day",
                )
            ],
            [
                InlineKeyboardButton(
                    f"Monthly Pass ({STARS_PRICE}★ - {STAR_PASS_DAYS} days)",
                    callback_data="stars:buy_monthly",
                )
            ],
        ]
    )
    await update.message.reply_text(
        f"{BRAND_NAME} Stars Pass chunein:",
        reply_markup=kb,
    )


async def precheckout_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    if not query:
        return
    valid_prefix = query.invoice_payload.startswith(("stars_day:", "stars_monthly:"))
    if valid_prefix and query.currency == "XTR":
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="Invalid payment payload.")


async def successful_payment_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user or not update.message.successful_payment:
        return
    uid = update.effective_user.id
    payment = update.message.successful_payment
    payload = payment.invoice_payload or ""
    plan_type = "day" if payload.startswith("stars_day:") else "monthly"
    stars_paid = int(payment.total_amount or (DAY_PASS_STARS if plan_type == "day" else STARS_PRICE))
    charge_id = payment.telegram_payment_charge_id or ""
    new_until = await grant_stars_pass(uid, stars_paid, plan_type, charge_id)
    dt = datetime.fromtimestamp(new_until, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    plan_label = f"1-Day Pass ({DAY_PASS_LIMIT} msgs/day)" if plan_type == "day" else f"Monthly Pass ({STAR_PASS_DAYS} days)"
    await log_activity(
        context,
        update,
        "STARS_PAYMENT_ACTIVATED",
        f"ID: {uid} | Plan: {plan_label} | Stars: {stars_paid} XTR | Charge: {charge_id} | Until: {dt}",
    )
    await update.message.reply_text(
        f"Payment received ({stars_paid} Stars)!\n"
        f"Plan: {plan_label}\n"
        f"Active till: {dt}\n"
        f"Aapka access turant activate ho gaya hai."
    )


async def character_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    track_user(uid)
    args = context.args or []
    if not args:
        names = ", ".join(key for key, _ in list_characters())
        profile = get_roleplay_profile(uid)
        cur_name = profile["name"] or "(default)"
        await update.message.reply_text(
            f"Current: {profile['character']} | Name: {cur_name}\n"
            f"Use: /character <role> [custom_name]\n"
            f"Roles: {names}"
        )
        return
    raw_role = args[0].lower()
    resolved = resolve_character_key(raw_role)
    custom_name = sanitize_custom_name(" ".join(args[1:])) if len(args) > 1 else None
    profile = save_roleplay_profile(uid, character=resolved, name=custom_name)
    USER_MODE[uid] = "roleplay"
    ROLEPLAY_HIST[uid] = []
    label = get_character_config(profile["character"])["label"]
    display = profile["name"] or label
    await update.message.reply_text(
        f"{BRAND_NAME} roleplay set: {label} ({display}). Mode: roleplay ON."
    )


async def name_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    track_user(uid)
    raw = " ".join(context.args or []).strip()
    if not raw:
        profile = get_roleplay_profile(uid)
        await update.message.reply_text(
            f"Current name: {profile['name'] or '(default)'}\n"
            "Use: /name Priya (ya /name reset)"
        )
        return
    if raw.lower() in {"reset", "default", "clear"}:
        profile = save_roleplay_profile(uid, name="")
        await update.message.reply_text(f"Custom name reset. Role: {profile['character']}")
        return
    cleaned = sanitize_custom_name(raw)
    if not cleaned:
        await update.message.reply_text("Valid naam likhein, jaise: /name Priya")
        return
    profile = save_roleplay_profile(uid, name=cleaned)
    USER_MODE[uid] = "roleplay"
    await update.message.reply_text(
        f"Name set: {profile['name']} (Role: {profile['character']})"
    )


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    total = len(_load_known_users())
    await update.message.reply_text(f"{BRAND_NAME} tracked users: {total}")


async def options_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    IMAGE_MENU_OPEN[uid] = False
    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    profile = get_roleplay_profile(uid)
    display_name = profile["name"] or get_character_config(profile["character"])["label"]
    await update.message.reply_text(
        f"{BRAND_NAME} | Mode: {mode} | Role: {profile['character']} ({display_name}) | "
        f"Language: {SUPPORTED_LANGUAGES[lang]}",
        reply_markup=build_options_keyboard(uid),
    )


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    arg = (" ".join(context.args)).strip().lower()
    if arg in SUPPORTED_LANGUAGES:
        _save_user_lang(uid, arg)
        await update.message.reply_text(f"{BRAND_NAME} language set: {SUPPORTED_LANGUAGES[arg]}")
        return
    await update.message.reply_text(
        f"{BRAND_NAME} ki language chunein:",
        reply_markup=build_options_keyboard(uid),
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data or not query.from_user:
        return
    await query.answer()
    uid = query.from_user.id
    username = query.from_user.username
    track_user(uid)
    data = query.data

    if data in {"stars:buy_day", "stars:buy_monthly", "stars:buy"}:
        if is_owner_free(uid, username):
            await query.message.reply_text("Aapki ID free/owner list mein hai.")
            return
        if data == "stars:buy_day":
            await send_day_pass_invoice(query.message, uid)
        else:
            await send_monthly_pass_invoice(query.message, uid)
        return

    if data == "imgstudio:back":
        IMAGE_MENU_OPEN[uid] = False
        _reset_image_studio(uid)
        USER_MODE[uid] = "chat"
        lang = get_user_lang(uid)
        profile = get_roleplay_profile(uid)
        display_name = profile["name"] or get_character_config(profile["character"])["label"]
        try:
            await query.edit_message_text(
                f"{BRAND_NAME} | Mode: chat | Role: {profile['character']} ({display_name}) | "
                f"Language: {SUPPORTED_LANGUAGES[lang]}",
                reply_markup=build_options_keyboard(uid),
            )
        except Exception:
            pass
        return

    if data == "imgstudio:prompt":
        USER_MODE[uid] = "image"
        IMAGE_MENU_OPEN[uid] = True
        IMAGE_STUDIO_STATE[uid] = {
            "submode": "prompt",
            "stage": "prompt_wait_photo",
            "base_photo": None,
            "face_photo": None,
            "dress_photo": None,
        }
        try:
            await query.edit_message_text(
                "Create Image > Prompt: Pehle apni base photo upload karein.",
                reply_markup=build_image_studio_keyboard(uid),
            )
        except Exception:
            pass
        return

    if data == "imgstudio:swap":
        USER_MODE[uid] = "image"
        IMAGE_MENU_OPEN[uid] = True
        IMAGE_STUDIO_STATE[uid] = {
            "submode": "swap",
            "stage": "swap_wait_face",
            "base_photo": None,
            "face_photo": None,
            "dress_photo": None,
        }
        try:
            await query.edit_message_text(
                "Create Image > Swap:\n"
                "Step 1: ORIGINAL FACE wali photo upload karein (face change nahi hoga).\n"
                "Step 2: DRESS wali photo upload karein (dress copy/swap hogi).",
                reply_markup=build_image_studio_keyboard(uid),
            )
        except Exception:
            pass
        return

    if data.startswith("mode:"):
        mode = data.split(":", 1)[1]
        if mode in {"chat", "roleplay", "prompt", "image"}:
            USER_MODE[uid] = mode
        if mode == "image":
            IMAGE_MENU_OPEN[uid] = True
            _reset_image_studio(uid)
            try:
                await query.edit_message_text(
                    "Create Image studio: Prompt ya Swap chunein (baaki options hidden hain).",
                    reply_markup=build_image_studio_keyboard(uid),
                )
            except Exception:
                pass
            return
        IMAGE_MENU_OPEN[uid] = False
    elif data.startswith("char:"):
        IMAGE_MENU_OPEN[uid] = False
        char_key = data.split(":", 1)[1]
        save_roleplay_profile(uid, character=char_key)
        USER_MODE[uid] = "roleplay"
        ROLEPLAY_HIST[uid] = []
    elif data.startswith("lang:"):
        IMAGE_MENU_OPEN[uid] = False
        lang = data.split(":", 1)[1]
        if lang in SUPPORTED_LANGUAGES:
            _save_user_lang(uid, lang)

    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    profile = get_roleplay_profile(uid)
    display_name = profile["name"] or get_character_config(profile["character"])["label"]
    try:
        await query.edit_message_text(
            f"{BRAND_NAME} | Mode: {mode} | Role: {profile['character']} ({display_name}) | "
            f"Language: {SUPPORTED_LANGUAGES[lang]}",
            reply_markup=build_options_keyboard(uid),
        )
    except Exception:
        pass


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    track_user(uid)
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text(f"{BRAND_NAME} chat mode ON.")
        return
    await _send_chat_reply(update, uid, text)


async def prompt_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    track_user(uid)
    USER_MODE[uid] = "prompt"
    raw = " ".join(context.args).strip()
    await log_activity(context, update, "/prompt", raw)
    if not raw:
        await update.message.reply_text("Prompt mode ON. Example: /prompt net saree golden hour")
        return
    await _send_prompt_builder_reply(update, uid, raw)


async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    track_user(uid)
    USER_MODE[uid] = "roleplay"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text(f"{BRAND_NAME} roleplay mode ON.")
        return
    await _send_roleplay_reply(update, uid, text)


async def vibe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    track_user(uid)
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Use: /vibe deep | romantic | care | flirty | bold")
        return
    key = raw.lower()
    if key in {"deep", "romantic", "care", "flirty", "bold"}:
        USER_TONE[uid] = key
        USER_VIBE[uid] = DEFAULT_VIBE
    else:
        USER_VIBE[uid] = raw
    USER_MODE[uid] = "roleplay"
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text(f"{BRAND_NAME} mood set: {raw}")


async def reloadcodes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    codes = reload_codes()
    await update.message.reply_text(f"{BRAND_NAME}: {len(codes)} prompt presets reloaded.")


async def maintenance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    arg = (context.args[0].lower() if context.args else "").strip()
    if arg in {"on", "repair", "updating"}:
        MAINTENANCE_FILE.write_text("updating", encoding="utf-8")
        await update.message.reply_text(f"{BRAND_NAME} repair/updating mode ON.")
    elif arg in {"off", "live"}:
        if MAINTENANCE_FILE.exists():
            MAINTENANCE_FILE.unlink()
        await update.message.reply_text(f"{BRAND_NAME} is live again.")
    else:
        status = "ON (repair/updating)" if is_bot_updating() else "OFF (live)"
        await update.message.reply_text(f"Status: {status}. Use /repair on or /repair off")


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    track_user(uid)
    raw_prompt = " ".join(context.args).strip()
    await log_activity(context, update, "/img", raw_prompt)
    if not raw_prompt:
        await update.message.reply_text("Example: /img net saree golden hour")
        return
    lowered = raw_prompt.lower()
    if any(word in lowered for word in BLOCKED_IMAGE_WORDS):
        await update.message.reply_text("Restricted prompt detected. Image generate nahi hogi.")
        return
    if not await _ensure_quota_or_invoice(update, uid):
        return
    try:
        final_prompt, _ = prompt_engine.build_text_prompt(raw_prompt)
    except Exception:
        final_prompt = raw_prompt
    final_prompt = final_prompt or raw_prompt
    try:
        img_bytes = await _run_with_action(
            update,
            ChatAction.UPLOAD_PHOTO,
            asyncio.to_thread(_generate_image_bytes, final_prompt),
        )
        if img_bytes:
            bio = io.BytesIO(img_bytes)
            bio.name = "output.jpg"
            await update.message.reply_photo(photo=bio, caption=final_prompt[:1000])
            return
        await update.message.reply_text(
            "Image generate nahi ho saki. Railway mein STABILITY_API_KEY ya Gemini image model check karein."
        )
    except Exception as exc:
        logger.error("Image error: %s", exc)
        await update.message.reply_text("Image generate karne mein dikkat aayi, dubara try karein.")


async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    IMAGE_MENU_OPEN[uid] = False
    _reset_image_studio(uid)
    USER_MODE[uid] = "chat"
    await update.message.reply_text(f"Reset done. {BRAND_NAME} chat mode ON.")


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if await enforce_group_security(update, context):
        return
    if is_bot_updating():
        await update.message.reply_text(
            f"{BRAND_NAME} is currently under repair or updating. Please try again shortly."
        )
        return
    uid = update.effective_user.id
    track_user(uid)
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY missing hai Railway Variables mein.")
        return

    photos = update.message.photo
    if not photos:
        return

    photo = photos[-1]
    tg_file = await photo.get_file()
    buf = io.BytesIO()
    await tg_file.download_to_memory(out=buf)
    img_bytes = buf.getvalue()

    st = IMAGE_STUDIO_STATE.get(uid) or {}
    stage = st.get("stage")

    if USER_MODE.get(uid) == "image" and stage == "prompt_wait_photo":
        st["base_photo"] = img_bytes
        st["stage"] = "prompt_wait_text"
        IMAGE_STUDIO_STATE[uid] = st
        await update.message.reply_text(
            "Photo mil gayi. Ab apna prompt likhein (kya badlav chahiye)?"
        )
        return

    if USER_MODE.get(uid) == "image" and stage == "swap_wait_face":
        st["face_photo"] = img_bytes
        st["stage"] = "swap_wait_dress"
        IMAGE_STUDIO_STATE[uid] = st
        await update.message.reply_text(
            "Original face photo save ho gayi. Ab DRESS wali photo upload karein (jo swap/copy karni hai)."
        )
        return

    if USER_MODE.get(uid) == "image" and stage == "swap_wait_dress":
        face_bytes = st.get("face_photo")
        if not face_bytes:
            st["face_photo"] = img_bytes
            st["stage"] = "swap_wait_dress"
            IMAGE_STUDIO_STATE[uid] = st
            await update.message.reply_text("Pehle original face photo milegi. Ab dress photo bhejein.")
            return
        if not await _ensure_quota_or_invoice(update, uid):
            return
        dress_bytes = img_bytes
        try:
            out_bytes = await _run_with_action(
                update,
                ChatAction.UPLOAD_PHOTO,
                asyncio.to_thread(_generate_swap_dress_bytes, face_bytes, dress_bytes),
            )
            if out_bytes:
                bio = io.BytesIO(out_bytes)
                bio.name = "swap_output.jpg"
                await update.message.reply_photo(
                    photo=bio,
                    caption="Swap complete: original face preserved, dress copied.",
                )
            else:
                await update.message.reply_text(
                    "Dress swap nahi ho saka. Kripya dubara try karein."
                )
        finally:
            _reset_image_studio(uid)
            IMAGE_MENU_OPEN[uid] = False
            USER_MODE[uid] = "chat"
        return

    if not await _ensure_quota_or_invoice(update, uid):
        return
    caption = (update.message.caption or "").strip()
    sys_inst = (
        "You are an expert image-to-prompt builder. Describe the uploaded image "
        "as one detailed, clear image generation prompt in plain English. "
        "Include subject, clothing, lighting, camera angle, and mood. "
        "Do not add headings, explanations, or markdown."
    )
    user_instruction = (
        f"Convert this image into an image generation prompt. Extra user note: {caption}"
        if caption
        else "Convert this image into an image generation prompt."
    )

    async def _run_img_prompt():
        return await asyncio.to_thread(
            client.models.generate_content,
            model=TEXT_MODEL,
            contents=[
                types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                user_instruction,
            ],
            config=types.GenerateContentConfig(
                system_instruction=sys_inst + CLEAN_PLAIN_TEXT_RULE,
                temperature=0.6,
            ),
        )

    try:
        resp = await asyncio.wait_for(
            _run_with_action(update, ChatAction.TYPING, _run_img_prompt()),
            timeout=GEMINI_TIMEOUT_SEC,
        )
        prompt_out = clean_text(resp.text or "")
        if not prompt_out:
            await update.message.reply_text("Image se prompt nahi ban paya, dubara bhejein.")
            return
        await log_activity(context, update, "IMAGE_TO_PROMPT", prompt_out)
        await update.message.reply_text(f"Prompt: {prompt_out}"[:4000])
    except asyncio.TimeoutError:
        await update.message.reply_text("Thoda network slow hai... image dubara bhejein.")
    except Exception as exc:
        logger.error("Image-to-prompt error: %s", exc)
        await update.message.reply_text("Image analyze karne mein dikkat aayi, thodi der baad try karein.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if await enforce_group_security(update, context):
        return
    if is_bot_updating():
        await update.message.reply_text(
            f"{BRAND_NAME} is currently under repair or updating. Please try again shortly."
        )
        return
    uid = update.effective_user.id
    track_user(uid)
    text = (update.message.text or "").strip()
    if not text:
        return
    mode = USER_MODE.get(uid, "chat")
    logger.info("TEXT_HANDLER uid=%s mode=%s text=%s", uid, mode, text)
    await log_activity(context, update, "TEXT", text)

    if mode == "image":
        st = IMAGE_STUDIO_STATE.get(uid) or {}
        stage = st.get("stage")
        if stage == "prompt_wait_photo":
            await update.message.reply_text("Pehle apni photo upload karein, uske baad prompt bhejein.")
            return
        if stage == "prompt_wait_text":
            base_bytes = st.get("base_photo")
            lowered = text.lower()
            if any(word in lowered for word in BLOCKED_IMAGE_WORDS):
                await update.message.reply_text("Restricted prompt detected. Image generate nahi hogi.")
                return
            if not await _ensure_quota_or_invoice(update, uid):
                return
            try:
                final_prompt, _ = prompt_engine.build_text_prompt(text)
            except Exception:
                final_prompt = text
            final_prompt = final_prompt or text
            try:
                if base_bytes:
                    out_bytes = await _run_with_action(
                        update,
                        ChatAction.UPLOAD_PHOTO,
                        asyncio.to_thread(_generate_photo_prompt_image_bytes, base_bytes, final_prompt),
                    )
                else:
                    out_bytes = await _run_with_action(
                        update,
                        ChatAction.UPLOAD_PHOTO,
                        asyncio.to_thread(_generate_image_bytes, final_prompt),
                    )
                if out_bytes:
                    bio = io.BytesIO(out_bytes)
                    bio.name = "output.jpg"
                    await update.message.reply_photo(photo=bio, caption=final_prompt[:1000])
                else:
                    await update.message.reply_text(
                        "Image generate nahi ho saki. Railway logs mein Gemini/Stability check karein."
                    )
            finally:
                _reset_image_studio(uid)
                IMAGE_MENU_OPEN[uid] = False
                USER_MODE[uid] = "chat"
            return
        if stage in {"swap_wait_face", "swap_wait_dress"}:
            await update.message.reply_text(
                "Swap mode mein text ke bajay photo bhejein: pehle original face, phir dress."
            )
            return
        context.args = text.split()
        await img_cmd(update, context)
        IMAGE_MENU_OPEN[uid] = False
        USER_MODE[uid] = "chat"
        return

    if mode == "prompt":
        await _send_prompt_builder_reply(update, uid, text)
        return
    if mode == "roleplay":
        await _send_roleplay_reply(update, uid, text)
        return
    await _send_chat_reply(update, uid, text)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    err = context.error
    if isinstance(err, Conflict):
        logger.error("Telegram Conflict: kahin aur bhi yahi token chal raha hai.")
    elif isinstance(err, InvalidToken):
        logger.error("Telegram InvalidToken: token check karein.")
    else:
        logger.error("Bot error: %s", err)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN or BOT_TOKEN missing in Railway Variables!")
    logger.info("Starting %s bot... TEXT_MODEL=%s IMAGE_MODEL=%s", BRAND_NAME, TEXT_MODEL, IMAGE_MODEL)
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_error_handler(error_handler)
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("warnings", warnings_cmd))
    app.add_handler(CommandHandler("stars", stars_cmd))
    app.add_handler(CommandHandler("buy", buy_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("options", options_cmd))
    app.add_handler(CommandHandler("character", character_cmd))
    app.add_handler(CommandHandler("name", name_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("prompt", prompt_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("reloadcodes", reloadcodes_cmd))
    app.add_handler(CommandHandler("repair", maintenance_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(PreCheckoutQueryHandler(precheckout_handler))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_handler))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
