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
    DEFAULT_BOT_NAME,
    DEFAULT_VIBE,
    build_roleplay_prompt,
    clean_roleplay_reply,
    looks_robotic,
)

BASE_DIR = Path(__file__).resolve().parent
MAINTENANCE_FILE = BASE_DIR / "bot_updating.flag"
LANG_STATE_FILE = BASE_DIR / "user_languages.json"
CODES_FILE = BASE_DIR / "prompt_codes.json"
FALLBACK_CODES_FILE = BASE_DIR / "prompt_code.json"

BRAND_NAME = "Machis"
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


def get_all_codes() -> dict[str, str]:
    merged = dict(FALLBACK_CODES)
    merged.update(getattr(prompt_engine, "codes", {}))
    return merged

def reload_codes() -> dict[str, str]:
    return prompt_engine.reload()


def extract_codes_only(raw_text: str) -> tuple[list[tuple[str, str]], list[str], str]:
    codes_map = get_all_codes()
    if not raw_text:
        return [], [], ""
    seen: set[str] = set()
    matched: list[tuple[str, str]] = []
    unknown: list[str] = []
    for m in _CODE_RE.finditer(raw_text):
        code = m.group(1).upper()
        if code in codes_map:
            if code not in seen:
                seen.add(code)
                matched.append((code, codes_map[code]))
        elif code not in unknown:
            unknown.append(code)
    merged_prompt = ", ".join(desc for _, desc in matched).strip()
    return matched, unknown, merged_prompt


def expand_codes(text: str) -> str:
    if not text:
        return ""
    codes_map = get_all_codes()
    return _CODE_RE.sub(lambda m: codes_map.get(m.group(0).upper(), m.group(0)), text)


def format_text_prompt_output(raw_text: str) -> str:
    final_prompt, matched_keys = prompt_engine.build_text_prompt(raw_text)
    if not final_prompt:
        return "Example: /prompt net saree golden hour"
    if matched_keys:
        return f"Matched: {', '.join(matched_keys)}\nPrompt: {final_prompt}"
    return f"Prompt: {final_prompt}"


def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return sanitize_brand_text(text).strip()


# --- User State ---
USER_MODE: dict[int, str] = {}       # chat | roleplay | prompt
USER_NAME: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}
USER_LOCKS: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def build_options_keyboard(uid: int) -> InlineKeyboardMarkup:
    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)

    def m_label(key: str, text: str) -> str:
        return f"[✓] {text}" if mode == key else text

    def l_label(key: str, text: str) -> str:
        return f"[✓] {text}" if lang == key else text

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(m_label("chat", "Chat"), callback_data="mode:chat"),
                InlineKeyboardButton(m_label("roleplay", "Roleplay"), callback_data="mode:roleplay"),
                InlineKeyboardButton(m_label("prompt", "Prompt"), callback_data="mode:prompt"),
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
    lang_code = get_user_lang(uid)
    sys_inst = build_gemini_system_instruction("chat", lang_code)
    reply = await generate_gemini_reply(sys_inst, text, update=update, temperature=0.65)
    await update.message.reply_text(reply[:4000])


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    if not update.message:
        return

    async with USER_LOCKS[uid]:
        name = BRAND_NAME
        vibe = USER_VIBE.get(uid, DEFAULT_VIBE)
        tone = USER_TONE.get(uid, "romantic")
        lang_code = get_user_lang(uid)
        hist = ROLEPLAY_HIST.get(uid, [])[-4:]

        prompt, system_inst = build_roleplay_prompt(
            user_text=text,
            history=hist,
            persona_name=name,
            vibe=vibe,
            tone=tone,
            preferred_lang=SUPPORTED_LANGUAGES.get(lang_code, "Hindi"),
        )
        system_inst = f"{build_gemini_system_instruction('roleplay', lang_code)} {system_inst}"

        raw = await generate_gemini_reply(system_inst, prompt, update=update, temperature=0.88)
        reply = sanitize_brand_text(clean_roleplay_reply(raw, name))

        if looks_robotic(reply) and "network slow" not in reply.lower():
            retry_prompt = f"Reply as {name} in 1-2 short lines. User: {text}"
            retry_raw = await generate_gemini_reply(system_inst, retry_prompt, update=update, temperature=0.9)
            cleaned_retry = sanitize_brand_text(clean_roleplay_reply(retry_raw, name))
            reply = (
                f"Main {name} hoon... yahin hoon. Batao kya chal raha hai?"
                if looks_robotic(cleaned_retry)
                else cleaned_retry
            )

        hist.append(f"User: {text}")
        hist.append(f"{name}: {reply}")
        ROLEPLAY_HIST[uid] = hist[-6:]

        await update.message.reply_text(reply[:4000])


