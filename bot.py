import os
import logging
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes
MessageHandler, filters
# Enable logging
logging.basicConfig(
format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
level=logging.INFO
)
logger = logging.getLogger(__name__)
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a message when the command /start is issued."""
    await update.message.reply_text("Hello!")
user = update.effective_user
await update.message.reply_html(
f"Hi {user.mention_html()}! Send me a message or a sticker and I will handle it properly.",
)
async def handle_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle incoming Telegram stickers properly with correct handling."""
    await update.message.reply_sticker(update.message.sticker.file_id)
sticker = update.message.sticker
if sticker:
emoji = sticker.emoji or "🎨"
file_id = sticker.file_id
logger.info(f"Received sticker with emoji: {emoji}, file_id:
{file_id}")
await update.message.reply_text(
f"Received your sticker! {emoji} (File ID: {file_id})"
