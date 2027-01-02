import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from google import genai
from google.genai import types
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    ReactionTypeEmoji,
    Update,
)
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

# ---------------- ENV & GEMINI CLIENT ---------------- #
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
BOT_NAME = os.getenv("BOT_NAME", "Machis").strip() or "Machis"


def _parse_id_set(env_name: str) -> set[int]:
    ids: set[int] = set()
    for raw_id in os.getenv(env_name, "").split(","):
        raw_id = raw_id.strip()
        if raw_id.isdigit():
            ids.add(int(raw_id))
    return ids


ADMIN_IDS: set[int] = _parse_id_set("ADMIN_IDS")
FREE_ACCOUNT_IDS: set[int] = _parse_id_set("Basha061987, S13061988")

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# ---------------- QUOTA / STARS CONFIG ---------------- #
DAILY_FREE_LIMIT = 50
PACK_2_STARS_CHATS = 200
PACK_20_STARS_DAYS = 30
STATE_FILE = os.getenv("STATE_FILE", "bot_state.json")

# ---------------- STICKERS & EMOJIS ---------------- #
ROLE_STICKERS: Dict[str, str] = {}
try:
    _raw_stickers = json.loads(os.getenv("ROLE_STICKERS_JSON", "{}") or "{}")
    if isinstance(_raw_stickers, dict):
        ROLE_STICKERS = {str(k): str(v).strip() for k, v in _raw_stickers.items() if v}
except Exception as exc:
        logger.warning("Invalid ROLE_STICKERS_JSON: %s", exc)

ROLE_EMOJIS: Dict[str, List[str]] = {
    "wife": ["❤️", "😘", "🥰", "🏡"],
    "girlfriend": ["💕", "😍", "😉", "✨"],
    "callgirl": ["💋", "🔥", "😏", "💃"],
    "aunty": ["🌸", "☕", "😊", "🌺"],
    "bhabi": ["😄", "😜", "💛", "🎉"],
    "boyfriend": ["💙", "😘", "🤗", "✨"],
    "husband": ["❤️", "🤗", "🏡", "💪"],
    "callboy": ["😎", "🔥", "😉", "🖤"],
    "uncle": ["👍", "🌿", "😊", "☕"],
    "father_in_law": ["🙏", "📖", "🫡", "🌿"],
}

# ---------------- ROLES & LANGUAGES ---------------- #
ROLE_CATEGORIES: Dict[str, List[Tuple[str, str]]] = {
    "male": [
        ("aunty", "Aunty"),
        ("bhabi", "Bhabi"),
        ("callgirl", "Callgirl"),
        ("girlfriend", "Girlfriend"),
        ("wife", "Wife"),
    ],
    "female": [
        ("uncle", "Uncle"),
        ("father_in_law", "Father-in-law"),
        ("boyfriend", "Boyfriend"),
        ("husband", "Husband"),
        ("callboy", "Callboy"),
    ],
}

ROLE_LABELS: Dict[str, str] = {
    key: label for roles in ROLE_CATEGORIES.values() for key, label in roles
}

ROLE_STYLES: Dict[str, str] = {
    "aunty": "Caring, mature, expressive elder aunty persona",
    "bhabi": "Friendly, witty, teasing bhabi persona",
    "callgirl": "Confident, bold, flirty companion within safe PG-13 boundaries",
    "girlfriend": "Affectionate, playful, romantic girlfriend persona",
    "wife": "Warm, loving, attentive wife persona",
    "uncle": "Friendly, experienced, protective uncle persona",
    "father_in_law": "Respectful, traditional, authoritative father-in-law persona",
    "boyfriend": "Charming, supportive, romantic boyfriend persona",
    "husband": "Devoted, caring, grounded husband persona",
    "callboy": "Confident, bold, flirty male companion within safe PG-13 boundaries",
}

LANGUAGES: List[Tuple[str, str, str]] = [
    ("hi", "हिंदी", "Reply strictly in natural conversational Hindi (Devanagari script)."),
    ("te", "తెలుగు", "Reply strictly in natural conversational Telugu."),
    ("ta", "தமிழ்", "Reply strictly in natural conversational Tamil."),
    ("kn", "ಕನ್ನಡ", "Reply strictly in natural conversational Kannada."),
    ("ml", "മലയാളം", "Reply strictly in natural conversational Malayalam."),
    ("en", "English", "Reply strictly in natural conversational English."),
]
LANG_LABELS: Dict[str, str] = {code: label for code, label, _ in LANGUAGES}
LANG_PROMPTS: Dict[str, str] = {code: prompt for code, _, prompt in LANGUAGES}

