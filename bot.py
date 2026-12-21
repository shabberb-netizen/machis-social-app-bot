import io
import os
import re
import requests
from google import genai
from google.genai import types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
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

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# User state dictionaries for roleplay &amp; prompt port
user_states = {}  # user_id -&gt; state string ("roleplay", "image_creator", "prompt_port")

# Keywords that route image generation to YoReSpot (big / swappy pictures)
YORESPOT_ROUTE_PATTERN = re.compile(
    r"\b(swap|swappy|faceswap|face[-\s]?swap|big|large|huge|upscale|hd|4k|high[-\s]?res(?:olution)?|poster|banner|wallpaper|widescreen|panorama|panoramic)\b",
    re.IGNORECASE,
)


def is_yorespot_prompt(prompt: str) -&gt; bool:
    """Return True if the image prompt should route to YoReSpot (big/swappy pictures)."""
    return bool(YORESPOT_ROUTE_PATTERN.search(prompt))


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -&gt; None:
    if not update.message:
        return

    keyboard = [
        [InlineKeyboardButton("🎭 Roleplay", callback_data="menu_roleplay")],
        [InlineKeyboardButton("🎨 Image Creator", callback_data="menu_image")],
        [InlineKeyboardButton("📦 Prompt Port", callback_data="menu_prompt_port")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        "Welcome! Please select an option from the menu below:",
        reply_markup=reply_markup,
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -&gt; None:
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    data = query.data
    if data == "menu_roleplay":
        user_states[user_id] = "roleplay"
        await query.edit_message_text(
            "🎭 **Roleplay Mode Activated**\n\n"
            "Send me a character or scenario description, and let's begin our roleplay session!"
        )
    elif data == "menu_image":
        user_states[user_id] = "image_creator"
        await query.edit_message_text(
            "🎨 **Image Creator Activated**\n\n"
            "Send me a prompt or description of the image you want to create "
            "(normal images use Gemini; big/swappy pictures route to YoReSpot)."
        )
    elif data == "menu_prompt_port":
        user_states[user_id] = "prompt_port"
        await query.edit_message_text(
            "📦 **Prompt Port Activated**\n\n"
            "Send your prompt or code snippet to port, optimize, or format it."
        )


async def img_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -&gt; None:
    if not update.message:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await update.message.reply_text("Usage: /img &lt;prompt&gt;")
        return
    await send_generated_image(update, context, prompt)


def generate_yorespot_image(prompt: str) -&gt; bytes | None:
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


def generate_gemini_image(prompt: str) -&gt; bytes | None:
    if client is None:
        return None
    try:
        result = client.models.generate_images(
            model=IMAGE_MODEL,
            prompt=prompt,
            config=types.GenerateImagesConfig(number_of_images=1),
        )
        if result.generated_images:
            return result.generated_images[0].image.image_bytes
    except Exception as exc:
        print(f"Gemini image error: {exc}")
    return None


def route_image_generation(prompt: str) -&gt; tuple[bytes | None, str]:
    """Route image generation to YoReSpot (big/swappy) or Gemini (normal)."""
    if is_yorespot_prompt(prompt):
        return generate_yorespot_image(prompt), "YoReSpot"
    return generate_gemini_image(prompt), "Gemini"


async def send_generated_image(
    update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str
) -&gt; None:
    use_yorespot = is_yorespot_prompt(prompt)
    if use_yorespot and (not YORESPOT_API_KEY or not YORESPOT_API_URL):
        await update.message.reply_text("YORESPOT_API_KEY or YORESPOT_API_URL is not set.")
        return
    if not use_yorespot and client is None:
        await update.message.reply_text("GEMINI_API_KEY is not set.")
        return

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="upload_photo"
    )
    image_bytes, provider = route_image_generation(prompt)

    if not image_bytes:
        await update.message.reply_text(
            f"Failed to generate image via {provider}. Please try again later."
        )
        return

    image_stream = io.BytesIO(image_bytes)
    image_stream.name = "image.jpg"
    await update.message.reply_photo(
        photo=image_stream,
        caption=f"Here is your generated image (via {provider}).",
    )


async def handle_chat_gemini(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_text: str, state: str
) -&gt; None:
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY is not set.")
        return

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="typing"
    )

    if state == "roleplay":
        system_instruction = (
            "You are an engaging roleplay partner. Stay in character and respond "
            "creatively to the user's scenarios."
        )
    elif state == "prompt_port":
        system_instruction = (
            "You are a prompt engineering and porting assistant. Help the user "
            "format, optimize, and port prompts across platforms."
        )
    else:
        system_instruction = "You are a helpful assistant."

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=user_text,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
        ),
    )
    reply_text = (response.text or "").strip() or "No response generated."
    await update.message.reply_text(reply_text)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -&gt; None:
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    user_id = update.effective_user.id
    current_state = user_states.get(user_id, "roleplay")

    try:
        # Main flow routing:
        # 1. Image Creator mode -&gt; route to YoReSpot (big/swappy) or Gemini (normal)
        if current_state == "image_creator":
            await send_generated_image(update, context, user_text)
            return

        # 2. Chatting modes (roleplay, prompt_port, default) -&gt; Google Gemini
        await handle_chat_gemini(update, context, user_text, current_state)
    except Exception as exc:
        await update.message.reply_text(f"An error occurred: {str(exc)[:300]}")


def main() -&gt; None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN missing")

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("img", img_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT &amp; ~filters.COMMAND, handle_message))

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

