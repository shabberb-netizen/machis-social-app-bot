import asyncio
from collections import defaultdict
import io
import json
import logging
import os
import re
from pathlib import Path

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
)
import os
import json
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler, MessageHandler, filters

from prompt_engine.py import promptEngine

BASE_DIR = Path(__file__).resolve().parent
MAINTENANCE_FILE = BASE_DIR / "bot_updating.flag"
LANG_STATE_FILE = BASE_DIR / "user_languages.json"

BRAND_NAME = "Machis"
SUPPORTED_LANGUAGES = {
    "hi": "Hindi (हिंदी)",
    "te": "Telugu (తెలుగు)",
    "ta": "Tamil (தமிழ்)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "en": "English",
}

prompt_engine = PromptEngine(BASE_DIR / "prompt_codes.json")


def is_bot_updating() -> bool:
    env_flag = os.getenv("BOT_UPDATING", "").strip().lower() in {"1", "true", "yes", "on"}
    return env_flag or MAINTENANCE_FILE.exists()


def _load_user_langs() -> dict[str, str]:
    if not LANG_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(LANG_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_user_lang(user_id: int, lang_code: str) -> None:
    state = _load_user_langs()
    state[str(user_id)] = lang_code
    LANG_STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def get_user_lang(user_id: int) -> str:
    lang = _load_user_langs().get(str(user_id), "hi")
    return lang if lang in SUPPORTED_LANGUAGES else "hi"


def sanitize_brand_text(text: str) -> str:
    # Prevents "AI" name leaks in replies while keeping Machis identity
    replacements = [
        ("as an AI", f"as {BRAND_NAME}"),
        ("AI assistant", f"{BRAND_NAME} assistant"),
        ("Google AI", BRAND_NAME),
        ("Gemini AI", BRAND_NAME),
    ]
    out = text
    for old, new in replacements:
        out = out.replace(old, new)
    return out


def build_gemini_system_instruction(mode: str, lang_code: str) -> str:
    lang_label = SUPPORTED_LANGUAGES.get(lang_code, "Hindi")
    base = (
        f"Your name is {BRAND_NAME}. Never call yourself an AI or mention underlying model names. "
        f"Always reply naturally in {lang_label}."
    )
    if mode == "roleplay":
        return f"{base} Stay in character for conversational roleplay while keeping responses grounded."
    return f"{base} Be helpful, clear, and concise for chat and prompt guidance."


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    keyboard = [
        [
            InlineKeyboardButton("हिंदी", callback_data="lang_hi"),
            InlineKeyboardButton("తెలుగు", callback_data="lang_te"),
        ],
        [
            InlineKeyboardButton("தமிழ்", callback_data="lang_ta"),
            InlineKeyboardButton("ಕನ್ನಡ", callback_data="lang_kn"),
        ],
        [
            InlineKeyboardButton("മലയാളം", callback_data="lang_ml"),
            InlineKeyboardButton("English", callback_data="lang_en"),
        ],
    ]
    await update.message.reply_text(
        f"{BRAND_NAME} ki language chunein:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def lang_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.from_user:
        return
    await query.answer()
    code = query.data.replace("lang_", "", 1)
    if code in SUPPORTED_LANGUAGES:
        _save_user_lang(query.from_user.id, code)
        await query.edit_message_text(f"{BRAND_NAME} language set: {SUPPORTED_LANGUAGES[code]}")


async def reload_codes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    codes = prompt_engine.reload()
    await update.message.reply_text(f"{BRAND_NAME}: {len(codes)} prompt codes reloaded.")


async def maintenance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    arg = (context.args[0].lower() if context.args else "").strip()
    if arg in {"on", "repair", "updating"}:
        MAINTENANCE_FILE.write_text("updating", encoding="utf-8")
        await update.message.reply_text("Repair/updating mode ON.")
    elif arg in {"off", "live"}:
        if MAINTENANCE_FILE.exists():
            MAINTENANCE_FILE.unlink()
        await update.message.reply_text(f"{BRAND_NAME} is live again.")
    else:
        status = "ON (repair/updating)" if is_bot_updating() else "OFF (live)"
        await update.message.reply_text(f"Status: {status}. Use /repair on or /repair off")


async def unified_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text or not update.effective_user:
        return

    # 1. Repair / updating gate
    if is_bot_updating():
        await update.message.reply_text(
            f"{BRAND_NAME} is currently under repair or updating. Please try again shortly."
        )
        return

    text = update.message.text.strip()
    mode = context.user_data.get("mode", "chat")  # "chat" | "roleplay" | "prompt"
    lang_code = get_user_lang(update.effective_user.id)

    # 2. Prompt mode uses prompt_engine.py + prompt_codes.json
    if mode == "prompt":
        final_prompt, matched, unknown = prompt_engine.build_image_prompt(text)
        if not matched:
            await update.message.reply_text("No matching codes found in prompt_codes.json.")
            return
        reply = f"Codes: {', '.join(matched)}\nPrompt: {final_prompt}"
        if unknown:
            reply += f"\nUnknown: {', '.join(unknown)}"
        await update.message.reply_text(reply[:4000])
        return

    # 3. Chat / Roleplay uses Gemini with Machis identity + selected Indian language
    system_instruction = build_gemini_system_instruction(mode, lang_code)
    raw_reply = await generate_gemini_reply(system_instruction=system_instruction, user_text=text)
    await update.message.reply_text(sanitize_brand_text(raw_reply)[:4000])


from roleplay import (
    DEFAULT_BOT_NAME,
    DEFAULT_VIBE,
    build_roleplay_prompt,
    clean_roleplay_reply,
    looks_robotic,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("ruby_bot")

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
SUPPORTED_LANGS = ("auto", "hinglish", "hindi", "telugu", "english")


def match_codes_smart(raw_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    matched, unknown, _ = extract_codes_only(raw_text)
    if matched:
        return matched, unknown

    words = {w.lower() for w in re.findall(r"[a-zA-Z]{3,}", raw_text or "")}
    stop = {
        "can", "you", "create", "creat", "prompt", "woman", "girl",
        "with", "in", "and", "the", "for", "of", "doing", "body",
    }
    keywords = words - stop
    if not keywords:
        return [], unknown

    scored: list[tuple[int, str, str]] = []
    for code, desc in ALL_CODES.items():
        desc_words = set(re.findall(r"[a-zA-Z]{3,}", desc.lower()))
        score = len(keywords & desc_words)
        if score > 0:
            scored.append((score, code, desc))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [(c, d) for _, c, d in scored[:5]], unknown


def format_code_prompt_output(raw_text: str) -> str:
    matched, unknown = match_codes_smart(raw_text)
    if not matched:
        return ""  # empty = fallback to normal chat
    merged = ", ".join(desc for _, desc in matched)
    lines = [
        f"Codes: {', '.join(c for c, _ in matched)}",
        f"Prompt: {merged}",
    ]
    if unknown:
        lines.append(f"Other tags: {', '.join(unknown)}")
    return "\n".join(lines)

def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def match_codes_from_text(raw_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    matched, unknown, _ = extract_codes_only(raw_text)
    if matched:
        return matched, unknown

    # Fallback: words ko prompt_codes.json ki values se match karo
    words = {w.lower() for w in re.findall(r"[a-zA-Z]{3,}", raw_text or "")}
    stop = {"can", "you", "create", "creat", "prompt", "woman", "with", "in", "and", "the"}
    keywords = words - stop
    if not keywords:
        return [], unknown

    scored: list[tuple[int, str, str]] = []
    for code, desc in ALL_CODES.items():
        desc_words = set(re.findall(r"[a-zA-Z]{3,}", desc.lower()))
        score = len(keywords & desc_words)
        if score > 0:
            scored.append((score, code, desc))

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = [(code, desc) for _, code, desc in scored[:5]]
    return top, unknown

# --- Prompt Codes (ONLY prompt_codes.json, NO Gemini) ---
_CODES_FILE = Path(__file__).with_name("prompt_codes.json")
FALLBACK_CODES = {
    "L1": "Soft natural daylight with gentle shadows",
    "L2": "Warm golden hour sunlight with soft glow",
    "NS1": "soft sheer net saree",
    "NS5": "embroidered net saree",
    "Z1": "full-body wide frame",
    "Y1": "mountain pose",
    "W1": "walking toward camera",
}

_CODE_RE = re.compile(r"\b([A-Z]{1,3}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def _load_codes() -> dict[str, str]:
    codes = dict(FALLBACK_CODES)
    if _CODES_FILE.exists():
        try:
            raw = json.loads(_CODES_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    key = str(k).strip().upper()
                    val = str(v).strip()
                    if key and val:
                        codes[key] = val
                logger.info("Loaded %d codes from %s", len(codes), _CODES_FILE.name)
        except Exception as exc:
            logger.warning("prompt_codes.json load error: %s", exc)
    return codes


ALL_CODES = _load_codes()


def reload_codes() -> dict[str, str]:
    global ALL_CODES
    ALL_CODES = _load_codes()
    return ALL_CODES


def extract_codes_only(raw_text: str) -> tuple[list[tuple[str, str]], list[str], str]:
    if not raw_text:
        return [], [], ""
    seen: set[str] = set()
    matched: list[tuple[str, str]] = []
    unknown: list[str] = []
    for m in _CODE_RE.finditer(raw_text):
        code = m.group(1).upper()
        if code in ALL_CODES:
            if code not in seen:
                seen.add(code)
                matched.append((code, ALL_CODES[code]))
        elif code not in unknown:
            unknown.append(code)
    merged_prompt = ", ".join(desc for _, desc in matched).strip()
    return matched, unknown, merged_prompt


def expand_codes(text: str) -> str:
    if not text:
        return ""
    return _CODE_RE.sub(lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)), text)


def format_code_prompt_output(raw_text: str) -> str:
    matched, unknown, merged_prompt = extract_codes_only(raw_text)
    if not matched:
        msg = "prompt_codes.json mein koi matching code nahi mila."
        if unknown:
            msg += f"\nUnknown codes: {', '.join(unknown)}"
        msg += "\nExample: /prompt NS5 L2 Z1"
        return msg
    lines = [
        f"Codes: {', '.join(c for c, _ in matched)}",
        f"Prompt: {merged_prompt}",
    ]
    if unknown:
        lines.append(f"Ignored (not in JSON): {', '.join(unknown)}")
    return "\n".join(lines)


# --- User State (Default: direct normal "chat") ---
USER_MODE: dict[int, str] = {}       # chat | roleplay | prompt
USER_NAME: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
USER_LANG: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}
USER_LOCKS: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def build_options_keyboard(uid: int) -> InlineKeyboardMarkup:
    mode = USER_MODE.get(uid, "chat")
    lang = USER_LANG.get(uid, "auto")

    def m_label(key: str, text: str) -> str:
        return f"[✓] {text}" if mode == key else text

    def l_label(key: str, text: str) -> str:
        return f"[✓] {text}" if lang == key else text

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(m_label("chat", "Chat"), callback_data="mode:chat"),
                InlineKeyboardButton(m_label("roleplay", "Roleplay"), callback_data="mode:roleplay"),
                InlineKeyboardButton(m_label("prompt", "Prompt (JSON)"), callback_data="mode:prompt"),
            ],
            [
                InlineKeyboardButton(l_label("auto", "Auto"), callback_data="lang:auto"),
                InlineKeyboardButton(l_label("hinglish", "Hinglish"), callback_data="lang:hinglish"),
                InlineKeyboardButton(l_label("hindi", "Hindi"), callback_data="lang:hindi"),
            ],
            [
                InlineKeyboardButton(l_label("telugu", "Telugu"), callback_data="lang:telugu"),
                InlineKeyboardButton(l_label("english", "English"), callback_data="lang:english"),
            ],
        ]
    )


async def _run_with_action(update: Update, action: ChatAction, coro):
    if not update.message:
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
    try:
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_inst + CLEAN_PLAIN_TEXT_RULE,
                temperature=temperature,
            ),
        )
        return clean_text(resp.text or "") or "Hmm, ek second... phir se bolo?"
    except Exception as exc:
        logger.error("Gemini error: %s", exc)
        return f"Connection mein thodi dikkat aayi: {exc}"


