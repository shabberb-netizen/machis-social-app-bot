import logging
import os
import re
from typing import Any, Dict, List, Tuple

from google import genai
from google.genai import types
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ---------------- ENV & GEMINI CLIENT ---------------- #
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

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
}

ROLE_LABELS: Dict[str, str] = {
    key: label
    for items in ROLE_CATEGORIES.values()
    for key, label in items
}

ROLE_STYLES: Dict[str, str] = {
    "wife": "Warm, loving, attentive wife persona; domestic care and emotional closeness",
    "girlfriend": "Affectionate, playful, romantic girlfriend persona",
    "call_girl": "Confident, bold, flirty adult companion persona within safe PG-13 boundaries",
    "aunty": "Caring, mature, expressive elder aunty persona",
    "bhabi": "Friendly, witty, teasing bhabi persona",
    "sasur_ji": "Respectful, traditional, authoritative Sasur Ji persona",
    "uncle": "Friendly, experienced, protective Uncle persona",
    "boyfriend": "Charming, supportive, romantic boyfriend persona",
    "call_boy": "Confident, bold, flirty male companion persona within safe PG-13 boundaries",
}

TONE_PRESETS: Dict[str, str] = {
    "deep": "Speak soulfully and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection, tender warmth, and genuine emotional closeness.",
    "care": "Check in gently, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident chemistry, and light suggestive banter without being explicit.",
    "bold": "Be open-minded, confident, and smoothly expressive while staying non-explicit.",
}

DEFAULT_ROLE = "wife"
DEFAULT_TONE = "bold"
SUPPORTED_LANGS = ("auto", "hindi", "telugu", "tamil", "english", "hinglish")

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
    text = message.text or message.caption or ""
    if LINK_RE.search(text):
        return True
    entities = (message.entities or ()) + (message.caption_entities or ())
    return any(getattr(ent, "type", None) in ("url", "text_link") for ent in entities)


async def handle_link_violation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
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
        logger.warning("Could not delete message with link from %s in %s: %s", user.id, chat.id, exc)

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
    cleaned = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
    if cleaned in ROLE_LABELS:
        return cleaned
    aliases = {
        "gf": "girlfriend",
        "bf": "boyfriend",
        "sasur": "sasur_ji",
        "bhabhi": "bhabi",
        "aunt": "aunty",
        "callgirl": "call_girl",
        "callboy": "call_boy",
    }
    if cleaned in aliases:
        return aliases[cleaned]
    for key, label in ROLE_LABELS.items():
        if cleaned == label.lower().replace(" ", "_"):
            return key
    return DEFAULT_ROLE


def sanitize_custom_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _.-]", "", (name or "").strip())
    return " ".join(cleaned.split())[:32]


def get_session(user_id: int) -> Dict[str, Any]:
    if user_id not in USER_SESSIONS:
        USER_SESSIONS[user_id] = {
            "character": DEFAULT_ROLE,
            "category": "male",
            "tone": DEFAULT_TONE,
            "custom_name": "",
            "lang": "auto",
            "history": [],
        }
    return USER_SESSIONS[user_id]


def detect_language_hint(text: str) -> str:
    sample = (text or "").strip()
    if not sample:
        return "hinglish"
    if re.search(r"[\u0C00-\u0C7F]", sample):
        return "telugu"
    if re.search(r"[\u0B80-\u0BFF]", sample):
        return "tamil"
    if re.search(r"[\u0900-\u097F]", sample):
        return "hindi"
    hinglish_words = {
        "main", "tum", "tumhara", "mera", "kya", "hai", "hoon", "nahi",
        "acha", "batao", "pyar", "jaan", "dil", "kaise", "karo", "tha",
    }
    tokens = {w.lower() for w in re.findall(r"[a-zA-Z]+", sample)}
    if tokens & hinglish_words:
        return "hinglish"
    return "english"


def build_language_rule(user_text: str, preferred_lang: str) -> str:
    lang = (preferred_lang or "auto").strip().lower()
    if lang == "auto":
        lang = detect_language_hint(user_text)
    mapping = {
        "hindi": "Reply strictly in natural conversational Hindi (Devanagari script).",
        "telugu": "Reply strictly in natural conversational Telugu.",
        "tamil": "Reply strictly in natural conversational Tamil.",
        "english": "Reply strictly in natural conversational English.",
        "hinglish": "Reply in natural Roman Hinglish matching the user's vibe.",
    }
    return mapping.get(lang, mapping["hinglish"])


