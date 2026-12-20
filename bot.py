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
    os.getenv("9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4")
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

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()

SYSTEM_INSTRUCTION = (
    "You are Machis, a helpful and witty Telegram assistant. "
    "Answer text questions clearly and concisely."
)

IMAGE_KEYWORDS = [
    "image", "img", "photo", "pic", "picture", "draw", "generate",
    "create", "make", "poster", "logo", "wallpaper", "illustration",
    "इमेज", "फोटो", "तस्वीर", "चित्र", "बनाओ", "बनाएं", "पोस्टर", "लोगो",
]

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def is_image_request(text: str) -> bool:
    lowered = text.lower().strip()
    if lowered.startswith(("img:", "image:", "draw:")):
        return True
    return any(word in lowered for word in IMAGE_KEYWORDS)


def clean_image_prompt(text: str) -> str:
    lowered = text.lower().strip()
    for prefix in ("img:", "image:", "draw:"):
        if lowered.startswith(prefix):
            return text[len(prefix):].strip() or text
    return text


def try_yorespot_image(prompt: str) -> bytes | None:
    if not YORESPOT_API_KEY or not YORESPOT_API_URL:
        return None

    try:
        resp = requests.post(
            YORESPOT_API_URL,
            headers={
                "Authorization": f"Bearer {YORESPOT_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"prompt": prompt},
            timeout=45,
        )
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "").lower()
        if "image/" in content_type:
            return resp.content

        data = resp.json()
        image_url = data.get("image_url") or data.get("url")
        if image_url:
            img_resp = requests.get(image_url, timeout=45)
            img_resp.raise_for_status()
            return img_resp.content
    except Exception as exc:
        print(f"YoReSpot image failed: {exc}")

    return None


def extract_gemini_image_bytes(response) -> bytes | None:
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline_data = getattr(part, "inline_data", None)
            data = getattr(inline_data, "data", None) if inline_data else None
            if data:
                return data
    return None


async def send_generated_image(update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str) -> None:
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="upload_photo")

    image_bytes = try_yorespot_image(prompt)
    source_label = "YoReSpot"

    if not image_bytes:
        if client is None:
            await update.message.reply_text("GEMINI_API_KEY सेट नहीं है, इसलिए इमेज नहीं बन पाई।")
            return

        source_label = "Gemini"
        response = client.models.generate_content(
            model=IMAGE_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
            ),
        )
        image_bytes = extract_gemini_image_bytes(response)

    if not image_bytes:
        await update.message.reply_text("माफ़ कीजिए, अभी इमेज नहीं बन पाई। कृपया दोबारा कोशिश करें।")
        return

    image_stream = io.BytesIO(image_bytes)
    image_stream.name = "generated.jpg"
    await update.message.reply_photo(
        photo=image_stream,
        caption=f"यह रही आपकी इमेज ({source_label})।",
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "नमस्ते! मैं Machis हूँ।\n"
        "• सामान्य सवालों के लिए सीधे मैसेज भेजें।\n"
        "• इमेज बनाने के लिए लिखें: 'cute puppy image' या '/img cute puppy'"
    )


async def img_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await update.message.reply_text("उपयोग: /img cute puppy dog")
        return

    try:
        await send_generated_image(update, context, prompt)
    except Exception as exc:
        await update.message.reply_text(f"इमेज बनाते समय त्रुटि आई: {str(exc)[:300]}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    try:
        if is_image_request(user_text):
            prompt = clean_image_prompt(user_text)
            await send_generated_image(update, context, prompt)
            return

        if client is None:
            await update.message.reply_text("GEMINI_API_KEY सेट नहीं है।")
            return

        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
        response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=user_text,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
            ),
        )
        reply_text = (response.text or "").strip() or "कोई जवाब नहीं मिल पाया, कृपया दोबारा पूछें।"
        await update.message.reply_text(reply_text)
    except Exception as exc:
        err_msg = str(exc)
        if "503" in err_msg or "UNAVAILABLE" in err_msg.upper():
            await update.message.reply_text("सर्वर अभी व्यस्त है। थोड़ी देर बाद फिर कोशिश करें।")
        else:
            await update.message.reply_text(f"एक त्रुटि आई: {err_msg[:300]}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    print(f"Telegram error: {context.error}")


def main() -> None:
    if not TELEGRAM_TOKEN:
       raise RuntimeError("TELEGRAM_TOKEN (या TELEGRAM_BOT_TOKEN) सेट करना ज़रूरी है!")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("img", img_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":main()
    print("ENV KEYS:", [k for k in os.environ.keys() if "TOKEN" in k or "GEMINI" in k or "KEY" in k])