TONE_PRESETS: Dict[str, str] = {
    "deep": "Speak soulfully and attentively.",
    "romantic": "Use soft affection, tender warmth, and emotional closeness.",
    "care": "Check in gently, reassure them, and stay grounding.",
    "flirty": "Use playful teasing and light banter without explicit content.",
    "bold": "Be confident and expressive while keeping it non-explicit.",
}

DEFAULT_GENDER = "male"
DEFAULT_ROLE = "callgirl"
DEFAULT_LANG = "te"
DEFAULT_MODE = "roleplay"

# ---------------- STATE & LINK MODERATION ---------------- #
USER_SESSIONS: Dict[int, Dict[str, Any]] = {}
LINK_STRIKES: Dict[Tuple[int, int], int] = {}
MAX_LINK_WARNINGS = 2

LINK_RE = re.compile(
    r"(?i)(?:https?://|www\.|t\.me/|bit\.ly/|discord\.gg/)\S+|"
    r"\b[a-z0-9-]+\.(?:com|net|org|io|co|in|info|xyz|me|gg|ly|app|site|online)\b"
)


def today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load_state() -> None:
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        for uid_str, data in raw.items():
            USER_SESSIONS[int(uid_str)] = data
    except Exception as exc:
        logger.warning("Could not load state file: %s", exc)


def save_state() -> None:
    state_dir = os.path.dirname(STATE_FILE)
    if state_dir:
        os.makedirs(state_dir, exist_ok=True)
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(USER_SESSIONS, f, ensure_ascii=False)
    except Exception as exc:
        logger.warning("Could not save state file: %s", exc)


def get_session(user_id: int) -> Dict[str, Any]:
    if user_id not in USER_SESSIONS:
        USER_SESSIONS[user_id] = {
            "mode": DEFAULT_MODE,
            "gender": DEFAULT_GENDER,
            "role": DEFAULT_ROLE,
            "lang": DEFAULT_LANG,
            "tone": "bold",
            "history": [],
            "daily_date": today_key(),
            "daily_used": 0,
            "extra_credits": 0,
            "unlimited_until": 0.0,
        }
    sess = USER_SESSIONS[user_id]
    if sess.get("daily_date") != today_key():
        sess["daily_date"] = today_key()
        sess["daily_used"] = 0
    sess.setdefault("mode", DEFAULT_MODE)
    sess.setdefault("gender", DEFAULT_GENDER)
    sess.setdefault("role", DEFAULT_ROLE)
    sess.setdefault("lang", DEFAULT_LANG)
    sess.setdefault("tone", "bold")
    sess.setdefault("history", [])
    sess.setdefault("extra_credits", 0)
    sess.setdefault("unlimited_until", 0.0)
    return sess


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def is_free_account(user_id: int) -> bool:
    return user_id in FREE_ACCOUNT_IDS or user_id in ADMIN_IDS


def has_unlimited_chat(sess: Dict[str, Any], user_id: int) -> bool:
    if is_free_account(user_id):
        return True
    return float(sess.get("unlimited_until", 0.0)) > time.time()


def consume_chat_quota(user_id: int) -> Tuple[bool, str]:
    sess = get_session(user_id)
    if has_unlimited_chat(sess, user_id):
        return True, "unlimited"

    if sess["daily_used"] < DAILY_FREE_LIMIT:
        sess["daily_used"] += 1
        save_state()
        return True, f"free ({sess['daily_used']}/{DAILY_FREE_LIMIT})"

    if sess["extra_credits"] > 0:
        sess["extra_credits"] -= 1
        save_state()
        return True, f"pack ({sess['extra_credits']} left)"

    return (
        False,
        f"आज की {DAILY_FREE_LIMIT} free chats खत्म हो गई हैं। "
        "2 Stars = 200 chats या 20 Stars = 1 महीना Unlimited के लिए /stars चलाएं।",
    )


