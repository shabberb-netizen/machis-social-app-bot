import io
import json
import logging
import os
import re
from pathlib import Path

from google import genai
from google.genai import types
from telegram import Update
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("telegram_bot")

# --- Env Config (supports both TELEGRAM_BOT_TOKEN and BOT_TOKEN) ---
BOT_TOKEN = (
    os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("BOT_TOKEN")
    or ""
).strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

import io
from gtts import gTTS

async def send_ruby_voice(update, text: str, lang: str = "hi"):
    buf = io.BytesIO()
    gTTS(text=text[:600], lang=lang).write_to_fp(buf)
    buf.seek(0)
    await update.message.reply_voice(voice=buf)

try:
    from model import get_model_config

    _cfg = get_model_config()
    TEXT_MODEL = _cfg["text_model"]
    IMAGE_MODEL = _cfg["image_model"]
except Exception:
    TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
    IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# --- Plain Text Cleaner ---
CLEAN_PLAIN_TEXT_RULE = (
    " Output plain text only. Never use **, ***, ###, ---, or > blockquotes."
)


def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# --- Prompt Codes (Optional JSON + Built-in Fallback) ---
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


def _load_codes() -> dict[str, str]:
    codes = dict(FALLBACK_CODES)
    if _CODES_FILE.exists():
        try:
            raw = json.loads(_CODES_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    codes[str(k).strip().upper()] = str(v).strip()
        except Exception as exc:
            logger.warning("prompt_codes.json load error: %s", exc)
    return codes


ALL_CODES = _load_codes()
_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def expand_codes(text: str) -> str:
    if not text:
        return ""
    return _CODE_RE.sub(lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)), text)


# --- User State ---
USER_MODE: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}


def _ask_gemini(prompt: str, system_inst: str) -> str:
    if client is None:
        return "Error: Railway Variables mein GEMINI_API_KEY missing hai."
    try:
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_inst + CLEAN_PLAIN_TEXT_RULE
            ),
        )
        return clean_text(resp.text or "") or "Koi response nahi mila."
    except Exception as exc:
        logger.error("Gemini error: %s", exc)
        return f"Gemini Error: {exc}"


# --- Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    logger.info("/start received from user_id=%s", uid)
    await update.message.reply_text(
        "Bot Ready!\n\n"
        "Commands:\n"
        "/chat <message> - AI Chat\n"
        "/roleplay <message> - Roleplay Mode\n"
        "/vibe <character> - Roleplay character set karein\n"
        "/reset - Roleplay memory clear karein\n"
        "/code <text> - Prompt codes expand karein\n"
        "/img <prompt> - Image banayein"
    )


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Chat mode ON. Ab koi bhi message bhejein.")
        return
    reply = _ask_gemini(text, "You are a helpful, friendly AI assistant.")
    await update.message.reply_text(reply[:4000])


async def vibe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    vibe = " ".join(context.args).strip()
    if not vibe:
        await update.message.reply_text("Example: /vibe friendly best friend")
        return
    USER_VIBE[uid] = vibe
    USER_MODE[uid] = "roleplay"
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text(f"Roleplay vibe set ho gaya: {vibe}")


async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text("Roleplay history clear ho gayi.")

try:
    from roleplay import DEFAULT_BOT_NAME, DEFAULT_VIBE, build_roleplay_prompt, clean_roleplay_reply
except Exception:
    DEFAULT_BOT_NAME = "Ruby"
    DEFAULT_VIBE = "You are Ruby, a warm, natural, expressive conversational companion."
    def build_roleplay_prompt(user_text, history, persona_name=DEFAULT_BOT_NAME, vibe=DEFAULT_VIBE):
        recent = history[-6:] + [f"User: {user_text}"]
        return "\n".join(recent), f"Your name is {persona_name}. {vibe}"
    def clean_roleplay_reply(text):
        return re.sub(r"^\s*(AI|Assistant)\s*:\s*", "", text or "", flags=re.IGNORECASE).strip()

async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Roleplay mode ON. Ab apna dialogue bhejein.")
        return
    await _send_roleplay_reply(update, uid, text)


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    vibe = USER_VIBE.get(uid, "warm, expressive, natural conversational companion")
    hist = ROLEPLAY_HIST.get(uid, [])[-6:]
    hist.append(f"User: {text}")
    reply = _ask_gemini(
        "\n".join(hist),
        f"Stay in character as: {vibe}. Reply naturally in the user's language.",
    )
    hist.append(f"AI: {reply}")
    ROLEPLAY_HIST[uid] = hist[-8:]
    await update.message.reply_text(reply[:4000])


async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Example: /code NS5 with L1 and Z1")
        return
    await update.message.reply_text(expand_codes(text)[:4000])


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    raw_prompt = " ".join(context.args).strip()
    if not raw_prompt:
        await update.message.reply_text("Example: /img beautiful portrait L2")
        return
    if client is None:
        await update.message.reply_text("Error: GEMINI_API_KEY missing hai.")
        return

    final_prompt = expand_codes(raw_prompt)
    await update.message.reply_text("Image bana raha hoon...")

    try:
        res = client.models.generate_images(
            model=IMAGE_MODEL,
            prompt=final_prompt,
            config=types.GenerateImagesConfig(number_of_images=1),
        )
        if res.generated_images:
            img_bytes = res.generated_images[0].image.image_bytes
            bio = io.BytesIO(img_bytes)
            bio.name = "output.jpg"
            await update.message.reply_photo(photo=bio, caption=final_prompt[:1000])
            return
        await update.message.reply_text("Image generate nahi ho saki.")
    except Exception as exc:
        logger.error("Image error: %s", exc)
        await update.message.reply_text(f"Image Error: {exc}")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return
    if USER_MODE.get(uid) == "roleplay":
        await _send_roleplay_reply(update, uid, text)
    else:
        reply = _ask_gemini(text, "You are a helpful, friendly AI assistant.")
        await update.message.reply_text(reply[:4000])


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    err = context.error
    if isinstance(err, Conflict):
        logger.error("Telegram Conflict: dusri jagah bhi yahi bot token polling chala raha hai.")
    elif isinstance(err, InvalidToken):
        logger.error("Telegram InvalidToken: bot token galat ya expired hai.")
    else:
        logger.error("Unhandled bot error: %s", err)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN or BOT_TOKEN missing in Railway Variables!")

    logger.info(
        "Starting bot... TEXT_MODEL=%s IMAGE_MODEL=%s GEMINI_KEY=%s",
        TEXT_MODEL,
        IMAGE_MODEL,
        "SET" if GEMINI_API_KEY else "MISSING",
    )

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_error_handler(error_handler)

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