async def _call_gemini_safe(
    update: Update,
    prompt: str,
    system_inst: str,
    temperature: float = 0.85,
) -> str:
    coro = asyncio.to_thread(_ask_gemini, prompt, system_inst, temperature)
    try:
        return await asyncio.wait_for(
            _run_with_action(update, ChatAction.TYPING, coro),
            timeout=GEMINI_TIMEOUT_SEC,
        )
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
    lang = USER_LANG.get(uid, "auto")
    sys_inst = f"You are a clear, helpful assistant. Preferred language mode: {lang}."
    reply = await _call_gemini_safe(update, text, sys_inst, 0.65)
    await update.message.reply_text(reply[:4000])


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    if not update.message:
        return

    async with USER_LOCKS[uid]:
        name = USER_NAME.get(uid, DEFAULT_BOT_NAME)
        vibe = USER_VIBE.get(uid, DEFAULT_VIBE)
        tone = USER_TONE.get(uid, "romantic")
        preferred_lang = USER_LANG.get(uid, "auto")
        hist = ROLEPLAY_HIST.get(uid, [])[-4:]

        prompt, system_inst = build_roleplay_prompt(
            user_text=text,
            history=hist,
            persona_name=name,
            vibe=vibe,
            tone=tone,
            preferred_lang=preferred_lang,
        )
        raw = await _call_gemini_safe(update, prompt, system_inst, 0.88)
        reply = clean_roleplay_reply(raw, name)

        if looks_robotic(reply) and "network slow" not in reply.lower():
            retry_prompt = (
                f"Reply as {name} in 1-2 short lines. No AI/bot/assistant words. User: {text}"
            )
            retry_raw = await _call_gemini_safe(update, retry_prompt, system_inst, 0.9)
            cleaned_retry = clean_roleplay_reply(retry_raw, name)
            reply = (
                f"Main {name} hoon... yahin hoon. Batao kya chal raha hai?"
                if looks_robotic(cleaned_retry)
                else cleaned_retry
            )

        hist.append(f"User: {text}")
        hist.append(f"{name}: {reply}")
        ROLEPLAY_HIST[uid] = hist[-6:]

        await update.message.reply_text(reply[:4000])


