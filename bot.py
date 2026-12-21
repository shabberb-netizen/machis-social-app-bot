import io
import os
import requests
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

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

DEFAULT_MODE = "chat"
DEFAULT_ROLE = "Friendly mentor & story partner"
MAX_HISTORY_TURNS = 12


def mode_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("💬 Gemini Chat", callback_data="mode:chat"),
                InlineKeyboardButton("🎭 Roleplay", callback_data="mode:roleplay"),
            ],
            [
                InlineKeyboardButton("🎨 YoReSpot Image", callback_data="mode:image"),
                InlineKeyboardButton("🔄 Reset Role", callback_data="role:reset"),
            ],
        ]
    )


def get_mode(context: ContextTypes.DEFAULT_TYPE) -> str:
    return context.user_data.get("mode", DEFAULT_MODE)


def get_role(context: ContextTypes.DEFAULT_TYPE) -> str:
    return context.user_data.get("role", DEFAULT_ROLE)


def mode_label(mode: str, context: ContextTypes.DEFAULT_TYPE) -> str:
    if mode == "image":
        return "🎨 YoReSpot Image"
    if mode == "roleplay":
        return f"🎭 Roleplay ({get_role(context)[:35]})"
    return "💬 Gemini Chat"


def generate_yorespot_image(prompt: str) -> bytes | None:
    if not YORESPOT_API_KEY or not YORESPOT_API_URL:
        return None
    try:
        r = requests.post(
            YORESPOT_API_URL,
            headers={
                "Authorization": f"Bearer {YORESPOT_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"prompt": prompt},
            timeout=60,
        )
        print("YORESPOT STATUS:", r.status_code, "CT:", r.headers.get("Content-Type"), "BODY:", r.text[:250])
        r.raise_for_status()

        if "image/" in r.headers.get("Content-Type", "").lower():
            return r.content

        data = r.json()
        url = data.get("image_url") or data.get("url")
        if url:
            img = requests.get(url, timeout=60)
            img.raise_for_status()
            return img.content
    except Exception as exc:
        print(f"YoReSpot error: {exc}")
    return None


async def send_gemini_reply(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    prompt: str,
    *,
    roleplay: bool = False,
) -> None:
    if client is None:
        await update.message.reply_text("GEMINI_API_KEY सेट नहीं है।")
        return

    await update.message.chat.send_action("typing")

    if roleplay:
        role = get_role(context)
        history: list[dict[str, str]] = context.user_data.setdefault("rp_history", [])
        history.append({"role": "user", "text": prompt})
        history = history[-MAX_HISTORY_TURNS:]
        context.user_data["rp_history"] = history

        contents = [
            types.Content(
                role="user" if item["role"] == "user" else "model",
                parts=[types.Part.from_text(text=item["text"])],
            )
            for item in history
        ]
        instruction = (
            f"You are in an immersive roleplay session as: {role}. "
            "Stay in character naturally, use brief *action cues* when appropriate, "
            "keep responses engaging and safe, and reply in the user's language."
        )
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=instruction),
        )
        reply_text = (resp.text or "कोई जवाब नहीं मिला।").strip()
        history.append({"role": "assistant", "text": reply_text})
        context.user_data["rp_history"] = history[-MAX_HISTORY_TURNS:]
        await update.message.reply_text(reply_text)
        return

    resp = client.models.generate_content(
        model=TEXT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction="You are Machis, a helpful Telegram chat assistant."
        ),
    )
    await update.message.reply_text((resp.text or "कोई जवाब नहीं मिला।").strip())


