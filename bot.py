import asyncio
from collections import defaultdict
import io
import json
import logging
import os
from pathlib import Path
import re

from google import genai
from google.genai import types
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from prompt_engine import PromptEngine
from roleplay import (
    DEFAULT_CHARACTER,
    DEFAULT_VIBE,
    build_offline_roleplay_reply,
    build_roleplay_prompt,
    clean_roleplay_reply,
    get_character_config,
    list_characters,
    looks_robotic,
    resolve_character_key,
    sanitize_custom_name,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)

MAINTENANCE_FILE = BASE_DIR / "bot_updating.flag"
LANG_STATE_FILE = DATA_DIR / "user_languages.json"
USERS_FILE = DATA_DIR / "known_users.json"
ROLEPLAY_STATE_FILE = DATA_DIR / "roleplay_profiles.json"
NOTES_STATE_FILE = DATA_DIR / "user_notes.json"
CODES_FILE = BASE_DIR / "prompt_codes.json"
FALLBACK_CODES_FILE = BASE_DIR / "prompt_codes.json"

BRAND_NAME = "Machis"
LOG_CHAT_ID = os.getenv("LOG_CHAT_ID", "").strip()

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
    os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("BOT_TOKEN")
    or ""
).strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

try:
    from model import get_model_config

    _cfg = get_model_config()
    TEXT_MODEL = _cfg["text_model"]
    IMAGE_MODEL = _cfg["image_model"]
except Exception:
    TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
    IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

CLEAN_PLAIN_TEXT_RULE = (
    " Output plain text only. Never use **, ***, ###, ---, or > blockquotes."
)
GEMINI_TIMEOUT_SEC = 25.0

prompt_engine = PromptEngine(CODES_FILE if CODES_FILE.exists() else FALLBACK_CODES_FILE)


def is_bot_updating() -> bool:
    env_flag = os.getenv("BOT_UPDATING", "").strip().lower() in {"1", "true", "yes", "on"}
    return env_flag or MAINTENANCE_FILE.exists()