# --- Command & Callback Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE.setdefault(uid, "chat")
    USER_LANG.setdefault(uid, "auto")
    await update.message.reply_text(
        "Direct chat ON hai. Neeche se Mode ya Language change karein:\n"
        "/options - Mode & Language buttons\n"
        "/chat <msg> - Normal chat\n"
        "/roleplay <msg> - Ruby roleplay\n"
        "/prompt <codes> - JSON codes prompt\n"
        "/lang <auto|hinglish|hindi|telugu|english>\n"
        "/vibe <deep|romantic|care|flirty|bold>\n"
        "/reloadcodes - Reload prompt_codes.json\n"
        "/img <codes/prompt> - Image\n"
        "/reset - Reset memory",
        reply_markup=build_options_keyboard(uid),
    )


async def options_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    mode = USER_MODE.get(uid, "chat")
    lang = USER_LANG.get(uid, "auto")
    await update.message.reply_text(
        f"Current Mode: {mode} | Language: {lang}",
        reply_markup=build_options_keyboard(uid),
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()
    uid = query.from_user.id
    data = query.data

    if data.startswith("mode:"):
        mode = data.split(":", 1)[1]
        if mode in {"chat", "roleplay", "prompt"}:
            USER_MODE[uid] = mode
    elif data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang in SUPPORTED_LANGS:
            USER_LANG[uid] = lang

    mode = USER_MODE.get(uid, "chat")
    lang = USER_LANG.get(uid, "auto")
    try:
        await query.edit_message_text(
            f"Current Mode: {mode} | Language: {lang}",
            reply_markup=build_options_keyboard(uid),
        )
    except Exception:
        pass


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Direct chat mode ON.")
        return
    await _send_chat_reply(update, uid, text)


async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Roleplay mode ON. Ruby yahin hai.")
        return
    await _send_roleplay_reply(update, uid, text)


async def vibe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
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
    await update.message.reply_text(f"Roleplay mood set: {raw}")


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    choice = (" ".join(context.args)).strip().lower()
    if choice not in SUPPORTED_LANGS:
        cur = USER_LANG.get(uid, "auto")
        await update.message.reply_text(
            f"Current language: {cur}\nUse: /lang auto | hinglish | hindi | telugu | english",
            reply_markup=build_options_keyboard(uid),
        )
        return
    USER_LANG[uid] = choice
    await update.message.reply_text(f"Language set to: {choice}")


async def prompt_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "prompt"
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Prompt mode ON (JSON codes only). E.g. /prompt NS5 L2 Z1")
        return
    await update.message.reply_text(format_code_prompt_output(raw)[:4000])


async def reloadcodes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    codes = reload_codes()
    await update.message.reply_text(f"prompt_codes.json reloaded ({len(codes)} codes).")


async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Example: /code NS5 L1 Z1")
        return
    await update.message.reply_text(expand_codes(text)[:4000])


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    raw_prompt = " ".join(context.args).strip()
    if not raw_prompt:
        await update.message.reply_text("Example: /img NS5 L2 Z1")
        return
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY missing hai.")
        return

    _, _, merged = extract_codes_only(raw_prompt)
    final_prompt = merged or expand_codes(raw_prompt)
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
    if not update.message:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    USER_MODE[uid] = "chat"
    await update.message.reply_text("Reset done. Direct chat mode ON.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return

    mode = USER_MODE.get(uid, "chat")
    if mode == "prompt":
        await update.message.reply_text(format_code_prompt_output(text)[:4000])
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

    logger.info("Starting Ruby bot... TEXT_MODEL=%s IMAGE_MODEL=%s", TEXT_MODEL, IMAGE_MODEL)
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_error_handler(error_handler)

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("options", options_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("prompt", prompt_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("reloadcodes", reloadcodes_cmd))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
