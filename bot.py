import os
import logging
from typing import Dict, Any
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
ApplicationBuilder,
CallbackQueryHandler,
CommandHandler,
ContextTypes,
MessageHandler,
filters,
)
try:
    import roleplay
except ImportError:
    roleplay = None
except ImportError:
roleplay = None
logging.basicConfig(
format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
level=logging.INFO,
)
logger = logging.getLogger(__name__)
# In-memory state stores
USER_SESSIONS: Dict[int, Dict[str, Any]] = {}
GUILDS: Dict[str, Dict[str, Any]] = {}
USER_GUILD: Dict[int, str] = {}
def get_session(user_id: int) -> Dict[str, Any]:
if user_id not in USER_SESSIONS:
USER_SESSIONS[user_id] = {
"character": roleplay.DEFAULT_CHARACTER if roleplay else "companion",
"tone": "bold",
"custom_name": "",
"lang": "auto",
"history": [],
}
return USER_SESSIONS[user_id] async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Send a welcome message when /start is issued."""
user = update.effective_user
if not update.message or not user:
return
get_session(user.id)
await update.message.reply_html(
f"Hi {user.mention_html()}! Welcome to the bot.\n\n"
"Available features:\n"
"- /roleplay — Choose a roleplay character\n"
"- /tone <deep|romantic|care|flirty|bold> — Set reply tone\n"
"- /name <custom_name> — Set character name\n"
"- /lang <auto|hinglish|english|hindi|telugu> — Set language\n"
"- /reset — Clear chat history\n"
"- /guild — Guild commands overview\n"
"- Send any text or sticker to chat!"
)
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show available commands."""
if not update.message:
return
await update.message.reply_text(
"Commands:\n"
"/start - Start the bot\n"
"/help - Show this help menu\n"
"/roleplay - Pick a roleplay character\n"
"/role <key> - Switch character directly\n"
"/tone <preset> - Set tone (deep, romantic, care, flirty, bold)\n"
"/name <name> - Set custom persona name\n"
"/lang <lang> - Set language (auto, hinglish, english, hindi, telugu)\n"
"/reset - Reset conversation history\n"
"/guild - Guild menu\n"
"/guild_create <name> - Create a guild\n"
"/guild_join <name> - Join an existing guild\n"
"/guild_info - View your current guild\n"
"/guild_leave - Leave your current guild"
)
# ---------------- ROLEPLAY COMMANDS ---------------- # async def roleplay_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show inline keyboard to select a roleplay character."""
if not update.message:
return
if not roleplay:
await update.message.reply_text("Roleplay module (roleplay.py) is not loaded.")
return
characters = roleplay.list_characters()
keyboard = []
row = []
for key, label in characters:
row.append(InlineKeyboardButton(label, callback_data=f"role:{key}"))
if len(row) == 2:
keyboard.append(row)
row = []
if row:
keyboard.append(row)
await update.message.reply_text(
"Choose a Roleplay character:",
reply_markup=InlineKeyboardMarkup(keyboard),
)
async def role_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle inline button selection for roleplay character."""
query = update.callback_query
if not query or not query.data:
return
await query.answer()
if query.data.startswith("role:") and roleplay:
selected = query.data.split(":", 1)[1]
key = roleplay.resolve_character_key(selected)
cfg = roleplay.get_character_config(key)
session = get_session(query.from_user.id)
session["character"] = key
session["history"] = []
await query.edit_message_text(
f"Roleplay character set to: {cfg['label']} ({cfg['style']}).\n"
"Send a message or sticker to begin!"
) async def set_role(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay character by command argument."""
if not update.message or not update.effective_user:
return
if not roleplay:
await update.message.reply_text("Roleplay module (roleplay.py) is not loaded.")
return
if not context.args:
await roleplay_menu(update, context)
return
key = roleplay.resolve_character_key(" ".join(context.args))
cfg = roleplay.get_character_config(key)
session = get_session(update.effective_user.id)
session["character"] = key
session["history"] = []
await update.message.reply_text(f"Character switched to: {cfg['label']}")
async def set_tone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay tone preset."""
if not update.message or not update.effective_user:
return
if not context.args:
presets = ", ".join(roleplay.TONE_PRESETS.keys()) if roleplay and hasattr(roleplay, "TONE_PRESETS") else "deep, romantic, care, flirty, bold"
await update.message.reply_text(f"Usage: /tone <{presets}>")
return
tone = context.args[0].strip().lower()
session = get_session(update.effective_user.id)
session["tone"] = tone
await update.message.reply_text(f"Tone set to: {tone}")
async def set_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set custom persona name."""
if not update.message or not update.effective_user:
return
raw_name = " ".join(context.args).strip() if context.args else ""
cleaned = roleplay.sanitize_custom_name(raw_name) if roleplay else raw_name[:32]
session = get_session(update.effective_user.id)
session["custom_name"] = cleaned
await update.message.reply_text(
f"Custom name set to: {cleaned or 'default'}" )
async def set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set preferred reply language."""
if not update.message or not update.effective_user:
return
if not context.args:
await update.message.reply_text("Usage: /lang <auto|hinglish|english|hindi|telugu|tamil|kannada|malayalam>")
return
lang = context.args[0].strip().lower()
session = get_session(update.effective_user.id)
session["lang"] = lang
await update.message.reply_text(f"Language preference set to: {lang}")
async def reset_session(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Clear conversation history."""
if not update.message or not update.effective_user:
return
session = get_session(update.effective_user.id)
session["history"] = []
await update.message.reply_text("Chat history cleared.")
# ---------------- GUILD COMMANDS ---------------- #
async def guild_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Display guild commands."""
if not update.message:
return
await update.message.reply_text(
"Guild Commands:\n"
"/guild_create <name> - Create a new guild\n"
"/guild_join <name> - Join an existing guild\n"
"/guild_info - View your current guild details\n"
"/guild_leave - Leave your current guild"
)
async def guild_create(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Create a new guild."""
if not update.message or not update.effective_user: return
if not context.args:
await update.message.reply_text("Usage: /guild_create <guild_name>")
return
guild_name = " ".join(context.args).strip()[:40]
key = guild_name.lower()
user_id = update.effective_user.id
if key in GUILDS:
await update.message.reply_text(f"Guild '{guild_name}' already exists.")
return
GUILDS[key] = {
"name": guild_name,
"leader": user_id,
"members": {user_id},
}
USER_GUILD[user_id] = key
await update.message.reply_text(f"Guild '{guild_name}' created! You are the leader.")
async def guild_join(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Join an existing guild."""
if not update.message or not update.effective_user:
return
if not context.args:
await update.message.reply_text("Usage: /guild_join <guild_name>")
return
guild_name = " ".join(context.args).strip()
key = guild_name.lower()
user_id = update.effective_user.id
if key not in GUILDS:
await update.message.reply_text(f"Guild '{guild_name}' not found.")
return
old_guild = USER_GUILD.get(user_id)
if old_guild and old_guild in GUILDS:
GUILDS[old_guild]["members"].discard(user_id)
GUILDS[key]["members"].add(user_id)
USER_GUILD[user_id] = key
await update.message.reply_text(f"You joined guild '{GUILDS[key]['name']}'!") async def guild_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show details about the user's current guild."""
if not update.message or not update.effective_user:
return
user_id = update.effective_user.id
key = USER_GUILD.get(user_id)
if not key or key not in GUILDS:
await update.message.reply_text("You are not in a guild. Use /guild_create or /guild_join.")
return
guild = GUILDS[key]
role = "Leader" if guild["leader"] == user_id else "Member"
await update.message.reply_text(
f"Guild: {guild['name']}\n"
f"Your Role: {role}\n"
f"Members: {len(guild['members'])}"
)
async def guild_leave(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Leave the current guild."""
if not update.message or not update.effective_user:
return
user_id = update.effective_user.id
key = USER_GUILD.pop(user_id, None)
if not key or key not in GUILDS:
await update.message.reply_text("You are not currently in a guild.")
return
guild = GUILDS[key]
guild["members"].discard(user_id)
if not guild["members"]:
del GUILDS[key]
await update.message.reply_text(f"You left guild '{guild['name']}'.")
# ---------------- MESSAGE & STICKER HANDLERS ---------------- #
async def process_user_input(update: Update, user_text: str) -> None:
"""Process text or sticker-derived input with roleplay prompt building."""
message = update.message
user = update.effective_user
if not message or not user:
return session = get_session(user.id)
history = session["history"]
if roleplay:
prompt, system_inst = roleplay.build_roleplay_prompt(
user_text=user_text,
history=history,
tone=session["tone"],
preferred_lang=session["lang"],
character_key=session["character"],
custom_name=session["custom_name"] or None,
)
cfg = roleplay.get_character_config(session["character"])
raw_reply = f"[{cfg['label']}] Got your message: {user_text}"
reply = roleplay.clean_roleplay_reply(
raw_reply,
custom_name=session["custom_name"] or None,
)
logger.debug("System instruction built (%d chars), prompt (%d chars)", len(system_inst),
len(prompt))
else:
reply = f"You said: {user_text}"
history.append(f"User: {user_text}")
history.append(f"Assistant: {reply}")
if len(history) > 20:
session["history"] = history[-20:]
await message.reply_text(reply)
async def handle_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle incoming Telegram stickers with proper indentation."""
message = update.message
if not message:
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
logger.info("Received sticker: %s (file_id=%s)", user_text, message.sticker.file_id)
await process_user_input(update, user_text)
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None: """Handle standard text messages and stickers routed here."""
message = update.message
if not message:
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
elif message.text:
user_text = message.text.strip()
else:
return
logger.info("Received message from %s: %s", update.effective_user.id if
update.effective_user else "unknown", user_text)
await process_user_input(update, user_text)
def main() -> None:
"""Start the Telegram bot."""
token = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
application = ApplicationBuilder().token(token).build()
# Core commands
application.add_handler(CommandHandler("start", start))
application.add_handler(CommandHandler("help", help_command))
# Roleplay commands
application.add_handler(CommandHandler("roleplay", roleplay_menu))
application.add_handler(CommandHandler("role", set_role))
application.add_handler(CommandHandler("tone", set_tone))
application.add_handler(CommandHandler("name", set_name))
application.add_handler(CommandHandler("lang", set_lang))
application.add_handler(CommandHandler("reset", reset_session))
application.add_handler(CallbackQueryHandler(role_callback, pattern=r"^role:"))
# Guild commands
application.add_handler(CommandHandler("guild", guild_menu))
application.add_handler(CommandHandler("guild_create", guild_create))
application.add_handler(CommandHandler("guild_join", guild_join))
application.add_handler(CommandHandler("guild_info", guild_info))
application.add_handler(CommandHandler("guild_leave", guild_leave))
# Message & sticker handlers
application.add_handler(MessageHandler(filters.Sticker.ALL, handle_sticker)) application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
handle_message))
logger.info("Bot started with Roleplay, Guild commands, and Sticker handling.")
application.run_polling()
if __name__ == "__main__":
main()