def _load_user_langs() -> dict[str, str]:
    if not LANG_STATE_FILE.exists():
        return {}
    try:
        raw = LANG_STATE_FILE.read_text(encoding="utf-8-sig").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_user_lang(user_id: int, lang_code: str) -> None:
    state = _load_user_langs()
    state[str(user_id)] = lang_code
    LANG_STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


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
    if not ROLEPLAY_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(ROLEPLAY_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_roleplay_profile(uid: int) -> dict[str, str]:
    prof = _load_roleplay_profiles().get(str(uid), {})
    if not isinstance(prof, dict):
        prof = {}
    char_key = resolve_character_key(prof.get("character") or DEFAULT_CHARACTER)
    custom_name = sanitize_custom_name(prof.get("name"))
    return {"character": char_key, "name": custom_name}


def save_roleplay_profile(
    uid: int,
    character: str | None = None,
    name: str | None = None,
) -> dict[str, str]:
    all_profiles = _load_roleplay_profiles()
    current = get_roleplay_profile(uid)
    if character is not None:
        current["character"] = resolve_character_key(character)
    if name is not None:
        current["name"] = sanitize_custom_name(name)
    all_profiles[str(uid)] = current
    try:
        ROLEPLAY_STATE_FILE.write_text(
            json.dumps(all_profiles, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Failed to save roleplay profile: %s", exc)
    return current


def _load_user_notes() -> dict[str, list[str]]:
    if not NOTES_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(NOTES_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def add_user_note(uid: int, note: str, limit: int = 10) -> list[str]:
    cleaned = " ".join((note or "").strip().split())
    if not cleaned:
        return get_user_notes(uid)
    all_notes = _load_user_notes()
    items = all_notes.get(str(uid), [])
    if not isinstance(items, list):
        items = []
    items.append(cleaned[:200])
    all_notes[str(uid)] = items[-limit:]
    try:
        NOTES_STATE_FILE.write_text(
            json.dumps(all_notes, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Failed to save user note: %s", exc)
    return all_notes[str(uid)]


def get_user_notes(uid: int) -> list[str]:
    items = _load_user_notes().get(str(uid), [])
    return [str(x) for x in items if str(x).strip()] if isinstance(items, list) else []


def clear_user_notes(uid: int) -> None:
    all_notes = _load_user_notes()
    all_notes.pop(str(uid), None)
    try:
        NOTES_STATE_FILE.write_text(
            json.dumps(all_notes, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Failed to clear user notes: %s", exc)


USER_MODE: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}
LAST_IMAGE_PROMPT: dict[int, str] = {}
USER_LOCKS: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


async def log_activity(
    context: ContextTypes.DEFAULT_TYPE,
    update: Update,
    action: str,
    detail: str = "",
) -> None:
    if not LOG_CHAT_ID:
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
        await context.bot.send_message(chat_id=int(LOG_CHAT_ID), text=msg)
    except Exception as exc:
        logger.warning("Log send failed: %s", exc)


def sanitize_brand_text(text: str) -> str:
    replacements = [
        ("as an AI", f"as {BRAND_NAME}"),
        ("AI assistant", f"{BRAND_NAME} assistant"),
        ("Google AI", BRAND_NAME),
        ("Gemini AI", BRAND_NAME),
        ("Ruby", BRAND_NAME),
    ]
    out = text or ""
    for old, new in replacements:
        out = re.sub(re.escape(old), new, out, flags=re.IGNORECASE)
    return out


def build_gemini_system_instruction(mode: str, lang_code: str) -> str:
    lang_label = SUPPORTED_LANGUAGES.get(lang_code, "Hindi (हिंदी)")
    base = (
        f"Your name is {BRAND_NAME}. Never call yourself an AI, bot, or model. "
        f"Always reply naturally in {lang_label}."
    )
    if mode == "roleplay":
        return f"{base} Stay in character for conversational roleplay while keeping responses grounded."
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


def build_offline_chat_reply(uid: int, text: str) -> str:
    lower = (text or "").strip().lower()
    notes = get_user_notes(uid)
    if lower in {"hi", "hello", "hey", "hii", "namaste"}:
        return f"{BRAND_NAME} offline mode mein ready hai. Aap /roleplay, /prompt, ya /notes use kar sakte hain."
    if "note" in lower or "yaad" in lower:
        if notes:
            return "Saved notes: " + " | ".join(notes[-5:])
        return "Abhi koi note save nahi hai. /remember <fact> se save karein."
    return f"{BRAND_NAME} (Offline): Maine aapka message '{text[:120]}' note kar liya."


def _build_offline_photography_prompt(subject_text: str, matched_keys: list[str]) -> str:
    base = (subject_text or "").strip()
    hints = ", ".join(matched_keys).strip() if matched_keys else ""
    parts = [base]
    if hints and hints.lower() not in base.lower():
        parts.append(f"preset details: {hints}")
    parts.extend([
        "candid natural framing",
        "soft directional lighting",
        "85mm lens look",
        "clean background",
        "high detail",
    ])
    return ", ".join(p for p in parts if p)


def build_options_keyboard(uid: int) -> InlineKeyboardMarkup:
    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    profile = get_roleplay_profile(uid)
    active_char = profile["character"]

    def m_label(key: str, text: str) -> str:
        return f"[✓] {text}" if mode == key else text

    def l_label(key: str, text: str) -> str:
        return f"[✓] {text}" if lang == key else text

    def c_label(key: str, text: str) -> str:
        return f"[✓] {text}" if active_char == key else text

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(m_label("chat", "Chat"), callback_data="mode:chat"),
                InlineKeyboardButton(m_label("roleplay", "Roleplay"), callback_data="mode:roleplay"),
                InlineKeyboardButton(m_label("prompt", "Prompt"), callback_data="mode:prompt"),
            ],
            [
                InlineKeyboardButton(c_label("brother", "Brother"), callback_data="char:brother"),
                InlineKeyboardButton(c_label("sister", "Sister"), callback_data="char:sister"),
                InlineKeyboardButton(c_label("father", "Father"), callback_data="char:father"),
            ],
            [
                InlineKeyboardButton(c_label("mother", "Mother"), callback_data="char:mother"),
                InlineKeyboardButton(c_label("bhabi", "Bhabi"), callback_data="char:bhabi"),
                InlineKeyboardButton(c_label("wife", "Wife"), callback_data="char:wife"),
            ],
            [
                InlineKeyboardButton(c_label("girlfriend", "Girlfriend"), callback_data="char:girlfriend"),
                InlineKeyboardButton(c_label("boyfriend", "Boyfriend"), callback_data="char:boyfriend"),
                InlineKeyboardButton(c_label("lover", "Lover"), callback_data="char:lover"),
            ],
            [
                InlineKeyboardButton(c_label("companion", "Companion"), callback_data="char:companion"),
            ],
            [
                InlineKeyboardButton(l_label("hi", "हिंदी"), callback_data="lang:hi"),
                InlineKeyboardButton(l_label("te", "తెలుగు"), callback_data="lang:te"),
                InlineKeyboardButton(l_label("ta", "தமிழ்"), callback_data="lang:ta"),
            ],
            [
                InlineKeyboardButton(l_label("kn", "ಕನ್ನಡ"), callback_data="lang:kn"),
                InlineKeyboardButton(l_label("ml", "മലയാളം"), callback_data="lang:ml"),
                InlineKeyboardButton(l_label("en", "English"), callback_data="lang:en"),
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
        return "OFFLINE_MODE"
    try:
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_inst + CLEAN_PLAIN_TEXT_RULE,
                temperature=temperature,
            ),
        )
        return clean_text(resp.text or "") or f"Hmm, {BRAND_NAME} ko ek second do... phir se bolo?"
    except Exception as exc:
        logger.error("Gemini error: %s", exc)
        return f"Connection mein thodi dikkat aayi: {exc}"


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


def _generate_image_bytes(final_prompt: str) -> bytes | None:
    if client is None:
        return None
    res = client.models.generate_images(
        model=IMAGE_MODEL,
        prompt=final_prompt,
        config=types.GenerateImagesConfig(number_of_images=1),
    )
    if res.generated_images:
        return res.generated_images[0].image.image_bytes
    return None


async def _send_chat_reply(update: Update, uid: int, text: str):
    if not update.message:
        return
    if client is None:
        await update.message.reply_text(build_offline_chat_reply(uid, text)[:4000])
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

    mixed_base, matched_keys = prompt_engine.build_text_prompt(cleaned)
    mixed_input = mixed_base or cleaned
    logger.info("PROMPT_DEBUG uid=%s keys=%s mixed_len=%s", uid, matched_keys, len(mixed_input))

    if client is None:
        final_prompt = _build_offline_photography_prompt(mixed_input, matched_keys)
    else:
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

    if matched_keys:
        reply = f"Matched: {', '.join(matched_keys)}\nPrompt: {final_prompt}"
    else:
        reply = f"Prompt: {final_prompt}"

    await update.message.reply_text(reply[:4000])


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    if not update.message:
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
        notes = get_user_notes(uid)

        if notes:
            notes_line = "User remembers: " + " | ".join(notes[-5:])
            hist = [notes_line] + hist

        if client is None:
            reply = build_offline_roleplay_reply(
                user_text=text,
                character_key=char_key,
                custom_name=custom_name,
                tone=tone,
                history_len=len(hist),
                lang_code=lang_code,
            )
        else:
            prompt, system_inst = build_roleplay_prompt(
                user_text=text,
                history=hist,
                persona_name=BRAND_NAME,
                vibe=vibe,
                tone=tone,
                preferred_lang=SUPPORTED_LANGUAGES.get(lang_code, "Hindi"),
                character_key=char_key,
                custom_name=custom_name,
            )
            system_inst = f"{build_gemini_system_instruction('roleplay', lang_code)} {system_inst}"

            raw = await generate_gemini_reply(system_inst, prompt, update=update, temperature=0.88)
            if raw == "OFFLINE_MODE" or "Connection mein thodi dikkat" in raw:
                reply = build_offline_roleplay_reply(
                    user_text=text,
                    character_key=char_key,
                    custom_name=custom_name,
                    tone=tone,
                    history_len=len(hist),
                    lang_code=lang_code,
                )
            else:
                reply = sanitize_brand_text(
                    clean_roleplay_reply(raw, BRAND_NAME, custom_name=custom_name)
                )
                if looks_robotic(reply) and "network slow" not in reply.lower():
                    retry_prompt = f"Reply as {display_name} ({char_label}) in 1-2 short lines. User: {text}"
                    retry_raw = await generate_gemini_reply(system_inst, retry_prompt, update=update, temperature=0.9)
                    cleaned_retry = sanitize_brand_text(
                        clean_roleplay_reply(retry_raw, BRAND_NAME, custom_name=custom_name)
                    )
                    reply = (
                        build_offline_roleplay_reply(
                            user_text=text,
                            character_key=char_key,
                            custom_name=custom_name,
                            tone=tone,
                            history_len=len(hist),
                            lang_code=lang_code,
                        )
                        if looks_robotic(cleaned_retry)
                        else cleaned_retry
                    )

        hist.append(f"User: {text}")
        hist.append(f"{display_name}: {reply}")
        ROLEPLAY_HIST[uid] = hist[-6:]

        await update.message.reply_text(reply[:4000])


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    track_user(uid)
    await log_activity(context, update, "/start")
    USER_MODE.setdefault(uid, "chat")
    await update.message.reply_text(
        f"{BRAND_NAME} offline-first ready hai.\n"
        "/options - Mode, Character & Language buttons\n"
        "/character <role> [name] - Select roleplay character\n"
        "/name <custom_name> - Set custom character name\n"
        "/remember <fact> - Save a personal detail\n"
        "/notes - View saved details\n"
        "/chat <msg> - Chat (offline fallback)\n"
        "/roleplay <msg> - Roleplay (offline templates)\n"
        "/prompt <text> - Text prompt builder\n"
        "/lang - Language menu\n"
        "/vibe <deep|romantic|care|flirty|bold>\n"
        "/reloadcodes - Reload presets\n"
        "/stats - Known users count\n"
        "/repair on|off - Maintenance mode\n"
        "/reset - Reset memory",
        reply_markup=build_options_keyboard(uid),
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
            "Use: /name Priya  (ya /name reset)"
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


async def remember_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    track_user(uid)
    raw = " ".join(context.args or []).strip()
    if not raw:
        await update.message.reply_text("Use: /remember <fact>  (ya /remember clear)")
        return
    if raw.lower() in {"clear", "reset", "delete"}:
        clear_user_notes(uid)
        await update.message.reply_text("Saved notes clear kar diye.")
        return
    notes = add_user_note(uid, raw)
    await update.message.reply_text(f"Yaad rakh liya ({len(notes)} notes saved).")


async def notes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    notes = get_user_notes(uid)
    if not notes:
        await update.message.reply_text("Abhi koi note saved nahi hai. Use: /remember <fact>")
        return
    lines = "\n".join(f"{i+1}. {n}" for i, n in enumerate(notes))
    await update.message.reply_text(f"Saved memory:\n{lines}")


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    total = len(_load_known_users())
    await update.message.reply_text(f"{BRAND_NAME} tracked users: {total}")


async def options_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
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
    track_user(uid)
    data = query.data

    if data == "genimg:last":
        if client is None:
            await query.message.reply_text("Offline mode mein image generation available nahi hai.")
            return
        final_prompt = LAST_IMAGE_PROMPT.get(uid, "")
        if not final_prompt:
            await query.message.reply_text("Pehle ek photo bhejein taaki prompt ban sake.")
            return
        img_bytes = await asyncio.to_thread(_generate_image_bytes, final_prompt)
        if img_bytes:
            bio = io.BytesIO(img_bytes)
            bio.name = "output.jpg"
            await query.message.reply_photo(photo=bio, caption=final_prompt[:1000])
        else:
            await query.message.reply_text("Image generate nahi ho saki.")
        return

    if data.startswith("mode:"):
        mode = data.split(":", 1)[1]
        if mode in {"chat", "roleplay", "prompt"}:
            USER_MODE[uid] = mode
    elif data.startswith("char:"):
        char_key = data.split(":", 1)[1]
        save_roleplay_profile(uid, character=char_key)
        USER_MODE[uid] = "roleplay"
        ROLEPLAY_HIST[uid] = []
    elif data.startswith("lang:"):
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
    if not update.message:
        return
    if update.effective_user:
        track_user(update.effective_user.id)
    raw_prompt = " ".join(context.args).strip()
    await log_activity(context, update, "/img", raw_prompt)
    if not raw_prompt:
        await update.message.reply_text("Example: /img net saree golden hour")
        return
    if client is None:
        await update.message.reply_text("Offline mode mein image generation available nahi hai.")
        return

    final_prompt, _ = prompt_engine.build_text_prompt(raw_prompt)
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
        await update.message.reply_text("Image generate nahi ho saki.")
    except Exception as exc:
        logger.error("Image error: %s", exc)
        await update.message.reply_text(f"Image Error: {exc}")


async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    USER_MODE[uid] = "chat"
    await update.message.reply_text(f"Reset done. {BRAND_NAME} chat mode ON.")


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return

    uid = update.effective_user.id
    track_user(uid)
    photo = update.message.photo[-1] if update.message.photo else None
    if not photo:
        return

    hint = " ".join((update.message.caption or "").strip().split())
    mixed_base, matched_keys = prompt_engine.build_text_prompt(hint) if hint else ("", [])
    await log_activity(context, update, "PHOTO_PROMPT", hint)

    if client is None:
        base_subject = mixed_base or hint or "uploaded photo subject"
        offline_prompt = _build_offline_photography_prompt(base_subject, matched_keys)
        LAST_IMAGE_PROMPT[uid] = offline_prompt[:1000]
        prefix = f"Matched: {', '.join(matched_keys)}\n" if matched_keys else ""
        await update.message.reply_text(
            f"{prefix}Offline Prompt (caption/presets based):\n{offline_prompt[:3800]}\n\n"
            "Note: Actual photo ke andar kya hai yeh offline bina API/model ke detect nahi ho sakta."
        )
        return

    async with USER_LOCKS[uid]:
        tg_file = await photo.get_file()
        buf = io.BytesIO()
        await tg_file.download_to_memory(out=buf)
        img_bytes = buf.getvalue()

        sys_inst = (
            "You are an expert image-to-prompt engineer. Analyze the uploaded photo "
            "and write one detailed, ready-to-use image generation prompt in plain English "
            "(subject, clothing/saree details, pose, lighting, camera angle, background). "
            "No markdown, no headings, no extra commentary."
        )
        user_msg = "Create an image generation prompt from this photo."
        if hint:
            user_msg += f" User preference: {hint}."
        if mixed_base:
            user_msg += f" Preset hints: {mixed_base}."

        async def _run_img_prompt():
            return await asyncio.to_thread(
                client.models.generate_content,
                model=TEXT_MODEL,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                    user_msg,
                ],
                config=types.GenerateContentConfig(
                    system_instruction=sys_inst,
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
                await update.message.reply_text("Image se prompt nahi ban paya, phir se try karein.")
                return
            LAST_IMAGE_PROMPT[uid] = prompt_out[:1000]
            kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("Generate Image", callback_data="genimg:last")]]
            )
            prefix = f"Matched: {', '.join(matched_keys)}\n" if matched_keys else ""
            await update.message.reply_text(
                f"{prefix}Prompt:\n{prompt_out[:3900]}",
                reply_markup=kb,
            )
        except Exception as exc:
            logger.error("Photo prompt error: %s", exc)
            await update.message.reply_text("Photo read karne mein dikkat aayi, ek baar phir bhejein.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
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
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("options", options_cmd))
    app.add_handler(CommandHandler("character", character_cmd))
    app.add_handler(CommandHandler("name", name_cmd))
    app.add_handler(CommandHandler("remember", remember_cmd))
    app.add_handler(CommandHandler("notes", notes_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("prompt", prompt_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("reloadcodes", reloadcodes_cmd))
    app.add_handler(CommandHandler("repair", maintenance_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
