import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import re

from google import genai
from google.genai import types
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    ReplyKeyboardRemove,
    Update,
)
from telegram.constants import ChatAction
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Environment variables
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
STABILITY_API_KEY = os.environ.get("STABILITY_API_KEY")

if not TELEGRAM_BOT_TOKEN or not STABILITY_API_KEY:
    raise ValueError(
        "Missing required environment variables: TELEGRAM_BOT_TOKEN and STABILITY_API_KEY"
    )

STABILITY_URL = (
    "https://api.stability.ai/v2beta/stable-image/generate/core"
)

OWNER_IDS = [6807954930, 2034005188, 7705404550]
STAR_PRICE = LabeledPrice("3 Stars", 3)

user_daily_count = defaultdict(int)
user_last_reset = defaultdict(datetime.now)
FREE_DAILY_IMAGES = 1
BLOCKED_WORDS = [
    "nsfw",
    "nudity",
    "violence",
    "gore",
    "blood",
    "hate",
    "harass",
    "abuse",
    "illegal",
    "danger",
    "weapon",
    "bomb",
]


def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


def check_quota(user_id: int) -> tuple[bool, str]:
    if is_owner(user_id):
        return True, "unlimited"

    now = datetime.now()
    if (now - user_last_reset[user_id]).days >= 1:
        user_daily_count[user_id] = 0
        user_last_reset[user_id] = now

    count = user_daily_count[user_id]
    if count < FREE_DAILY_IMAGES:
        user_daily_count[user_id] += 1
        return True, f"{FREE_DAILY_IMAGES - count - 1} free image(s) left"
    else:
        return False, "Daily limit reached. Pay 3 Stars for more."
async def generate_and_send_image(
    update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str
):
    try:
        user = update.effective_user
        if not user:
            return

        authorized, message = check_quota(user.id)
        if not authorized:
            await update.message.reply_text(message)
            return

        for word in BLOCKED_WORDS:
            if word in prompt.lower():
                await update.message.reply_text(
                    "Prompt contains restricted content. Automatic refund initiated."
                )
                return

        await context.bot.send_chat_action(
            chat_id=user.id, action=ChatAction.UPLOAD_PHOTO
        )

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: generate_stability_image(prompt, STABILITY_API_KEY),
        )

        if response:
            await update.message.reply_photo(photo=response)
        else:
            await update.message.reply_text(
                "Failed to generate image. Please try again later."
            )
    except Exception as e:
        logger.error(f"Error in generate_and_send_image: {e}")
        await update.message.reply_text("An error occurred.")
def generate_stability_image(prompt: str, api_key: str) -> None | io.BytesIO:
    headers = {
        "authorization": f"Bearer {api_key}",
        "accept": "image/*",
    }
    files = {
        "prompt": (None, prompt),
        "output_format": (None, "png"),
    }
    response = requests.post(f"{STABILITY_URL}/generate/core", headers=headers, files=files)
    if response.status_code == 200:
        return io.BytesIO(response.content)
    return None

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and update.message.text:
        await generate_and_send_image(update, context, update.message.text)

def main() -> None:
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot started...")
    application.run_polling()

if __name__ == "__main__":
    main()
