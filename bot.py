import io
import json
import os
import re
from pathlib import Path

from google import genai
from google.genai import types
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# --- Config ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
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

# --- Text Cleaner ---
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

# --- Prompt Codes (Optional JSON + Built-in fallback) ---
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
            print(f"Warning: prompt_codes.json load error: {exc}")
    return codes

ALL_CODES = _load_codes()
_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)

def expand_codes(text: str) -> str:
    if not text:
        return ""
    return _CODE_RE.sub(lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)), text)

# --- User State (Memory & Modes) ---
USER_MODE: dict[int, str] = {}       # "chat" or "roleplay"
USER_VIBE: dict[int, str] = {}       # Roleplay persona/vibe
ROLEPLAY_HIST: dict[int, list] = {}  # Short history per user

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
        return f"Gemini Error: {exc}"

# --- Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    msg = (
        "Bot Ready!\n\n"
        "Commands:\n"
        "/chat <message> - AI Chat\n"
        "/roleplay <message> - Roleplay Mode\n"
        "/vibe <character> - Roleplay character set karein\n"
        "/reset - Roleplay memory clear karein\n"
        "/img <prompt> - Image banayein (prompt codes support ke saath)\n"
        "/code <text> - Prompt codes expand karein"
    )
    await update.message.reply_text(msg)

async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    USER_MODE[uid] = "chat"
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Chat mode ON. Ab koi bhi message bhejein.")
        return
    reply = _ask_gemini(text, "You are a helpful, friendly AI assistant.")
    await update.message.reply_text(reply)

async def vibe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    uid = update.effective_user.id
    ROLEPLAY_HIST[uid] = []
    await update.message.reply_text("Roleplay history clear ho gayi.")

async def roleplay_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    context_prompt = "\n".join(hist)
    reply = _ask_gemini(
        context_prompt,
        f"Stay in character as: {vibe}. Reply naturally in the user's language.",
    )
    hist.append(f"AI: {reply}")
    ROLEPLAY_HIST[uid] = hist[-8:]
    await update.message.reply_text(reply)

async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("Example: /code NS5 with L1 and Z1")
        return
    await update.message.reply_text(expand_codes(text))

async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        await update.message.reply_text(f"Image Error: {exc}")

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return
    if USER_MODE.get(uid) == "roleplay":
        await _send_roleplay_reply(update, uid, text)
    else:
        reply = _ask_gemini(text, "You are a helpful, friendly AI assistant.")
        await update.message.reply_text(reply)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN missing in Railway Variables!")
    print(f"Starting bot... TEXT_MODEL={TEXT_MODEL}, IMAGE_MODEL={IMAGE_MODEL}")
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("roleplay", roleplay_cmd))
    app.add_handler(CommandHandler("vibe", vibe_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.run_polling()

if __name__ == "__main__":
    main()