def format_status_header(user_id: int, sess: Dict[str, Any]) -> str:
    role_key = sess["role"]
    role_label = ROLE_LABELS.get(role_key, "Callgirl")
    lang_code = sess["lang"]
    lang_label = LANG_LABELS.get(lang_code, "తెలుగు")
    lang_display = f"{lang_label} ({lang_code})" if lang_code != "te" else "Telugu (తెలుగు)"
    tier = "FREE/ADMIN" if is_free_account(user_id) else ("VIP" if has_unlimited_chat(sess, user_id) else "STD")
    return (
        f"{BOT_NAME} | Mode: {sess['mode']} | Role: {role_key} ({role_label}) "
        f"| Language: {lang_display} | Plan: {tier}"
    )


# ---------------- EMOJI & STICKER HELPERS ---------------- #
def pick_role_emoji(role_key: str, user_text: str = "") -> str:
    lower_text = (user_text or "").lower()
    if "😢" in user_text or "sad" in lower_text:
        return "🤗"
    if "😂" in user_text or "lol" in lower_text:
        return "😄"
    pool = ROLE_EMOJIS.get(role_key, ["❤️", "😊", "✨"])
    return pool[len(user_text) % len(pool)]


async def try_react_emoji(message, emoji: str) -> None:
    try:
        await message.set_reaction([ReactionTypeEmoji(emoji=emoji)])
    except Exception:
        pass


async def maybe_send_role_sticker(update: Update, role_key: str) -> None:
    if not update.message:
        return
    file_id = ROLE_STICKERS.get(role_key)
    if not file_id:
        return
    try:
        await update.message.reply_sticker(sticker=file_id)
    except Exception as exc:
        logger.warning("Could not send sticker for role %s: %s", role_key, exc)


# ---------------- KEYBOARDS ---------------- #
def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Chat", callback_data="menu:chat"),
            InlineKeyboardButton("Prompt", callback_data="menu:prompt"),
        ],
        [
            InlineKeyboardButton("Roleplay", callback_data="menu:roleplay"),
            InlineKeyboardButton("Language", callback_data="menu:lang"),
        ],
    ])


