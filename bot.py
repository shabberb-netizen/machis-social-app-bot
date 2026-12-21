import os
import re
from google import genai
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bing_image_creator import generate_image_bytes, to_telegram_photo
try:
    from chat import CLEAN_PLAIN_TEXT_RULE, clean_telegram_text, generate_chat_reply
except Exception:
    CLEAN_PLAIN_TEXT_RULE = " Output plain text only. Never use **, ###, ---, or >."
    def clean_telegram_text(t): return (t or "").replace("**", "").replace("__", "").strip()
    def generate_chat_reply(client, model, prompt_text, mode, extra_rule=""): return "Chat module fallback active."

from chat import CLEAN_PLAIN_TEXT_RULE, clean_telegram_text, generate_chat_reply
from model import get_model_config
from prompt_code import expand_prompt_codes
from roleplay import generate_roleplay_reply, parse_vibe_command, reset_roleplay_history

TELEGRAM_TOKEN = (os.getenv("TELEGRAM_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()

cfg = get_model_config()
TEXT_MODEL = cfg["text_model"]
IMAGE_MODEL = cfg["image_model"]
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

user_states: dict[int, str] = {}
user_last_prompts: dict[int, str] = {}
user_last_photos: dict[int, bytes] = {}

SAME_COPY_RE = re.compile(r"\b(same\s*copy|100\s*%\s*copy|lock100|identical)\b", re.IGNORECASE)
SAME_COPY_RULE = (
    " CRITICAL LOCK: Keep subject identity, face, pose, outfit, lens, and lighting 100% identical."
)

MENU_KEYBOARD = InlineKeyboardMarkup(
    [
        [
            InlineKeyboardButton("Prompt", callback_data="mode_prompt"),
            InlineKeyboardButton("Chatting", callback_data="mode_chat"),
        ],
        [
            InlineKeyboardButton("Roleplay", callback_data="mode_roleplay"),
            InlineKeyboardButton("Image Editing", callback_data="mode_edit"),
        ],
    ]
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    uid = update.effective_user.id
    user_states.setdefault(uid, "chat")
    await update.message.reply_text("Select an option:", reply_markup=MENU_KEYBOARD)


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    uid = query.from_user.id
    data = query.data or ""
    mapping = {
        "mode_prompt": ("prompt_port", "Prompt mode active. Send prompt or A-Z codes."),
        "mode_chat": ("chat", "Chatting mode active. Ask anything."),
        "mode_roleplay": ("roleplay", "Roleplay mode active. Try vibe: mix | hot | deep | soft"),
        "mode_edit": ("image_edit", "Image Editing active. Send a photo + edit text (or /img <prompt>)."),
    }
    if data == "mode_roleplay":
        reset_roleplay_history(uid)

    state, text = mapping.get(data, ("chat", "Chatting mode active."))
    user_states[uid] = state
    await query.edit_message_text(text, reply_markup=MENU_KEYBOARD)


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.photo:
        return
    uid = update.effective_user.id
    tg_file = await update.message.photo[-1].get_file()
    photo_bytes = await tg_file.download_as_bytearray()
    user_last_photos[uid] = bytes(photo_bytes)

    caption = expand_prompt_codes((update.message.caption or "").strip())
    if not caption:
        user_states[uid] = "image_edit"
        await update.message.reply_text("Photo saved. Send edit instructions now.")
        return

    img_bytes, used = generate_image_bytes(
        client, IMAGE_MODEL, TEXT_MODEL, caption, reference_bytes=user_last_photos[uid]
    )
    if not img_bytes:
        await update.message.reply_text(f"Edit failed ({used}).")
        return
    await update.message.reply_photo(photo=to_telegram_photo(img_bytes), caption=f"Edited via {used}")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    uid = update.effective_user.id
    raw = update.message.text.strip()
    state = user_states.get(uid, "chat")
    expanded = expand_prompt_codes(raw)
    lock_rule = SAME_COPY_RULE if SAME_COPY_RE.search(expanded) else ""

    if state == "roleplay":
        vibe = parse_vibe_command(uid, raw)
        if vibe:
            await update.message.reply_text(f"Roleplay vibe set to: {vibe}", reply_markup=MENU_KEYBOARD)
            return
        if client is None:
            await update.message.reply_text("GEMINI_API_KEY missing.")
            return
        reply = generate_roleplay_reply(client, TEXT_MODEL, uid, expanded, extra_rule=lock_rule)
        await update.message.reply_text(clean_telegram_text(reply)[:4000])
        return

    if state == "image_edit":
        ref = user_last_photos.get(uid)
        img_bytes, used = generate_image_bytes(
            client, IMAGE_MODEL, TEXT_MODEL, expanded + lock_rule, reference_bytes=ref
        )
        if not img_bytes:
            await update.message.reply_text(f"Image output failed ({used}).")
            return
        await update.message.reply_photo(photo=to_telegram_photo(img_bytes), caption=f"Via {used}")
        return

    if client is None:
        await update.message.reply_text("GEMINI_API_KEY missing.")
        return

    reply = generate_chat_reply(client, TEXT_MODEL, expanded, state, extra_rule=lock_rule)
    if state == "prompt_port":
        user_last_prompts[uid] = reply
    await update.message.reply_text(reply[:4000])


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    print(f"Bot error: {context.error}")


def main() -> None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN missing")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.add_error_handler(error_handler)
    print("Bot running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