# --- Commands ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    USER_MODE.setdefault(uid, "chat")
    await update.message.reply_text(
        f"{BRAND_NAME} ready hai. Mode aur Indian language chunein:\n"
        "/options - Mode & Language buttons\n"
        "/chat <msg> - Normal chat\n"
        "/roleplay <msg> - Roleplay\n"
        "/prompt <codes> - JSON codes prompt\n"
        "/lang - Language menu\n"
        "/vibe <deep|romantic|care|flirty|bold>\n"
        "/reloadcodes - Reload codes\n"
        "/img <codes/prompt> - Image\n"
        "/repair on|off - Maintenance mode\n"
        "/reset - Reset memory",
        reply_markup=build_options_keyboard(uid),
    )


async def options_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    await update.message.reply_text(
        f"{BRAND_NAME} | Mode: {mode} | Language: {SUPPORTED_LANGUAGES[lang]}",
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
    data = query.data

    if data.startswith("mode:"):
        mode = data.split(":", 1)[1]
        if mode in {"chat", "roleplay", "prompt"}:
            USER_MODE[uid] = mode
    elif data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang in SUPPORTED_LANGUAGES:
            _save_user_lang(uid, lang)

    mode = USER_MODE.get(uid, "chat")
    lang = get_user_lang(uid)
    try:
        await query.edit_message_text(
            f"{BRAND_NAME} | Mode: {mode} | Language: {SUPPORTED_LANGUAGES[lang]}",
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
    USER_MODE[uid] = "prompt"
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Prompt mode ON. Example: /prompt net saree golden hour")
        return

    final_prompt, matched_keys = prompt_engine.build_text_prompt(raw)
    if matched_keys:
        reply = f"Matched: {', '.join(matched_keys)}\nPrompt: {final_prompt}"
    else:
        reply = f"Prompt: {final_prompt}"
    await update.message.reply_text(reply[:4000])

async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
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


async def prompt_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(f"{BRAND_NAME} is currently under repair or updating.")
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "prompt"
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Example: /image prompt")
        return
    await update.message.reply_text(format_code_prompt_output(raw)[:4000])


async def reloadcodes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    codes = reload_codes()
    await update.message.reply_text(f"{BRAND_NAME}: {len(codes)} prompt codes reloaded.")

    
    mode = USER_MODE.get(uid, "chat")
    logger.info("TEXT_HANDLER uid=%s mode=%s text=%s", uid, mode, text)
    if mode == "prompt":


async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Example: /code NS5 L1 Z1")
        return
    await update.message.reply_text(expand_codes(text)[:4000])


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
    final_prompt, _ = prompt_engine.build_text_prompt(raw_prompt)


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    raw_prompt = " ".join(context.args).strip()
    if not raw_prompt:
        await update.message.reply_text("Example: /img net saree golden hour")
        return
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(
            f"{BRAND_NAME} is currently under repair or updating. Please try again shortly."
        )
        return

    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return

    mode = USER_MODE.get(uid, "chat")
    if mode == "prompt":
        final_prompt, matched_keys = prompt_engine.build_text_prompt(text)
        if matched_keys:
            reply = f"Matched: {', '.join(matched_keys)}\nPrompt: {final_prompt}"
        else:
            reply = f"Prompt: {final_prompt}"
        await update.message.reply_text(reply[:4000])
        return

    if mode == "roleplay":
        await _send_roleplay_reply(update, uid, text)
        return

    await _send_chat_reply(update, uid, text)

    final_prompt, _ = prompt_engine.build_text_prompt(raw_prompt)
    # ... aage image generate karne ka code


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
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    USER_MODE[uid] = "chat"
    await update.message.reply_text(f"Reset done. {BRAND_NAME} chat mode ON.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if is_bot_updating():
        await update.message.reply_text(
            f"{BRAND_NAME} is currently under repair or updating. Please try again shortly."
        )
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

    logger.info("Starting %s bot... TEXT_MODEL=%s IMAGE_MODEL=%s", BRAND_NAME, TEXT_MODEL, IMAGE_MODEL)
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
    app.add_handler(CommandHandler("repair", maintenance_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