def roleplay_keyboard(sess: Dict[str, Any]) -> InlineKeyboardMarkup:
    gender = sess.get("gender", DEFAULT_GENDER)
    active_role = sess.get("role", DEFAULT_ROLE)

    male_text = "✓ Male" if gender == "male" else "Male"
    female_text = "✓ Female" if gender == "female" else "Female"

    rows: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(male_text, callback_data="gender:male"),
            InlineKeyboardButton(female_text, callback_data="gender:female"),
        ]
    ]

    roles = ROLE_CATEGORIES.get(gender, ROLE_CATEGORIES["male"])
    current_row: List[InlineKeyboardButton] = []
    for key, label in roles:
        text = f"✓ {label}" if key == active_role else label
        current_row.append(InlineKeyboardButton(text, callback_data=f"role:{key}"))
        if len(current_row) == 3:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)

    rows.append([InlineKeyboardButton("Back to Menu", callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def language_keyboard(sess: Dict[str, Any]) -> InlineKeyboardMarkup:
    active_lang = sess.get("lang", DEFAULT_LANG)
    rows: List[List[InlineKeyboardButton]] = []
    current_row: List[InlineKeyboardButton] = []
    for code, label, _ in LANGUAGES:
        text = f"✓ {label}" if code == active_lang else label
        current_row.append(InlineKeyboardButton(text, callback_data=f"lang:{code}"))
        if len(current_row) == 3:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    rows.append([InlineKeyboardButton("Back to Menu", callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def stars_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⭐ 2 Stars — 200 Chats", callback_data="buy:pack200")],
        [InlineKeyboardButton("🌟 20 Stars — Monthly Unlimited", callback_data="buy:monthly")],
        [InlineKeyboardButton("Back to Menu", callback_data="menu:home")],
    ])


# ---------------- LINK MODERATION ---------------- #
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
    except Exception:
        pass
    try:
        await message.delete()
    except Exception:
        pass

    key = (chat.id, user.id)
    strikes = LINK_STRIKES.get(key, 0) + 1
    LINK_STRIKES[key] = strikes
    if strikes <= MAX_LINK_WARNINGS:
        await context.bot.send_message(
            chat_id=chat.id,
            text=(
                f"⚠️ {user.mention_html()}, links are not allowed! "
                f"Warning {strikes}/{MAX_LINK_WARNINGS} (3rd strike = ban)."
            ),
            parse_mode="HTML",
        )
    else:
        try:
            await context.bot.ban_chat_member(chat_id=chat.id, user_id=user.id)
            LINK_STRIKES.pop(key, None)
            await context.bot.send_message(
                chat_id=chat.id,
                text=f"🚫 {user.mention_html()} banned for sharing links (3rd strike).",
                parse_mode="HTML",
            )
        except Exception:
            await context.bot.send_message(
                chat_id=chat.id,
                text=f"⚠️ {user.mention_html()} reached strike {strikes}, admin permission required to ban.",
                parse_mode="HTML",
            )
    return True


# ---------------- PROMPT & GEMINI ---------------- #
def build_prompt_output(description: str) -> str:
    clean = description.strip() or "young person waving goodbye in warm golden hour light"
    return (
        f"Prompt: Cinematic candid photograph of {clean}, natural afternoon lighting, "
        "warm golden hour glow, realistic textures, shallow depth of field, captured on a 50mm lens."
    )


async def generate_photo_prompt(
    image_bytes: bytes,
    mime_type: str,
    caption: str,
    lang_code: str,
) -> str:
    lang_rule = LANG_PROMPTS.get(lang_code, LANG_PROMPTS["en"])
    if not gemini_client:
        return build_prompt_output(caption)

    prompt_req = (
        "Analyze this image and write a detailed, ready-to-use AI image generation prompt "
        "(subject, lighting, camera lens, mood, background, negative prompt). "
        f"Extra caption hint: {caption or 'none'}. "
        "Keep the prompt itself in clear English for image generators, and add a 1-line summary "
        f"following this language rule: {lang_rule}"
    )
    try:
        resp = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                prompt_req,
            ],
        )
        return (resp.text or "").strip() or build_prompt_output(caption)
    except Exception as exc:
        logger.error("Photo prompt error: %s", exc)
        return build_prompt_output(caption)


async def generate_gemini_reply(sess: Dict[str, Any], user_text: str) -> str:
    if sess["mode"] == "prompt":
        return build_prompt_output(user_text)

    role_key = sess["role"]
    role_label = ROLE_LABELS.get(role_key, "Callgirl")
    role_style = ROLE_STYLES.get(role_key, "Conversational companion")
    lang_code = sess.get("lang", DEFAULT_LANG)
    lang_rule = LANG_PROMPTS.get(lang_code, LANG_PROMPTS[DEFAULT_LANG])
    tone_rule = TONE_PRESETS.get(sess["tone"], TONE_PRESETS["bold"])

    strict_lang_lock = (
        f"CRITICAL LANGUAGE LOCK: {lang_rule} "
        f"Selected language code is '{lang_code}'. Do NOT reply in Hindi unless lang_code == 'hi'."
    )

    if sess["mode"] == "chat":
        system_inst = (
            f"You are {BOT_NAME}, a helpful, natural, friendly chat companion. "
            f"Keep replies concise and conversational. {strict_lang_lock}"
        )
    else:
        system_inst = (
            f"You are {BOT_NAME} playing the role of {role_label} ({role_style}). "
            f"{tone_rule} "
            "Add 1-2 natural emojis matching the role and mood, without overdoing it. "
            "Keep replies natural (1-4 sentences), never mention AI/bot/model, "
            f"and stay within safe non-explicit boundaries. {strict_lang_lock}"
        )

    history: List[str] = sess["history"]
    conversation = "\n".join(history[-8:] + [f"User: {user_text}"])

    if not gemini_client:
        return f"[{role_label}] GEMINI_API_KEY Railway Variables में सेट नहीं है।"

    try:
        resp = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=conversation,
            config=types.GenerateContentConfig(
                system_instruction=system_inst,
                temperature=0.85,
            ),
        )
        reply = (resp.text or "").strip()
        reply = re.sub(r"^\s*(AI|Assistant|Model)\s*:\s*", "", reply, flags=re.IGNORECASE).strip()
        return reply or "Hmm, एक बार फिर बोलिए?"
    except Exception as exc:
        logger.error("Gemini API error: %s", exc)
        return "अभी जवाब लाने में दिक्कत आ रही है, थोड़ी देर बाद फिर कोशिश करें।"


# ---------------- COMMANDS & CALLBACKS ---------------- #
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    sess = get_session(uid)
    header = format_status_header(uid, sess)
    await update.message.reply_text(
        f"{header}\n\nOptions चुनें:",
        reply_markup=main_menu_keyboard(),
    )


async def quota_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    sess = get_session(uid)
    if is_free_account(uid):
        status = "Free Account / Admin / Owner (Unlimited)"
    elif has_unlimited_chat(sess, uid):
        exp_str = datetime.fromtimestamp(sess["unlimited_until"], tz=timezone.utc).strftime("%Y-%m-%d")
        status = f"Monthly Unlimited (Auto-renewed till {exp_str} UTC)"
    else:
        status = (
            f"Daily Free: {sess['daily_used']}/{DAILY_FREE_LIMIT} used | "
            f"Extra Pack Credits: {sess['extra_credits']}"
        )
    await update.message.reply_text(f"Quota Status:\n{status}", reply_markup=stars_keyboard())


async def stars_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "Chat Packs:\n"
        "• 2 Stars = 200 Chats\n"
        "• 20 Stars = Unlimited Chats (30 Days, extends on next pay)\n"
        "• 3 Free Accounts / Admins / Owners = Unlimited",
        reply_markup=stars_keyboard(),
    )


