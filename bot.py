import os
from io import BytesIO
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from google import genai
from google.genai import types

# Environment variables से टोकन और API Key लें
TELEGRAM_TOKEN = os.environ.get("9266176312:AAFtObMTyUL5VYLIvpOrlabP3IKL38vSaX4") 
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

# Google GenAI क्लाइंट इनिशियलाइज़ करें
client = genai.Client(api_key=GEMINI_API_KEY)

# इमेज रिक्वेस्ट पहचानने वाले कीवर्ड्स
IMAGE_KEYWORDS = [
    "image", "photo", "picture", "pic", "draw", "generate", 
    "create", "creat", "sketch", "wallpaper", "logo", "तस्वीर", "फोटो", "इमेज"
]

def is_image_request(text: str) -> bool:
    text_lower = text.lower()
    return any(word in text_lower for word in IMAGE_KEYWORDS)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Hello! How can I help you today? आप मुझसे सीधे बात कर सकते हैं या कोई इमेज बनाने को कह सकते हैं।")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    if not user_text:
        return

    # 1. चेक करें कि क्या यूज़र इमेज बनवाना चाहता है
    if is_image_request(user_text):
        wait_msg = await update.message.reply_text("🎨 इमेज बना रहा हूँ, कृपया थोड़ा इंतज़ार करें...")
        try:
            result = client.models.generate_images(
                model='imagen-3.0-generate-002',
                prompt=user_text,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    output_mime_type="image/jpeg",
                    aspect_ratio="1:1"
                )
            )

            # इमेज बाइट्स निकालें और Telegram पर भेजें
            for generated_image in result.generated_images:
                image_bytes = BytesIO(generated_image.image.image_bytes)
                image_bytes.name = "generated_image.jpg"
                await update.message.reply_photo(photo=image_bytes)

            await wait_msg.delete()

        except Exception as e:
            print(f"Image Generation Error: {e}")
            await wait_msg.edit_text(
                "⚠️ अभी इमेज जनरेट नहीं हो पा रही है (API Unavailable या Quota Limit)। कृपया थोड़ी देर बाद फिर कोशिश करें।"
            )

    # 2. सामान्य टेक्स्ट चैट के लिए Gemini का उपयोग करें
    else:
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=user_text
            )
            await update.message.reply_text(response.text)
        except Exception as e:
            print(f"Text Generation Error: {e}")
            await update.message.reply_text("⚠️ अभी जवाब देने में समस्या आ रही है, कृपया कुछ देर बाद प्रयास करें।")

def main():
    if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
        raise ValueError("TELEGRAM_TOKEN और GEMINI_API_KEY सेट करना ज़रूरी है!")

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
