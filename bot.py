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
import requests, time

API_KEY = "ysp_your_key_here"
HEADERS = {"Authorization": f"Bearer {API_KEY}"}

# 1. Submit the job (returns immediately with status "queued")
r = requests.post(
    "https://yorespot.com/api/v2/run/qwen_edit",
    headers=HEADERS,
    files={"image": open("input.jpg", "rb")},
    data={"prompt": "your prompt here", "website": "yoursite.com"},
)
job = r.json()
status_url = job["status_url"]

# 2. Poll until the image is ready
while True:
    s = requests.get(status_url, headers=HEADERS).json()
    if s["status"] in ("completed", "failed"):
        break
    time.sleep(3)

# 3. Use the result
if s["status"] == "completed":
    print("Done:", s["images"])
    
YORESPOT_API_URL में [https://yorespot.com/api/v2/run/qwen_edit](https://yorespot.com/api/v2/run/qwen_edit)
  
print("Failed:", s.get("error"))
    curl -X POST https://yorespot.com/api/v2/run/qwen_edit \
  -H "Authorization: Bearer ysp_your_key_here" \
  -F "prompt=change the hair color to blonde" \
  -F "image=@source_image.png"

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


def generate_yorespot_image(prompt: str) -> bytes | None:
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
            timeout=60,
        )
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "").lower()
        if "image/" in content_type:
            return resp.content

        data = resp.json()
        image_url = data.get("image_url") or data.get("url")
        if image_url:
            img_resp = requests.get(image_url, timeout=60)
            img_resp.raise_for_status()
            return img_resp.content
    except Exception as exc:
        print(f"YoReSpot image error: {exc}")

    return None


async def send_yorespot_image(update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str) -> None:
    if not YORESPOT_API_KEY or not YORESPOT_API_URL:
        await update.message.reply_text("YORESPOT_API_KEY या YORESPOT_API_URL सेट नहीं है।")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="upload_photo")
    image_bytes = generate_yorespot_image(prompt)

    if not image_bytes:
        await update.message.reply_text("YoReSpot से इमेज नहीं बन पाई, कृपया थोड़ी देर बाद कोशिश करें।")
        return

    image_stream = io.BytesIO(image_bytes)
    image_stream.name = "yorespot.jpg"
    await update.message.reply_photo(
        photo=image_stream,
        caption="यह रही आपकी इमेज (YoReSpot)।",
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "नमस्ते! मैं Machis हूँ।\n"
        "• AI चैटिंग (Gemini): सीधे मैसेज भेजें।\n"
        "• इमेज (YoReSpot): '/img cute puppy' या 'cute puppy image' लिखें।"
    )


async def img_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await update.message.reply_text("उपयोग: /img cute puppy dog")
        return

    try:
        await send_yorespot_image(update, context, prompt)
    except Exception as exc:
        await update.message.reply_text(f"इमेज भेजते समय त्रुटि आई: {str(exc)[:300]}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    try:
        if is_image_request(user_text):
            prompt = clean_image_prompt(user_text)
            await send_yorespot_image(update, context, prompt)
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
    token = (
        os.getenv("TELEGRAM_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or TELEGRAM_TOKEN
        or ""
    ).strip()
    if not token:
        raise RuntimeError("TELEGRAM_TOKEN missing in Railway Variables")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("img", img_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
