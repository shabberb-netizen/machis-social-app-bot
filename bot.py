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


async def prompt_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Example: /prompt Ruby saree golden hour portrait")
        return

    expanded = expand_codes(raw)
    system_inst = (
        "You are a concise prompt writer. Expand the user's idea into one rich, "
        "clear image-generation prompt (lighting, camera angle, framing, mood, "
        "clean non-explicit styling). Output plain text only."
    )
    created = _ask_gemini(expanded, system_inst, temperature=0.8)
    await update.message.reply_text(created[:4000])

def clean_text(text: str) -> str:
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# --- Prompt Codes ---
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
USER_MODE: dict[int, str] = {}         # default roleplay for natural feel
USER_NAME: dict[int, str] = {}
USER_VIBE: dict[int, str] = {}
USER_TONE: dict[int, str] = {}
USER_VOICE: dict[int, bool] = {}
ROLEPLAY_HIST: dict[int, list[str]] = {}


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


async def _maybe_send_voice(update: Update, text: str):
    uid = update.effective_user.id
    if not USER_VOICE.get(uid, False) or not update.message:
        return
    spoken = re.sub(r"[^\w\s\u0900-\u097F.,!?'-]", " ", text)
    spoken = re.sub(r"\s+", " ", spoken).strip()[:450]
    if not spoken:
        return
    try:
        from gtts import gTTS

        lang = "hi" if re.search(r"[\u0900-\u097F]|\b(main|tum|mera|kya|hai|hoon|jao|aao|pyar|jaan)\b", spoken, re.I) else "en"
        buf = io.BytesIO()
        gTTS(text=spoken, lang=lang).write_to_fp(buf)
        buf.seek(0)
        buf.name = "ruby_voice.mp3"
        await update.message.reply_voice(voice=buf)
    except Exception as exc:
        logger.warning("Voice send failed: %s", exc)


async def _send_roleplay_reply(update: Update, uid: int, text: str):
    if not update.message:
        return
    name = USER_NAME.get(uid, DEFAULT_BOT_NAME)
    vibe = USER_VIBE.get(uid, DEFAULT_VIBE)
    tone = USER_TONE.get(uid, "romantic")
    hist = ROLEPLAY_HIST.get(uid, [])[-6:]

    prompt, system_inst = build_roleplay_prompt(
        user_text=text,
        history=hist,
        persona_name=name,
        vibe=vibe,
        tone=tone,
    )
    reply = clean_roleplay_reply(_ask_gemini(prompt, system_inst, temperature=0.92), name)

    if looks_robotic(reply):
        retry_prompt = (
            f"Rewrite this strictly as {name} talking naturally to someone close. "
            f"No AI/bot/assistant words at all. User said: {text}"
        )
        reply = clean_roleplay_reply(_ask_gemini(retry_prompt, system_inst, temperature=0.95), name)
        if looks_robotic(reply):
            reply = f"Main {name} hoon... tumhare saath yahin hoon. Batao aaj kya chal raha hai?"

    hist.append(f"User: {text}")
    hist.append(f"{name}: {reply}")
    ROLEPLAY_HIST[uid] = hist[-8:]

    await update.message.reply_text(reply[:4000])
    await _maybe_send_voice(update, reply)


# --- Command Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    USER_NAME.setdefault(uid, DEFAULT_BOT_NAME)
    USER_TONE.setdefault(uid, "romantic")
    await update.message.reply_text(
        "Hey... main Ruby hoon. Seedha baat karo ya commands use karo:\n"
        "/roleplay <msg> - Ruby mode\n"
        "/vibe <deep|romantic|care|flirty> - Mood/tone badlo\n"
        "/voice <on|off> - Voice note replies\n"
        "/chat <msg> - Normal assistant chat\n"
        "/reset - Memory clear\n"
        "/code <text> - Prompt codes\n"
        "/img <prompt> - Image generation"
    )


async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "roleplay"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Ruby yahin hai... bolo kya baat karni hai?")
        return
    await _send_roleplay_reply(update, uid, text)


async def vibe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text("Use: /vibe deep | romantic | care | flirty")
        return
    key = raw.lower()
    if key in {"deep", "romantic", "care", "flirty"}:
        USER_TONE[uid] = key
        USER_VIBE[uid] = DEFAULT_VIBE
    else:
        USER_VIBE[uid] = raw
    USER_MODE[uid] = "roleplay"
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text(f"Ruby ka mood set ho gaya: {raw}")


async def voice_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    arg = (" ".join(context.args)).strip().lower()
    if arg in {"on", "1", "true", "yes"}:
        USER_VOICE[uid] = True
        await update.message.reply_text("Voice replies ON.")
    elif arg in {"off", "0", "false", "no"}:
        USER_VOICE[uid] = False
        await update.message.reply_text("Voice replies OFF.")
    else:
        cur = "ON" if USER_VOICE.get(uid, False) else "OFF"
        await update.message.reply_text(f"Voice replies abhi {cur} hain. Use /voice on ya /voice off.")


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Chat mode ON. Koi sawaal poochho.")
        return
    reply = _ask_gemini(text, "You are a clear, helpful assistant.", temperature=0.6)
    await update.message.reply_text(reply[:4000])


async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text("Baat-cheet ki history clear kar di.")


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
        await update.message.reply_text("Example: /img warm portrait L2")
        return
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY missing hai.")
        return
    final_prompt = expand_codes(raw_prompt)
    await update.message.reply_text("Image bana rahi hoon...")
    try:
        res = client.models.generate_images(
            model=IMAGE_MODEL,
            prompt=final_prompt,
            config=types.GenerateImagesConfig(number_of_images=1),
        )
        if res.generated_images:
            bio = io.BytesIO(res.generated_images[0].image.image_bytes)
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
    if USER_MODE.get(uid, "roleplay") == "chat":
        reply = _ask_gemini(text, "You are a clear, helpful assistant.", temperature=0.6)
        await update.message.reply_text(reply[:4000])
    else:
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
    app.add_handler(CommandHandler("voice", voice_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("prompt", prompt_cmd))  # <-- yahan
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
  
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
