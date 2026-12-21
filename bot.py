import io
import os
import requests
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

TELEGRAM_TOKEN = (
    os.getenv("TELEGRAM_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or ""
).strip()
GEMINI_API_KEY = (
    os.getenv("GEMINI_API_KEY")
    or os.getenv("GOOGLE_API_KEY")
    or ""
).strip()
YORESPOT_API_KEY = os.getenv("YORESPOT_API_KEY", "").strip()
YORESPOT_API_URL = os.getenv("YORESPOT_API_URL", "").strip()
TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
import requests, time
IMAGE_KEYWORDS = (
    "image", "img", "photo", "pic", "picture", "draw", "generate",
    "create", "make", "poster", "logo", "wallpaper",
    "इमेज", "फोटो", "तस्वीर", "चित्र", "बनाओ", "बनाएं", "पोस्टर", "लोगो",
)


def is_image_request(text: str) -> bool:
    t = text.lower().strip()
    return t.startswith(("img:", "image:", "draw:")) or any(k in t for k in IMAGE_KEYWORDS)


def clean_prompt(text: str) -> str:
    t = text.strip()
    low = t.lower()
    for p in ("img:", "image:", "draw:"):
        if low.startswith(p):
            return t[len(p):].strip() or t
    return t


def generate_yorespot_image(prompt: str) -> bytes | None:
    if not YORESPOT_API_KEY or not YORESPOT_API_URL:
        return None
    try:
        r = requests.post(
            YORESPOT_API_URL,
            headers={
                "Authorization": f"Bearer {YORESPOT_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"prompt": prompt},
            timeout=60,
        )
        r.raise_for_status()
        if "image/" in r.headers.get("Content-Type", "").lower():
            return r.content
        data = r.json()
        url = data.get("image_url") or data.get("url")
        if url:
            img = requests.get(url, timeout=60)
            img.raise_for_status()
            return img.content
    except Exception as exc:
        print(f"YoReSpot error: {exc}")
    return None


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text("चैट के लिए मैसेज भेजें, इमेज के लिए /img <prompt> लिखें।")


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await update.message.reply_text("उपयोग: /img cute puppy")
        return
    await context.bot.send_chat_action(update.effective_chat.id, "upload_photo")
    img_bytes = generate_yorespot_image(prompt)
    if not img_bytes:
        await update.message.reply_text("YoReSpot से इमेज नहीं बन पाई।")
        return
    buf = io.BytesIO(img_bytes)
    buf.name = "yorespot.jpg"
    await update.message.reply_photo(photo=buf, caption="YoReSpot")


async def handle_msg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if is_image_request(text):
        await context.bot.send_chat_action(update.effective_chat.id, "upload_photo")
        img_bytes = generate_yorespot_image(clean_prompt(text))
        if not img_bytes:
            await update.message.reply_text("YoReSpot से इमेज नहीं बन पाई।")
            return
        buf = io.BytesIO(img_bytes)
        buf.name = "yorespot.jpg"
        await update.message.reply_photo(photo=buf, caption="YoReSpot")
        return
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY सेट नहीं है।")
        return
    await context.bot.send_chat_action(update.effective_chat.id, "typing")
    resp = client.models.generate_content(
        model=TEXT_MODEL,
        contents=text,
        config=types.GenerateContentConfig(system_instruction="You are a helpful chat assistant."),
    )
    await update.message.reply_text((resp.text or "कोई जवाब नहीं मिला।").strip())


def main() -> None:
    token = (os.getenv("TELEGRAM_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or TELEGRAM_TOKEN).strip()
    if not token:
        raise RuntimeError("TELEGRAM_TOKEN missing")
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_msg))
    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