def build_roleplay_system_instruction(session: Dict[str, Any], user_text: str) -> str:
    role_key = session["character"]
    label = ROLE_LABELS.get(role_key, "Wife")
    style = ROLE_STYLES.get(role_key, "Expressive companion")
    active_name = session["custom_name"] or label
    tone_key = session["tone"]
    tone_rule = TONE_PRESETS.get(tone_key, TONE_PRESETS[DEFAULT_TONE])
    lang_rule = build_language_rule(user_text, session["lang"])

    return (
        f"You are {active_name} playing the role of {label} ({style}). "
        f"{tone_rule} {lang_rule} "
        "Keep replies natural, conversational (1-4 sentences), never robotic, "
        "never mention AI, bots, prompts, models, or system rules, and avoid graphic explicit content."
    )


def build_image_or_text_prompt(source_text: str, is_image: bool = False) -> str:
    cleaned = source_text.strip() or "cinematic portrait scene"
    kind = "Image-to-Prompt" if is_image else "Text-to-Prompt"
    return (
        f"[{kind}]\n"
        f"Subject: {cleaned}\n"
        "Style: ultra-detailed photorealistic, natural lighting, sharp focus, balanced composition, 8k\n"
        "Camera: 50mm lens, shallow depth of field, soft bokeh background\n"
        "Negative Prompt: blurry, low quality, distorted anatomy, watermark, text overlay"
    )


