import os
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.getenv("9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

YORESPOT_API_KEY = os.getenv("YORESPOT_API_KEY", "").strip()
YORESPOT_API_URL = os.getenv("YORESPOT_API_URL", "").strip()

TEXT_MODEL = "gemini-3.5-flash-lite"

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
