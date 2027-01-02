import os
import logging
import re
from typing import Dict, Any, List, Tuple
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
logging.basicConfig(
format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
level=logging.INFO,
)
logger = logging.getLogger(__name__)
# ---------------- ROLE DEFINITIONS ---------------- #
ROLE_CATEGORIES: Dict[str, List[Tuple[str, str]]] = {
"male": [
("wife", "Wife"),
("girlfriend", "Girlfriend"),
("call_girl", "Call Girl"),
("aunty", "Aunty"),
("bhabi", "Bhabi"),
],
"female": [
("sasur_ji", "Sasur Ji"),
("uncle", "Uncle"),
("boyfriend", "Boyfriend"),
("call_boy", "Call Boy"),
],
} ROLE_LABELS: Dict[str, str] = {
key: label
for items in ROLE_CATEGORIES.values()
for key, label in items
}
ROLE_STYLES: Dict[str, str] = {
"wife": "Warm, loving, attentive wife persona",
"girlfriend": "Affectionate, playful, romantic girlfriend persona",
"call_girl": "Bold, confident, flirty adult companion persona",
"aunty": "Caring, mature, expressive aunty persona",
"bhabi": "Friendly, warm, teasing bhabi persona",
"sasur_ji": "Respectful, traditional, authoritative sasur ji persona",
"uncle": "Friendly, experienced, protective uncle persona",
"boyfriend": "Charming, supportive, romantic boyfriend persona",
"call_boy": "Confident, bold, flirty male companion persona",
}
DEFAULT_ROLE = "wife"
# ---------------- IN-MEMORY STATE STORES ---------------- #
USER_SESSIONS: Dict[int, Dict[str, Any]] = {}
GUILDS: Dict[str, Dict[str, Any]] = {}
USER_GUILD: Dict[int, str] = {}
LINK_STRIKES: Dict[Tuple[int, int], int] = {}
MAX_LINK_WARNINGS = 2
LINK_RE = re.compile(
r"(?i)(?:https?://|www\.|t\.me/|bit\.ly/|discord\.gg/)\S+|"
r"\b[a-z0-9-]+\.(?:com|net|org|io|co|in|info|xyz|me|gg|ly|app|site|online)\b"
)
def contains_link(message) -> bool:
"""Return True if a Telegram message contains a URL or link entity."""
text = message.text or message.caption or ""
if LINK_RE.search(text):
return True
entities = (message.entities or ()) + (message.caption_entities or ())
return any(getattr(ent, "type", None) in ("url", "text_link") for ent in entities)
async def handle_link_violation(update: Update, context: ContextTypes.DEFAULT_TYPE) ->
bool:
"""Detect unwanted links in group messages, issue up to 2 warnings, and ban on strike 3.""" message = update.message
chat = update.effective_chat
user = update.effective_user
if not message or not chat or not user:
return False
if chat.type not in ("group", "supergroup"):
return False
if not contains_link(message):
return False
try:
member = await chat.get_member(user.id)
if member.status in ("administrator", "creator"):
return False
except Exception as exc:
logger.warning("Could not verify member status in %s for %s: %s", chat.id, user.id, exc)
try:
await message.delete()
except Exception as exc:
logger.warning("Could not delete message with link from %s in %s: %s", user.id, chat.id,
exc)
key = (chat.id, user.id)
strikes = LINK_STRIKES.get(key, 0) + 1
LINK_STRIKES[key] = strikes
if strikes <= MAX_LINK_WARNINGS:
await context.bot.send_message(
chat_id=chat.id,
text=(
f"⚠️ {user.mention_html()}, links are not allowed in this group! "
f"Warning {strikes}/{MAX_LINK_WARNINGS}. "
"A third violation will result in a ban."
),
parse_mode="HTML",
)
else:
try:
await context.bot.ban_chat_member(chat_id=chat.id, user_id=user.id)
LINK_STRIKES.pop(key, None)
await context.bot.send_message(
chat_id=chat.id,
text=( f"🚫 {user.mention_html()} has been banned for repeatedly sharing "
"unwanted links (3rd strike)."
),
parse_mode="HTML",
)
except Exception as exc:
logger.error("Failed to ban user %s in chat %s: %s", user.id, chat.id, exc)
await context.bot.send_message(
chat_id=chat.id,
text=(
f"⚠️ {user.mention_html()} reached strike {strikes} for sharing links, "
"but I could not ban them (missing admin permissions)."
),
parse_mode="HTML",
)
return True
def resolve_role_key(raw: str) -> str:
"""Resolve a user-provided role name or key into a canonical role key."""
cleaned = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
if cleaned in ROLE_LABELS:
return cleaned
for key, label in ROLE_LABELS.items():
if cleaned == label.lower().replace(" ", "_"):
return key
if roleplay and hasattr(roleplay, "resolve_character_key"):
return roleplay.resolve_character_key(raw)
return DEFAULT_ROLE
def get_role_config(role_key: str) -> Dict[str, str]:
"""Return label and style description for a role key."""
if role_key in ROLE_LABELS:
return {
"key": role_key,
"label": ROLE_LABELS[role_key],
"style": ROLE_STYLES.get(role_key, "Expressive roleplay companion"),
}
if roleplay and hasattr(roleplay, "get_character_config"):
return roleplay.get_character_config(role_key)
return {
"key": DEFAULT_ROLE,
"label": ROLE_LABELS[DEFAULT_ROLE],
"style": ROLE_STYLES[DEFAULT_ROLE], }
def get_session(user_id: int) -> Dict[str, Any]:
if user_id not in USER_SESSIONS:
default_char = roleplay.DEFAULT_CHARACTER if roleplay and hasattr(roleplay,
"DEFAULT_CHARACTER") else DEFAULT_ROLE
USER_SESSIONS[user_id] = {
"character": default_char,
"category": "male",
"tone": "bold",
"custom_name": "",
"lang": "auto",
"history": [],
}
return USER_SESSIONS[user_id]
def build_image_or_text_prompt(source_text: str, is_image: bool = False) -> str:
"""Generate a detailed image-generation prompt from text or image caption/metadata."""
cleaned = source_text.strip() or "cinematic portrait scene"
kind = "Image-to-Prompt" if is_image else "Text-to-Prompt"
return (
f"[{kind}]\n"
f"Subject: {cleaned}\n"
"Style: ultra-detailed photorealistic, natural lighting, sharp focus, balanced composition,
8k\n"
"Camera: 50mm lens, shallow depth of field, soft bokeh background\n"
"Negative Prompt: blurry, low quality, distorted anatomy, watermark, text overlay"
)
# ---------------- CORE COMMANDS ---------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Send a welcome message when /start is issued."""
user = update.effective_user
if not update.message or not user:
return
get_session(user.id)
await update.message.reply_html(
f"Hi {user.mention_html()}! Welcome to the bot.\n\n"
"Available features:\n"
"- /roleplay — Choose Male or Female category & roleplay character\n"
"- /tone <deep|romantic|care|flirty|bold> — Set reply tone\n"
"- /name <custom_name> — Set character name\n"
"- /lang <auto|hinglish|english|hindi|telugu> — Set language\n" "- /prompt <description> — Generate a detailed prompt from text (or send an image)\n"
"- /reset — Clear chat history\n"
"- /guild — Guild commands overview\n"
"- Send any text, image, or sticker to chat!"
)
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show available commands."""
if not update.message:
return
await update.message.reply_text(
"Commands:\n"
"/start - Start the bot\n"
"/help - Show this help menu\n"
"/roleplay - Pick a category (Male/Female) and roleplay character\n"
"/role <key> - Switch character directly\n"
"/tone <preset> - Set tone (deep, romantic, care, flirty, bold)\n"
"/name <name> - Set custom persona name\n"
"/lang <lang> - Set language (auto, hinglish, english, hindi, telugu)\n"
"/prompt <text> - Generate an AI prompt from text (or send a photo)\n"
"/reset - Reset conversation history\n"
"/guild - Guild menu\n"
"/guild_create <name> - Create a guild\n"
"/guild_join <name> - Join an existing guild\n"
"/guild_info - View your current guild\n"
"/guild_leave - Leave your current guild"
)
# ---------------- ROLEPLAY COMMANDS ---------------- #
async def roleplay_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show inline keyboard to select Male or Female roleplay category."""
if not update.message:
return
keyboard = [
[InlineKeyboardButton("Male Category (Wife, Girlfriend, Call Girl, Aunty, Bhabi)",
callback_data="cat:male")],
[InlineKeyboardButton("Female Category (Sasur Ji, Uncle, Boyfriend, Call Boy)",
callback_data="cat:female")],
]
await update.message.reply_text(
"Choose a Roleplay category:",
reply_markup=InlineKeyboardMarkup(keyboard),
) async def role_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle inline button selection for category and roleplay character."""
query = update.callback_query
if not query or not query.data:
return
await query.answer()
if query.data.startswith("cat:"):
category = query.data.split(":", 1)[1]
roles = ROLE_CATEGORIES.get(category, ROLE_CATEGORIES["male"])
session = get_session(query.from_user.id)
session["category"] = category
keyboard = []
row = []
for key, label in roles:
row.append(InlineKeyboardButton(label, callback_data=f"role:{key}"))
if len(row) == 2:
keyboard.append(row)
row = []
if row:
keyboard.append(row)
keyboard.append([InlineKeyboardButton("⬅️ Back to Categories",
callback_data="cat_menu")])
cat_title = "Male" if category == "male" else "Female"
await query.edit_message_text(
f"Choose a role in the {cat_title} category:",
reply_markup=InlineKeyboardMarkup(keyboard),
)
return
if query.data == "cat_menu":
keyboard = [
[InlineKeyboardButton("Male Category (Wife, Girlfriend, Call Girl, Aunty, Bhabi)",
callback_data="cat:male")],
[InlineKeyboardButton("Female Category (Sasur Ji, Uncle, Boyfriend, Call Boy)",
callback_data="cat:female")],
]
await query.edit_message_text(
"Choose a Roleplay category:",
reply_markup=InlineKeyboardMarkup(keyboard),
) return
if query.data.startswith("role:"):
selected = query.data.split(":", 1)[1]
key = resolve_role_key(selected)
cfg = get_role_config(key)
session = get_session(query.from_user.id)
session["character"] = key
session["history"] = []
await query.edit_message_text(
f"Roleplay character set to: {cfg['label']} ({cfg['style']}).\n"
"Send a message or sticker to begin!"
)
async def set_role(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay character by command argument."""
if not update.message or not update.effective_user:
return
if not context.args:
await roleplay_menu(update, context)
return
key = resolve_role_key(" ".join(context.args))
cfg = get_role_config(key)
session = get_session(update.effective_user.id)
session["character"] = key
session["history"] = []
await update.message.reply_text(f"Character switched to: {cfg['label']} ({cfg['style']})")
async def set_tone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay tone preset."""
if not update.message or not update.effective_user:
return
if not context.args:
presets = ", ".join(roleplay.TONE_PRESETS.keys()) if roleplay and hasattr(roleplay,
"TONE_PRESETS") else "deep, romantic, care, flirty, bold"
await update.message.reply_text(f"Usage: /tone <{presets}>")
return
tone = context.args[0].strip().lower()
session = get_session(update.effective_user.id)
session["tone"] = tone
await update.message.reply_text(f"Tone set to: {tone}")
async def set_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set custom persona name.""" if not update.message or not update.effective_user:
return
raw_name = " ".join(context.args).strip() if context.args else ""
cleaned = roleplay.sanitize_custom_name(raw_name) if roleplay and hasattr(roleplay,
"sanitize_custom_name") else raw_name[:32]
session = get_session(update.effective_user.id)
session["custom_name"] = cleaned
await update.message.reply_text(f"Custom name set to: {cleaned or 'default'}")
async def set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set preferred reply language."""
if not update.message or not update.effective_user:
return
if not context.args:
await update.message.reply_text("Usage: /lang <auto|hinglish|english|hindi|telugu|tamil|
kannada|malayalam>")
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
# ---------------- PROMPT GENERATION COMMANDS ---------------- #
async def prompt_command(update: Update, context: ContextTypes.DEFAULT_TYPE) ->
None:
"""Generate a detailed image prompt from user text."""
if not update.message:
return
description = " ".join(context.args).strip()
if not description:
await update.message.reply_text("Usage: /prompt <describe your image or scene>")
return
generated = build_image_or_text_prompt(description, is_image=False)
await update.message.reply_text(generated) async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle incoming photos/images and generate a prompt from caption or image metadata."""
message = update.message
if not message:
return
if await handle_link_violation(update, context):
return
caption = (message.caption or "").strip()
if message.photo:
largest = message.photo[-1]
base_desc = caption or f"Photo ({largest.width}x{largest.height} resolution)"
elif message.document and (message.document.mime_type or "").startswith("image/"):
base_desc = caption or f"Image file: {message.document.file_name or 'uploaded image'}"
else:
return
generated = build_image_or_text_prompt(base_desc, is_image=True)
await message.reply_text(generated)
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
if not update.message or not update.effective_user:
return
if not context.args:
await update.message.reply_text("Usage: /guild_create <guild_name>")
return
guild_name = " ".join(context.args).strip()[:40]
key = guild_name.lower() user_id = update.effective_user.id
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
await update.message.reply_text(f"You joined guild '{GUILDS[key]['name']}'!")
async def guild_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show details about the user's current guild."""
if not update.message or not update.effective_user:
return
user_id = update.effective_user.id
key = USER_GUILD.get(user_id)
if not key or key not in GUILDS: await update.message.reply_text("You are not in a guild. Use /guild_create or /guild_join.")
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
return
session = get_session(user.id)
history = session["history"]
cfg = get_role_config(session["character"])
if roleplay and hasattr(roleplay, "build_roleplay_prompt"):
prompt, system_inst = roleplay.build_roleplay_prompt(
user_text=user_text,
history=history,
tone=session["tone"],
preferred_lang=session["lang"], character_key=session["character"],
custom_name=session["custom_name"] or None,
)
raw_reply = f"[{cfg['label']}] Got your message: {user_text}"
reply = roleplay.clean_roleplay_reply(
raw_reply,
custom_name=session["custom_name"] or None,
)
logger.debug("System instruction built (%d chars), prompt (%d chars)", len(system_inst),
len(prompt))
else:
display_name = session["custom_name"] or cfg["label"]
reply = f"[{display_name}] ({session['tone']}): {user_text}"
history.append(f"User: {user_text}")
history.append(f"Assistant: {reply}")
if len(history) > 20:
session["history"] = history[-20:]
await message.reply_text(reply)
async def handle_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle incoming Telegram stickers."""
message = update.message
if not message:
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
logger.info("Received sticker: %s (file_id=%s)", user_text, message.sticker.file_id)
await process_user_input(update, user_text)
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle standard text messages and stickers routed here."""
message = update.message
if not message:
return
if await handle_link_violation(update, context):
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
elif message.text: user_text = message.text.strip()
else:
return
logger.info(
"Received message from %s: %s",
update.effective_user.id if update.effective_user else "unknown",
user_text,
)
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
application.add_handler(CallbackQueryHandler(role_callback, pattern=r"^(cat:|cat_menu$|
role:)"))
# Prompt generation commands & image handlers
application.add_handler(CommandHandler("prompt", prompt_command))
application.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE,
handle_image))
# Guild commands
application.add_handler(CommandHandler("guild", guild_menu))
application.add_handler(CommandHandler("guild_create", guild_create))
application.add_handler(CommandHandler("guild_join", guild_join))
application.add_handler(CommandHandler("guild_info", guild_info))
application.add_handler(CommandHandler("guild_leave", guild_leave))
# Message & sticker handlers
application.add_handler(MessageHandler(filters.Sticker.ALL, handle_sticker)) application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
handle_message))
logger.info("Bot started with Roleplay categories, Link Moderation, Prompt Generation, Guild
commands, and Sticker handling.")
application.run_polling()
if __name__ == "__main__":
main()
import logging
import re
from typing import Dict, Any, List, Tuple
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
logging.basicConfig(
format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
level=logging.INFO,
)
logger = logging.getLogger(__name__)
# ---------------- ROLE DEFINITIONS ---------------- #
ROLE_CATEGORIES: Dict[str, List[Tuple[str, str]]] = {
"male": [
("wife", "Wife"),
("girlfriend", "Girlfriend"),
("call_girl", "Call Girl"),
("aunty", "Aunty"),
("bhabi", "Bhabi"), ],
"female": [
("sasur_ji", "Sasur Ji"),
("uncle", "Uncle"),
("boyfriend", "Boyfriend"),
("call_boy", "Call Boy"),
],
}
ROLE_LABELS: Dict[str, str] = {
key: label
for items in ROLE_CATEGORIES.values()
for key, label in items
}
ROLE_STYLES: Dict[str, str] = {
"wife": "Warm, loving, attentive wife persona",
"girlfriend": "Affectionate, playful, romantic girlfriend persona",
"call_girl": "Bold, confident, flirty adult companion persona",
"aunty": "Caring, mature, expressive aunty persona",
"bhabi": "Friendly, warm, teasing bhabi persona",
"sasur_ji": "Respectful, traditional, authoritative sasur ji persona",
"uncle": "Friendly, experienced, protective uncle persona",
"boyfriend": "Charming, supportive, romantic boyfriend persona",
"call_boy": "Confident, bold, flirty male companion persona",
}
DEFAULT_ROLE = "wife"
# ---------------- IN-MEMORY STATE STORES ---------------- #
USER_SESSIONS: Dict[int, Dict[str, Any]] = {}
GUILDS: Dict[str, Dict[str, Any]] = {}
USER_GUILD: Dict[int, str] = {}
LINK_STRIKES: Dict[Tuple[int, int], int] = {}
MAX_LINK_WARNINGS = 2
LINK_RE = re.compile(
r"(?i)(?:https?://|www\.|t\.me/|bit\.ly/|discord\.gg/)\S+|"
r"\b[a-z0-9-]+\.(?:com|net|org|io|co|in|info|xyz|me|gg|ly|app|site|online)\b"
)
def contains_link(message) -> bool: """Return True if a Telegram message contains a URL or link entity."""
text = message.text or message.caption or ""
if LINK_RE.search(text):
return True
entities = (message.entities or ()) + (message.caption_entities or ())
return any(getattr(ent, "type", None) in ("url", "text_link") for ent in entities)
async def handle_link_violation(update: Update, context: ContextTypes.DEFAULT_TYPE) ->
bool:
"""Detect unwanted links in group messages, issue up to 2 warnings, and ban on strike 3."""
message = update.message
chat = update.effective_chat
user = update.effective_user
if not message or not chat or not user:
return False
if chat.type not in ("group", "supergroup"):
return False
if not contains_link(message):
return False
try:
member = await chat.get_member(user.id)
if member.status in ("administrator", "creator"):
return False
except Exception as exc:
logger.warning("Could not verify member status in %s for %s: %s", chat.id, user.id, exc)
try:
await message.delete()
except Exception as exc:
logger.warning("Could not delete message with link from %s in %s: %s", user.id, chat.id,
exc)
key = (chat.id, user.id)
strikes = LINK_STRIKES.get(key, 0) + 1
LINK_STRIKES[key] = strikes
if strikes <= MAX_LINK_WARNINGS:
await context.bot.send_message(
chat_id=chat.id,
text=(
f"⚠️ {user.mention_html()}, links are not allowed in this group! "
f"Warning {strikes}/{MAX_LINK_WARNINGS}. " "A third violation will result in a ban."
),
parse_mode="HTML",
)
else:
try:
await context.bot.ban_chat_member(chat_id=chat.id, user_id=user.id)
LINK_STRIKES.pop(key, None)
await context.bot.send_message(
chat_id=chat.id,
text=(
f"🚫 {user.mention_html()} has been banned for repeatedly sharing "
"unwanted links (3rd strike)."
),
parse_mode="HTML",
)
except Exception as exc:
logger.error("Failed to ban user %s in chat %s: %s", user.id, chat.id, exc)
await context.bot.send_message(
chat_id=chat.id,
text=(
f"⚠️ {user.mention_html()} reached strike {strikes} for sharing links, "
"but I could not ban them (missing admin permissions)."
),
parse_mode="HTML",
)
return True
def resolve_role_key(raw: str) -> str:
"""Resolve a user-provided role name or key into a canonical role key."""
cleaned = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
if cleaned in ROLE_LABELS:
return cleaned
for key, label in ROLE_LABELS.items():
if cleaned == label.lower().replace(" ", "_"):
return key
if roleplay and hasattr(roleplay, "resolve_character_key"):
return roleplay.resolve_character_key(raw)
return DEFAULT_ROLE
def get_role_config(role_key: str) -> Dict[str, str]: """Return label and style description for a role key."""
if role_key in ROLE_LABELS:
return {
"key": role_key,
"label": ROLE_LABELS[role_key],
"style": ROLE_STYLES.get(role_key, "Expressive roleplay companion"),
}
if roleplay and hasattr(roleplay, "get_character_config"):
return roleplay.get_character_config(role_key)
return {
"key": DEFAULT_ROLE,
"label": ROLE_LABELS[DEFAULT_ROLE],
"style": ROLE_STYLES[DEFAULT_ROLE],
}
def get_session(user_id: int) -> Dict[str, Any]:
if user_id not in USER_SESSIONS:
default_char = roleplay.DEFAULT_CHARACTER if roleplay and hasattr(roleplay,
"DEFAULT_CHARACTER") else DEFAULT_ROLE
USER_SESSIONS[user_id] = {
"character": default_char,
"category": "male",
"tone": "bold",
"custom_name": "",
"lang": "auto",
"history": [],
}
return USER_SESSIONS[user_id]
def build_image_or_text_prompt(source_text: str, is_image: bool = False) -> str:
"""Generate a detailed image-generation prompt from text or image caption/metadata."""
cleaned = source_text.strip() or "cinematic portrait scene"
kind = "Image-to-Prompt" if is_image else "Text-to-Prompt"
return (
f"[{kind}]\n"
f"Subject: {cleaned}\n"
"Style: ultra-detailed photorealistic, natural lighting, sharp focus, balanced composition,
8k\n"
"Camera: 50mm lens, shallow depth of field, soft bokeh background\n"
"Negative Prompt: blurry, low quality, distorted anatomy, watermark, text overlay"
) # ---------------- CORE COMMANDS ---------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Send a welcome message when /start is issued."""
user = update.effective_user
if not update.message or not user:
return
get_session(user.id)
await update.message.reply_html(
f"Hi {user.mention_html()}! Welcome to the bot.\n\n"
"Available features:\n"
"- /roleplay — Choose Male or Female category & roleplay character\n"
"- /tone <deep|romantic|care|flirty|bold> — Set reply tone\n"
"- /name <custom_name> — Set character name\n"
"- /lang <auto|hinglish|english|hindi|telugu> — Set language\n"
"- /prompt <description> — Generate a detailed prompt from text (or send an image)\n"
"- /reset — Clear chat history\n"
"- /guild — Guild commands overview\n"
"- Send any text, image, or sticker to chat!"
)
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show available commands."""
if not update.message:
return
await update.message.reply_text(
"Commands:\n"
"/start - Start the bot\n"
"/help - Show this help menu\n"
"/roleplay - Pick a category (Male/Female) and roleplay character\n"
"/role <key> - Switch character directly\n"
"/tone <preset> - Set tone (deep, romantic, care, flirty, bold)\n"
"/name <name> - Set custom persona name\n"
"/lang <lang> - Set language (auto, hinglish, english, hindi, telugu)\n"
"/prompt <text> - Generate an AI prompt from text (or send a photo)\n"
"/reset - Reset conversation history\n"
"/guild - Guild menu\n"
"/guild_create <name> - Create a guild\n"
"/guild_join <name> - Join an existing guild\n"
"/guild_info - View your current guild\n"
"/guild_leave - Leave your current guild"
) # ---------------- ROLEPLAY COMMANDS ---------------- #
async def roleplay_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Show inline keyboard to select Male or Female roleplay category."""
if not update.message:
return
keyboard = [
[InlineKeyboardButton("Male Category (Wife, Girlfriend, ...)", callback_data="cat:male")],
[InlineKeyboardButton("Female Category (Sasur Ji, Uncle, ...)",
callback_data="cat:female")],
]
await update.message.reply_text(
"Choose a Roleplay category:",
reply_markup=InlineKeyboardMarkup(keyboard),
)
async def role_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle inline button selection for category and roleplay character."""
query = update.callback_query
if not query or not query.data:
return
await query.answer()
if query.data.startswith("cat:"):
category = query.data.split(":", 1)[1]
roles = ROLE_CATEGORIES.get(category, ROLE_CATEGORIES["male"])
session = get_session(query.from_user.id)
session["category"] = category
keyboard = []
row = []
for key, label in roles:
row.append(InlineKeyboardButton(label, callback_data=f"role:{key}"))
if len(row) == 2:
keyboard.append(row)
row = []
if row:
keyboard.append(row)
keyboard.append([InlineKeyboardButton("⬅️ Back to Categories",
callback_data="cat_menu")]) cat_title = "Male" if category == "male" else "Female"
await query.edit_message_text(
f"Choose a role in the {cat_title} category:",
reply_markup=InlineKeyboardMarkup(keyboard),
)
return
if query.data == "cat_menu":
keyboard = [
[InlineKeyboardButton("Male Category (Wife, Girlfriend, ...)", callback_data="cat:male")],
[InlineKeyboardButton("Female Category (Sasur Ji, Uncle, ...)",
callback_data="cat:female")],
]
await query.edit_message_text(
"Choose a Roleplay category:",
reply_markup=InlineKeyboardMarkup(keyboard),
)
return
if query.data.startswith("role:"):
selected = query.data.split(":", 1)[1]
key = resolve_role_key(selected)
cfg = get_role_config(key)
session = get_session(query.from_user.id)
session["character"] = key
session["history"] = []
await query.edit_message_text(
f"Roleplay character set to: {cfg['label']} ({cfg['style']}).\n"
"Send a message or sticker to begin!"
)
async def set_role(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay character by command argument."""
if not update.message or not update.effective_user:
return
if not context.args:
await roleplay_menu(update, context)
return
key = resolve_role_key(" ".join(context.args))
cfg = get_role_config(key)
session = get_session(update.effective_user.id)
session["character"] = key
session["history"] = [] await update.message.reply_text(f"Character switched to: {cfg['label']} ({cfg['style']})")
async def set_tone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set roleplay tone preset."""
if not update.message or not update.effective_user:
return
if not context.args:
presets = ", ".join(roleplay.TONE_PRESETS.keys()) if roleplay and hasattr(roleplay,
"TONE_PRESETS") else "deep, romantic, care, flirty, bold"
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
cleaned = roleplay.sanitize_custom_name(raw_name) if roleplay and hasattr(roleplay,
"sanitize_custom_name") else raw_name[:32]
session = get_session(update.effective_user.id)
session["custom_name"] = cleaned
await update.message.reply_text(f"Custom name set to: {cleaned or 'default'}")
async def set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Set preferred reply language."""
if not update.message or not update.effective_user:
return
if not context.args:
await update.message.reply_text("Usage: /lang <auto|hinglish|english|hindi|telugu|tamil|
kannada|malayalam>")
return
lang = context.args[0].strip().lower()
session = get_session(update.effective_user.id)
session["lang"] = lang
await update.message.reply_text(f"Language preference set to: {lang}") async def reset_session(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Clear conversation history."""
if not update.message or not update.effective_user:
return
session = get_session(update.effective_user.id)
session["history"] = []
await update.message.reply_text("Chat history cleared.")
# ---------------- PROMPT GENERATION COMMANDS ---------------- #
async def prompt_command(update: Update, context: ContextTypes.DEFAULT_TYPE) ->
None:
"""Generate a detailed image prompt from user text."""
if not update.message:
return
description = " ".join(context.args).strip()
if not description:
await update.message.reply_text("Usage: /prompt <describe your image or scene>")
return
generated = build_image_or_text_prompt(description, is_image=False)
await update.message.reply_text(generated)
async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle incoming photos/images and generate a prompt from caption or image metadata."""
message = update.message
if not message:
return
if await handle_link_violation(update, context):
return
caption = (message.caption or "").strip()
if message.photo:
largest = message.photo[-1]
base_desc = caption or f"Photo ({largest.width}x{largest.height} resolution)"
elif message.document and (message.document.mime_type or "").startswith("image/"):
base_desc = caption or f"Image file: {message.document.file_name or 'uploaded image'}"
else:
return
generated = build_image_or_text_prompt(base_desc, is_image=True)
await message.reply_text(generated) # ---------------- GUILD COMMANDS ---------------- #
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
if not update.message or not update.effective_user:
return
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
if not update.message or not update.effective_user: return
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
await update.message.reply_text(f"You joined guild '{GUILDS[key]['name']}'!")
async def guild_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
user_id = update.effective_user.id key = USER_GUILD.pop(user_id, None)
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
return
session = get_session(user.id)
history = session["history"]
cfg = get_role_config(session["character"])
if roleplay and hasattr(roleplay, "build_roleplay_prompt"):
prompt, system_inst = roleplay.build_roleplay_prompt(
user_text=user_text,
history=history,
tone=session["tone"],
preferred_lang=session["lang"],
character_key=session["character"],
custom_name=session["custom_name"] or None,
)
raw_reply = f"[{cfg['label']}] Got your message: {user_text}"
reply = roleplay.clean_roleplay_reply(
raw_reply,
custom_name=session["custom_name"] or None,
)
logger.debug("System instruction built (%d chars), prompt (%d chars)", len(system_inst),
len(prompt))
else:
display_name = session["custom_name"] or cfg["label"]
reply = f"[{display_name}] ({session['tone']}): {user_text}" history.append(f"User: {user_text}")
history.append(f"Assistant: {reply}")
if len(history) > 20:
session["history"] = history[-20:]
await message.reply_text(reply)
async def handle_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle incoming Telegram stickers."""
message = update.message
if not message:
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
logger.info("Received sticker: %s (file_id=%s)", user_text, message.sticker.file_id)
await process_user_input(update, user_text)
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
"""Handle standard text messages and stickers routed here."""
message = update.message
if not message:
return
if await handle_link_violation(update, context):
return
if message.sticker:
user_text = message.sticker.emoji or "stickers"
elif message.text:
user_text = message.text.strip()
else:
return
logger.info(
"Received message from %s: %s",
update.effective_user.id if update.effective_user else "unknown",
user_text,
)
await process_user_input(update, user_text) def main() -> None:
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
application.add_handler(CallbackQueryHandler(role_callback, pattern=r"^(cat:|cat_menu$|
role:)"))
# Prompt generation commands & image handlers
application.add_handler(CommandHandler("prompt", prompt_command))
application.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE,
handle_image))
# Guild commands
application.add_handler(CommandHandler("guild", guild_menu))
application.add_handler(CommandHandler("guild_create", guild_create))
application.add_handler(CommandHandler("guild_join", guild_join))
application.add_handler(CommandHandler("guild_info", guild_info))
application.add_handler(CommandHandler("guild_leave", guild_leave))
# Message & sticker handlers
application.add_handler(MessageHandler(filters.Sticker.ALL, handle_sticker))
application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
handle_message))
logger.info("Bot started with Roleplay categories, Link Moderation, Prompt Generation, Guild
commands, and Sticker handling.")
application.run_polling()
if __name__ == "__main__":
main()
)