async def langinfo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    uid = update.effective_user.id
    sess = get_session(uid)
    await update.message.reply_text(
        f"User ID: {uid}\n"
        f"Saved lang: {sess.get('lang')}\n"
        f"Mode: {sess.get('mode')}\n"
        f"Role: {sess.get('role')}\n"
        f"State file: {STATE_FILE}"
    )


async def sticker_id_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg:
        return
    if not msg.reply_to_message or not msg.reply_to_message.sticker:
        await msg.reply_text("किसी sticker के reply में /stickerid भेजें।")
        return
    await msg.reply_text(
        f"Sticker file_id:\n`{msg.reply_to_message.sticker.file_id}`",
        parse_mode="Markdown",
    )


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.from_user or not query.message:
        return
    await query.answer()

    uid = query.from_user.id
    sess = get_session(uid)
    data = query.data

    if data == "menu:home":
        sess["mode"] = "roleplay"
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}\n\nMain Menu:",
            reply_markup=main_menu_keyboard(),
        )
    elif data == "menu:chat":
        sess["mode"] = "chat"
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}\n\nChat mode active. अब कोई भी मैसेज भेजें।",
            reply_markup=main_menu_keyboard(),
        )
    elif data == "menu:prompt":
        sess["mode"] = "prompt"
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}\n\nPrompt mode active. Scene लिखें या photo भेजें।",
            reply_markup=main_menu_keyboard(),
        )
    elif data == "menu:roleplay":
        sess["mode"] = "roleplay"
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}",
            reply_markup=roleplay_keyboard(sess),
        )
    elif data == "menu:lang":
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}\n\nLanguage चुनें:",
            reply_markup=language_keyboard(sess),
        )
    elif data.startswith("gender:"):
        gender = data.split(":", 1)[1]
        sess["gender"] = gender
        sess["mode"] = "roleplay"
        valid_keys = [k for k, _ in ROLE_CATEGORIES[gender]]
        if sess["role"] not in valid_keys:
            sess["role"] = valid_keys[0]
        save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}",
            reply_markup=roleplay_keyboard(sess),
        )
    elif data.startswith("role:"):
        role_key = data.split(":", 1)[1]
        if role_key in ROLE_LABELS:
            sess["role"] = role_key
            sess["mode"] = "roleplay"
            sess["history"] = []
            save_state()
        await query.edit_message_text(
            f"{format_status_header(uid, sess)}",
            reply_markup=roleplay_keyboard(sess),
        )
    elif data.startswith("lang:"):
        lang_code = data.split(":", 1)[1].strip()
        if lang_code in LANG_LABELS:
            sess["lang"] = lang_code
            sess["history"] = []
            save_state()
            logger.info("User %s switched language to %s", uid, lang_code)
        try:
            await query.edit_message_text(
                f"{format_status_header(uid, sess)}\n\nLanguage set to: {LANG_LABELS.get(sess['lang'], sess['lang'])}",
                reply_markup=language_keyboard(sess),
            )
        except Exception:
            await query.message.reply_text(
                f"{format_status_header(uid, sess)}\n\nLanguage set to: {LANG_LABELS.get(sess['lang'], sess['lang'])}",
                reply_markup=language_keyboard(sess),
            )
    elif data == "buy:pack200":
        await context.bot.send_invoice(
            chat_id=query.message.chat_id,
            title="200 Chats Pack",
            description="200 roleplay/chat messages credit",
            payload="pack200",
            currency="XTR",
            prices=[LabeledPrice("200 Chats", 2)],
        )
    elif data == "buy:monthly":
        await context.bot.send_invoice(
            chat_id=query.message.chat_id,
            title="Monthly Unlimited Chat",
            description="Unlimited chats for 30 days (extends existing plan)",
            payload="monthly",
            currency="XTR",
            prices=[LabeledPrice("30 Days Unlimited", 20)],
        )