async def send_image_reply(update: Update, prompt: str) -> None:
    await update.message.chat.send_action("upload_photo")
    img_bytes = generate_yorespot_image(prompt)
    if not img_bytes:
        await update.message.reply_text(
            "YoReSpot से इमेज नहीं बन पाई। Railway Logs में YORESPOT STATUS चेक करें।",
            reply_markup=mode_keyboard(),
        )
        return
    buf = io.BytesIO(img_bytes)
    buf.name = "yorespot.jpg"
    await update.message.reply_photo(photo=buf, caption=f"🎨 YoReSpot: {prompt[:120]}")


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    current = mode_label(get_mode(context), context)
    await update.message.reply_text(
        f"नमस्ते! वर्तमान मोड: {current}\n\n"
        "• 💬 Gemini Chat: सामान्य बातचीत और prompts\n"
        "• 🎭 Roleplay: कैरेक्टर/सीन के साथ रोलप्ले चैट\n"
        "• 🎨 YoReSpot Image: सिर्फ़ इमेज बनाना\n\n"
        "Commands: /mode, /role <character>, /reset_role, /chat <text>, /img <prompt>",
        reply_markup=mode_keyboard(),
    )


async def mode_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        f"वर्तमान मोड: {mode_label(get_mode(context), context)}\nनीचे से चुनें:",
        reply_markup=mode_keyboard(),
    )


async def role_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    role_text = " ".join(context.args).strip()
    if not role_text:
        await update.message.reply_text(
            f"मौजूदा रोल: {get_role(context)}\n"
            "बदलने के लिए लिखें: /role Detective in a rainy city"
        )
        return
    context.user_data["role"] = role_text
    context.user_data["mode"] = "roleplay"
    context.user_data["rp_history"] = []
    await update.message.reply_text(
        f"🎭 Roleplay सेट हो गया: {role_text}\nअब सीन शुरू करें!",
        reply_markup=mode_keyboard(),
    )


async def reset_role_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    context.user_data["role"] = DEFAULT_ROLE
    context.user_data["rp_history"] = []
    await update.message.reply_text(
        f"🔄 Roleplay रीसेट हो गया। डिफ़ॉल्ट रोल: {DEFAULT_ROLE}",
        reply_markup=mode_keyboard(),
    )


async def mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    if query.data == "role:reset":
        context.user_data["role"] = DEFAULT_ROLE
        context.user_data["rp_history"] = []
        await query.edit_message_text(
            f"🔄 Roleplay हिस्ट्री साफ़ कर दी गई है। रोल: {DEFAULT_ROLE}",
            reply_markup=mode_keyboard(),
        )
        return

    if query.data == "mode:chat":
        context.user_data["mode"] = "chat"
        msg = "मोड बदल गया: 💬 Gemini Chat\nअब सामान्य बातचीत होगी।"
    elif query.data == "mode:roleplay":
        context.user_data["mode"] = "roleplay"
        msg = (
            f"मोड बदल गया: 🎭 Roleplay\n"
            f"रोल: {get_role(context)}\n"
            "नया कैरेक्टर सेट करने के लिए /role <character> भेजें।"
        )
    else:
        context.user_data["mode"] = "image"
        msg = "मोड बदल गया: 🎨 YoReSpot Image\nअब आपके मैसेज से YoReSpot इमेज बनेगी।"

    await query.edit_message_text(msg, reply_markup=mode_keyboard())


async def chat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text("उपयोग: /chat I want image prompt for a puppy")
        return
    await send_gemini_reply(update, context, text, roleplay=False)


async def img_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await update.message.reply_text("उपयोग: /img cute puppy")
        return
    await send_image_reply(update, prompt)


async def handle_msg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if not text:
        return

    mode = get_mode(context)
    if mode == "image":
        await send_image_reply(update, text)
    elif mode == "roleplay":
        await send_gemini_reply(update, context, text, roleplay=True)
    else:
        await send_gemini_reply(update, context, text, roleplay=False)


def main() -> None:
    token = (os.getenv("TELEGRAM_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or TELEGRAM_TOKEN).strip()
    if not token:
        raise RuntimeError("TELEGRAM_TOKEN missing")
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("mode", mode_cmd))
    app.add_handler(CommandHandler("role", role_cmd))
    app.add_handler(CommandHandler("reset_role", reset_role_cmd))
    app.add_handler(CommandHandler("chat", chat_cmd))
    app.add_handler(CommandHandler("img", img_cmd))
    app.add_handler(CallbackQueryHandler(mode_callback, pattern=r"^(mode|role):"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_msg))
    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
