import os
import io
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
from google import genai
from google.genai import types

TELEGRAM_TOKEN = "9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

import requests, time

API_KEY = "ysp_your_key_here"
HEADERS = {"Authorization": f"Bearer {API_KEY}"}
r = requests.post(
    "https://yorespot.com/api/v2/run/qwen_edit",
    headers=HEADERS,
    files={"image": open("input.jpg", "rb")},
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
            timeout=30,
        )
        resp.raise_for_status()
        if "image/" in resp.headers.get("Content-Type", "").lower():
            return resp.content
        data = resp.json()
        image_url = data.get("image_url") or data.get("url")
        if image_url:
            img_resp = requests.get(image_url, timeout=30)
            img_resp.raise_for_status()
            return img_resp.content
    except Exception as exc:
        print(f"YoReSpot fallback failed: {exc}")
    return None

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
else:
    print("Failed:", s.get("error"))
YORESPOT_API_KEY = os.getenv("YORESPOT_API_KEY", "").strip()
YORESPOT_API_URL = os.getenv("YORESPOT_API_URL", "").strip()

TEXT_MODEL = "gemini-3.5-flash-lite"
IMAGE_MODEL = "imagen-3.0-generate-002"

IMAGE_KEYWORDS = [
    "image", "img", "photo", "pic", "picture", "draw", "generate",
    "create", "make", "poster", "logo", "wallpaper", "illustration",
    "इमेज", "फोटो", "तस्वीर", "चित्र", "बनाओ", "बनाएं", "पोस्टर", "लोगो"
]

if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
    raise ValueError("TELEGRAM_TOKEN और GEMINI_API_KEY सेट करना ज़रूरी है!")
    
client = genai.Client(api_key=GEMINI_API_KEY)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    user_text = update.message.text.strip()
    if not user_text:
        return

    system_prompt = (
        "You are Machis, a funny and sarcastic assistant. "
        "Your goal is to chat with users and ask how you can help them. "
        "If a user shares any unwanted links, ignore them, block them, "
        "or aggressively mock and reject the links."
    )

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=user_text,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt
        )
    )
    await update.message.reply_text(response.text)

if __name__ == '__main__':
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(MessageHandler(None, handle_message))
    application.run_polling()
    
def is_image_request(text: str) -> bool:
    lowered = text.lower().strip()
    return any(word in lowered for word in IMAGE_KEYWORDS)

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
            timeout=30,
        )
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "").lower()
        if "image/" in content_type:
            return resp.content

        data = resp.json()
        image_url = data.get("image_url") or data.get("url")
        if image_url:
            img_resp = requests.get(image_url, timeout=30)
            img_resp.raise_for_status()
            return img_resp.content
    except Exception as exc:
        print(f"YoReSpot fallback failed: {exc}")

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


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        if is_image_request(user_text):
            image_bytes = try_yorespot_image(user_text)
            source_label = "YoReSpot"

            if not image_bytes:
                source_label = "Gemini"
                response = client.models.generate_content(
                    model=IMAGE_MODEL,
                    contents=user_text,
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
            await update.message.reply_photo(photo=image_stream, caption=f"यह रही आपकी इमेज ({source_label})।")
        else:
            response = client.models.generate_content(
                model=TEXT_MODEL,
                contents=user_text,
            )

            reply_text = (response.text or "").strip()
            if not reply_text:
                reply_text = "कोई जवाब नहीं मिल पाया, कृपया दोबारा पूछें।"

            await update.message.reply_text(reply_text)

    except Exception as exc:
        err_msg = str(exc)
        if "503" in err_msg or "UNAVAILABLE" in err_msg.upper():
            await update.message.reply_text("सर्वर अभी व्यस्त है (UNAVAILABLE)। थोड़ी देर बाद फिर कोशिश करें।")
        else:
            await update.message.reply_text(f"एक त्रुटि आई: {err_msg[:300]}")


def main() -> None:
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Hello! I am your bot. How can I help you today?")
 
@dp.message()
async def cmd_start(message: types.Message):
     if not message.text:
         return
     try:
      response = client.models.generate_content (
          model="gemini-3.5-flash-lite",
          contents=message.text,
      )
      await message.answer(response.text or "No response generated.") 
     except Exception as e:
       await message.answer(f"Sorry, an error occurred:{e}")

async def main():
 await dp.start_polling(bot)

if __name__== "__main__":
  asyncio.run(main())