async def precheckout_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.pre_checkout_query:
        await update.pre_checkout_query.answer(ok=True)


async def successful_payment_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user or not update.message.successful_payment:
        return
    uid = update.effective_user.id
    sess = get_session(uid)
    payload = update.message.successful_payment.invoice_payload
    if payload == "pack200":
        sess["extra_credits"] += PACK_2_STARS_CHATS
        msg = f"✅ 200 chats added! Total extra credits: {sess['extra_credits']}"
    elif payload == "monthly":
        now = time.time()
        base = max(now, float(sess.get("unlimited_until", 0.0)))
        sess["unlimited_until"] = base + PACK_20_STARS_DAYS * 86400
        exp_str = datetime.fromtimestamp(sess["unlimited_until"], tz=timezone.utc).strftime("%Y-%m-%d")
        msg = f"✅ Monthly Unlimited renewed! Valid till {exp_str} (UTC)."
    else:
        msg = "✅ Payment received."
    save_state()
    await update.message.reply_text(msg)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    user = update.effective_user
    if not message or not user:
        return
    if await handle_link_violation(update, context):
        return

    image_bytes = None
    mime_type = "image/jpeg"

    if message.photo:
        largest = message.photo[-1]
        tg_file = await context.bot.get_file(largest.file_id)
        image_bytes = bytes(await tg_file.download_as_bytearray())
        caption = (message.caption or "").strip()
        user_text = caption or f"photo ({largest.width}x{largest.height})"
    elif message.sticker:
        user_text = f"[sticker {message.sticker.emoji or ''}]"
    elif message.text:
        user_text = message.text.strip()
    else:
        return

    sess = get_session(user.id)

    if sess["mode"] == "prompt":
        if image_bytes:
            reply = await generate_photo_prompt(
                image_bytes=image_bytes,
                mime_type=mime_type,
                caption=message.caption or "",
                lang_code=sess["lang"],
            )
        else:
            reply = build_prompt_output(user_text)
        await message.reply_text(reply)
        return

    allowed, _reason = consume_chat_quota(user.id)
    if not allowed:
        await message.reply_text(_reason, reply_markup=stars_keyboard())
        return

    emoji = pick_role_emoji(sess["role"], user_text)
    await try_react_emoji(message, emoji)

    reply = await generate_gemini_reply(sess, user_text)
    sess["history"].append(f"User: {user_text}")
    sess["history"].append(f"Assistant: {reply}")
    sess["history"] = sess["history"][-20:]
    save_state()

    await message.reply_text(reply)
    if sess["mode"] == "roleplay" and message.sticker:
        await maybe_send_role_sticker(update, sess["role"])


def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing!")
    load_state()

    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("quota", quota_cmd))
    app.add_handler(CommandHandler("stars", stars_cmd))
    app.add_handler(CommandHandler("langinfo", langinfo_cmd))
    app.add_handler(CommandHandler("stickerid", sticker_id_cmd))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_handler(PreCheckoutQueryHandler(precheckout_handler))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_handler))
    app.add_handler(
        MessageHandler(
            filters.PHOTO | filters.Sticker.ALL | (filters.TEXT & ~filters.COMMAND),
            handle_message,
        )
    )

    logger.info(
        "Bot started with model=%s, admins=%s, free_accounts=%s",
        GEMINI_MODEL,
        sorted(ADMIN_IDS),
        sorted(FREE_ACCOUNT_IDS),
    )
    app.run_polling()


if __name__ == "__main__":
    main()