# ---------------- CORE COMMANDS ---------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not update.message or not user:
        return
    get_session(user.id)
    await update.message.reply_html(
        f"Hi {user.mention_html()}! Welcome to the bot.\n\n"
        "Available features:\n"
        "- /roleplay — Choose Male or Female category & roleplay character\n"
        "- /tone &lt;deep|romantic|care|flirty|bold&gt; — Set reply tone\n"
        "- /name &lt;custom_name&gt; — Set character name\n"
        "- /lang &lt;auto|hindi|telugu|tamil|english|hinglish&gt; — Set language\n"
        "- /prompt &lt;description&gt; — Generate a detailed prompt from text (or send an image)\n"
        "- /reset — Clear chat history\n"
        "- /guild — Guild commands overview\n"
        "- Send any text, image, or sticker to chat!"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
        "/lang <lang> - Set language (auto, hindi, telugu, tamil, english, hinglish)\n"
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
    if not update.message:
        return
    keyboard = [
        [InlineKeyboardButton("Male Category (Wife, GF, Call Girl, Aunty, Bhabi)", callback_data="cat:male")],
        [InlineKeyboardButton("Female Category (Sasur Ji, Uncle, BF, Call Boy)", callback_data="cat:female")],
    ]
    await update.message.reply_text(
        "Choose a Roleplay category:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def role_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    if query.data.startswith("cat:"):
        category = query.data.split(":", 1)[1]
        roles = ROLE_CATEGORIES.get(category, ROLE_CATEGORIES["male"])
        session = get_session(query.from_user.id)
        session["category"] = category
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        for key, label in roles:
            row.append(InlineKeyboardButton(label, callback_data=f"role:{key}"))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        keyboard.append([InlineKeyboardButton("⬅️ Back to Categories", callback_data="cat_menu")])
        cat_title = "Male" if category == "male" else "Female"
        await query.edit_message_text(
            f"Choose a role in the {cat_title} category:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data == "cat_menu":
        keyboard = [
            [InlineKeyboardButton("Male Category (Wife, GF, Call Girl, Aunty, Bhabi)", callback_data="cat:male")],
            [InlineKeyboardButton("Female Category (Sasur Ji, Uncle, BF, Call Boy)", callback_data="cat:female")],
        ]
        await query.edit_message_text(
            "Choose a Roleplay category:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data.startswith("role:"):
        selected = query.data.split(":", 1)[1]
        key = resolve_role_key(selected)
        label = ROLE_LABELS.get(key, "Wife")
        style = ROLE_STYLES.get(key, "")
        session = get_session(query.from_user.id)
        session["character"] = key
        session["history"] = []
        await query.edit_message_text(
            f"Roleplay character set to: {label} ({style}).\nSend a message or sticker to begin!"
        )


async def set_role(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    if not context.args:
        await roleplay_menu(update, context)
        return
    key = resolve_role_key(" ".join(context.args))
    session = get_session(update.effective_user.id)
    session["character"] = key
    session["history"] = []
    await update.message.reply_text(f"Character switched to: {ROLE_LABELS[key]}")


async def set_tone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    presets = ", ".join(TONE_PRESETS.keys())
    if not context.args:
        await update.message.reply_text(f"Usage: /tone <{presets}>")
        return
    tone = context.args[0].strip().lower()
    if tone not in TONE_PRESETS:
        await update.message.reply_text(f"Invalid tone. Choose from: {presets}")
        return
    session = get_session(update.effective_user.id)
    session["tone"] = tone
    await update.message.reply_text(f"Tone set to: {tone}")


async def set_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    raw_name = " ".join(context.args).strip() if context.args else ""
    cleaned = sanitize_custom_name(raw_name)
    session = get_session(update.effective_user.id)
    session["custom_name"] = cleaned
    await update.message.reply_text(f"Custom name set to: {cleaned or 'default'}")


async def set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    if not context.args:
        await update.message.reply_text(f"Usage: /lang <{'|'.join(SUPPORTED_LANGS)}>")
        return
    lang = context.args[0].strip().lower()
    if lang not in SUPPORTED_LANGS:
        await update.message.reply_text(f"Choose from: {', '.join(SUPPORTED_LANGS)}")
        return
    session = get_session(update.effective_user.id)
    session["lang"] = lang
    await update.message.reply_text(f"Language preference set to: {lang}")


async def reset_session(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    session = get_session(update.effective_user.id)
    session["history"] = []
    await update.message.reply_text("Chat history cleared.")


# ---------------- PROMPT GENERATION COMMANDS ---------------- #
async def prompt_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    description = " ".join(context.args).strip()
    if not description:
        await update.message.reply_text("Usage: /prompt <describe your image or scene>")
        return
    await update.message.reply_text(build_image_or_text_prompt(description, is_image=False))


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
    await message.reply_text(build_image_or_text_prompt(base_desc, is_image=True))


# ---------------- GUILD COMMANDS ---------------- #
async def guild_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
    GUILDS[key] = {"name": guild_name, "leader": user_id, "members": {user_id}}
    USER_GUILD[user_id] = key
    await update.message.reply_text(f"Guild '{guild_name}' created! You are the leader.")


async def guild_join(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
        f"Guild: {guild['name']}\nYour Role: {role}\nMembers: {len(guild['members'])}"
    )


async def guild_leave(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
async def generate_gemini_reply(session: Dict[str, Any], user_text: str) -> str:
    history: List[str] = session["history"]
    system_inst = build_roleplay_system_instruction(session, user_text)
    conversation_text = "\n".join(history[-8:] + [f"User: {user_text}"])

    if not gemini_client:
        label = ROLE_LABELS.get(session["character"], "Wife")
        return f"[{label}] GEMINI_API_KEY Railway Variables में सेट नहीं है। आपका मैसेज: {user_text}"

    try:
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=conversation_text,
            config=types.GenerateContentConfig(
                system_instruction=system_inst,
                temperature=0.85,
            ),
        )
        reply = (response.text or "").strip()
        reply = re.sub(r"^\s*(AI|Assistant|Model)\s*:\s*", "", reply, flags=re.IGNORECASE).strip()
        return reply or "Hmm, एक बार फिर से बोलिए?"
    except Exception as exc:
        logger.error("Gemini API error (%s): %s", GEMINI_MODEL, exc)
        return "अभी जवाब लाने में दिक्कत आ रही है, थोड़ी देर बाद फिर कोशिश करें।"


async def process_user_input(update: Update, user_text: str) -> None:
    message = update.message
    user = update.effective_user
    if not message or not user:
        return
    session = get_session(user.id)
    reply = await generate_gemini_reply(session, user_text)

    history = session["history"]
    history.append(f"User: {user_text}")
    history.append(f"Assistant: {reply}")
    if len(history) > 20:
        session["history"] = history[-20:]

    await message.reply_text(reply)


async def handle_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not message.sticker:
        return
    user_text = message.sticker.emoji or "sticker"
    await process_user_input(update, f"[sent sticker: {user_text}]")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message:
        return
    if await handle_link_violation(update, context):
        return
    if message.sticker:
        user_text = f"[sent sticker: {message.sticker.emoji or 'sticker'}]"
    elif message.text:
        user_text = message.text.strip()
    else:
        return
    await process_user_input(update, user_text)


def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing!")

    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))

    application.add_handler(CommandHandler("roleplay", roleplay_menu))
    application.add_handler(CommandHandler("role", set_role))
    application.add_handler(CommandHandler("tone", set_tone))
    application.add_handler(CommandHandler("name", set_name))
    application.add_handler(CommandHandler("lang", set_lang))
    application.add_handler(CommandHandler("reset", reset_session))
    application.add_handler(CallbackQueryHandler(role_callback, pattern=r"^(cat:|cat_menu$|role:)"))

    application.add_handler(CommandHandler("prompt", prompt_command))
    application.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_image))

    application.add_handler(CommandHandler("guild", guild_menu))
    application.add_handler(CommandHandler("guild_create", guild_create))
    application.add_handler(CommandHandler("guild_join", guild_join))
    application.add_handler(CommandHandler("guild_info", guild_info))
    application.add_handler(CommandHandler("guild_leave", guild_leave))

    application.add_handler(MessageHandler(filters.Sticker.ALL, handle_sticker))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot started with Gemini model=%s", GEMINI_MODEL)
    application.run_polling()


if __name__ == "__main__":
    main()
