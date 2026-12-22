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
from telegram import Update
from telegram.constants import ChatAction
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return

    text_lower = text.lower()
    if text_lower == "prompt":
        USER_MODE[uid] = "prompt"
        await update.message.reply_text(
            "Prompt mode ON (JSON codes only). Codes bhejo (e.g. NS5 L2 Z1) ya /roleplay se baat karo."
        )
        return

    if text_lower in {"roleplay", "ruby", "exit", "back"}:
        USER_MODE[uid] = "roleplay"
        await _send_roleplay_reply(update, uid, "Hey Ruby")
        return

    matched, _, _ = extract_codes_only(text)
    mode = USER_MODE.get(uid, "roleplay")

    # Agar user ne JSON code bheja ya /prompt mode mein code request ki
    if matched or (
        mode == "prompt"
        and re.search(r"\b(code|codes|prompt|ns\d+|l\d+|z\d+|y\d+|w\d+)\b", text_lower)
    ):
        USER_MODE[uid] = "prompt"
        await update.message.reply_text(format_code_prompt_output(text)[:4000])
        return

    # Agar prompt mode mein plain text/words aayein to roleplay mein wapas switch karein
    if mode == "prompt":
        USER_MODE[uid] = "roleplay"
        await update.message.reply_text(
            "JSON code nahi mila, isliye Ruby roleplay mein wapas aa gayi. (Codes ke liye /prompt NS5 L2 Z1)"
        )
        await _send_roleplay_reply(update, uid, text)
        return

    if mode == "chat":
        reply = await _call_gemini_safe(update, text, "You are a clear, helpful assistant.", 0.6)
        await update.message.reply_text(reply[:4000])
        return

    await _send_roleplay_reply(update, uid, text)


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


def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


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
    """
    Sirf prompt_codes.json ke codes nikalta hai aur unse prompt banata hai.
    Koi Gemini call nahi hota.
    """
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


# --- User State ---
USER_MODE: dict[int, str] = {}       # roleplay | prompt | chat
USER_NAME: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
USER_LANG: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}
USER_LOCKS: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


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


# --- Command Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    USER_NAME.setdefault(uid, DEFAULT_BOT_NAME)
    USER_TONE.setdefault(uid, "romantic")
    USER_LANG.setdefault(uid, "auto")
    await update.message.reply_text(
        "Hey... main Ruby hoon. Modes aur commands:\n"
        "/roleplay <msg> - Ruby roleplay mode\n"
        "/prompt <codes> - Sirf prompt_codes.json se prompt banao\n"
        "/reloadcodes - prompt_codes.json reload karo\n"
        "/chat <msg> - Normal assistant chat mode\n"
        "/vibe <deep|romantic|care|flirty|bold> - Mood/tone badlo\n"
        "/lang <auto|hinglish|hindi|telugu|english> - Language lock\n"
        "/code <text> - Prompt codes expand karo\n"
        "/img <codes/prompt> - Image generation\n"
        "/rubyimg - Ruby ki reference photo\n"
        "/reset - Memory clear"
    )


async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Roleplay mode ON. Ruby yahin hai... bolo?")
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
    await update.message.reply_text(f"Ruby ka mood set ho gaya: {raw}")


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    choice = (" ".join(context.args)).strip().lower()
    allowed = {"auto", "hinglish", "hindi", "telugu", "english"}
    if choice not in allowed:
        cur = USER_LANG.get(uid, "auto")
        await update.message.reply_text(
            f"Current language: {cur}\nUse: /lang auto | hinglish | hindi | telugu | english"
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
        await update.message.reply_text(
            "Prompt mode ON (JSON-only). Codes bhejo (e.g. NS5 L2 Z1) ya /roleplay se wapas aao."
        )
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
        await update.message.reply_text("Example: /code NS5 with L1 and Z1")
        return
    await update.message.reply_text(expand_codes(text)[:4000])


async def rubyimg_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    avatar_path = Path(__file__).with_name("ruby_avatar.jpg")
    if not avatar_path.exists():
        await update.message.reply_text(
            "Repo mein ruby_avatar.jpg nahi mili. Profile photo ke liye @BotFather -> Edit Userpic use karein."
        )
        return
    await update.get_bot().send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.UPLOAD_PHOTO,
    )
    with avatar_path.open("rb") as fh:
        await update.message.reply_photo(photo=fh, caption="Ruby")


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


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Chat mode ON. Koi sawaal poochho.")
        return
    reply = await _call_gemini_safe(update, text, "You are a clear, helpful assistant.", 0.6)
    await update.message.reply_text(reply[:4000])


async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    USER_MODE[uid] = "roleplay"
    await update.message.reply_text("History clear ho gayi aur Ruby roleplay mode ON hai.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return

    text_lower = text.lower()
    if text_lower == "prompt":
        USER_MODE[uid] = "prompt"
        await update.message.reply_text("Prompt mode ON (JSON-only). Codes bhejo.")
        return

    mode = USER_MODE.get(uid, "roleplay")
    if mode == "prompt" or re.search(r"\b(creat(e)?\s+prompt|prompt\s+creat(e)?)\b", text_lower):
        USER_MODE[uid] = "prompt"
        await update.message.reply_text(format_code_prompt_output(text)[:4000])
        return

    if mode == "chat":
        reply = await _call_gemini_safe(update, text, "You are a clear, helpful assistant.", 0.6)
        await update.message.reply_text(reply[:4000])
        return

    await _send_roleplay_reply(update, uid, text)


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
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("prompt", prompt_cmd))
    app.add_handler(CommandHandler("reloadcodes", reloadcodes_cmd))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("rubyimg", rubyimg_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
