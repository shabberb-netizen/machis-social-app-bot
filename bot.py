import os
import io
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.getemai("9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

TEXT_MODEL = "gemini-2.5-flash"
IMAGE_MODEL = "imagen-3.0-generate-002"

IMAGE_KEYWORDS = [
    "image", "img", "photo", "pic", "picture", "draw", "generate",
    "create", "make", "poster", "logo", "wallpaper", "illustration",
    "इमेज", "फोटो", "तस्वीर", "चित्र", "बनाओ", "बनाएं", "पोस्टर", "लोगो"
]

if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
    raise ValueError("TELEGRAM_TOKEN और GEMINI_API_KEY सेट करना ज़रूरी है!")

client = genai.Client(api_key=GEMINI_API_KEY)


def is_image_request(text: str) -> bool:
    lowered = text.lower().strip()
    return any(word in lowered for word in IMAGE_KEYWORDS)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        if is_image_request(user_text):
            response = client.models.generate_images(
                model=IMAGE_MODEL,
                prompt=user_text,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    output_mime_type="image/jpeg",
                ),
            )

            generated = response.generated_images if response and response.generated_images else []
            if not generated or not generated[0].image or not generated[0].image.image_bytes:
                await update.message.reply_text("माफ़ कीजिए, अभी इमेज नहीं बन पाई। कृपया दोबारा कोशिश करें।")
                return

            image_stream = io.BytesIO(generated[0].image.image_bytes)
            image_stream.name = "generated.jpg"
            await update.message.reply_photo(photo=image_stream, caption="यह रही आपकी इमेज।")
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
