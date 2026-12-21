import io
import os
import re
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

try:
    from chat import (
        CLEAN_PLAIN_TEXT_RULE,
        IMAGE_PROMPT_INTENT_RE,
        clean_telegram_text,
        fetch_daily_news,
        generate_chat_or_prompt_reply,
    )
except Exception as exc:
    print(f"Warning: chat.py missing ({exc}), using inline fallback.")

    IMAGE_PROMPT_INTENT_RE = re.compile(
        r"\b(prompt|image|img|wallpaper|poster|photo|saree|sare)\b",
        re.IGNORECASE,
    )
    CLEAN_PLAIN_TEXT_RULE = (
        " Output plain text only. Never use **, ***, ###, ---, > blockquotes, "
        "or --ar flags. Do not add intros, outros, or roleplay offers."
    )

    def clean_telegram_text(text: str) -> str:
        text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
        text = text.replace("**", "").replace("__", "")
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def generate_chat_or_prompt_reply(
        client, model: str, prompt_text: str, state: str, same_copy_rule: str = ""
    ) -> tuple[str, bool]:
        wants_image_prompt = bool(IMAGE_PROMPT_INTENT_RE.search(prompt_text))
        is_prompt_mode = state == "prompt_port" or (state == "roleplay" and wants_image_prompt)
        base = (
            "Return one clean, ready-to-use AI image generation prompt. "
            "Treat 'sare' or 'saree' as a traditional Indian saree, not a sci-fi species."
            if is_prompt_mode
            else "You are a helpful assistant. Treat 'sare' or 'saree' as an Indian saree."
        )
        response = client.models.generate_content(
            model=model,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=base + same_copy_rule + CLEAN_PLAIN_TEXT_RULE
            ),
        )
        return clean_telegram_text(response.text or "") or "No response generated.", is_prompt_mode

    def fetch_daily_news(
        client, model: str, news_api_key: str = "", topic: str = "India & world"
    ) -> str:
        if client is None:
            return "News service unavailable."
        response = client.models.generate_content(
            model=model,
            contents=f"Topic: {topic}. Share 5 concise daily news bullets.",
            config=types.GenerateContentConfig(
                system_instruction="Summarize into 5 short plain-text bullets." + CLEAN_PLAIN_TEXT_RULE
            ),
        )
        return clean_telegram_text(response.text or "") or "No news available."

try:
    from images_prompt_a_to_z import expand_prompt_codes as _external_expand
except Exception as exc:
    print(f"Warning: images_prompt_a_to_z import failed ({exc}).")
    _external_expand = None

try:
    from roleplay_mode import (
        generate_roleplay_reply,
        parse_vibe_command,
        reset_roleplay_history,
    )
except Exception as exc:
    print(f"Warning: roleplay_mode import failed: {exc}")
    generate_roleplay_reply = None
    parse_vibe_command = None
    reset_roleplay_history = lambda _uid: None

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
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "").strip()

YORESPOT_API_KEY = os.getenv("YORESPOT_API_KEY", "").strip()
YORESPOT_API_URL = os.getenv("YORESPOT_API_URL", "").strip()

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002").strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

user_states: dict[int, str] = {}
user_last_prompts: dict[int, str] = {}

_FALLBACK_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)

YORESPOT_ROUTE_PATTERN = re.compile(
    r"\b(swap|swappy|faceswap|face[-\s]?swap|big|large|huge|upscale|hd|4k|high[-\s]?res(?:olution)?|poster|banner|wallpaper|widescreen|panorama|panoramic)\b",
    re.IGNORECASE,
)

SAME_COPY_RE = re.compile(
    r"\b(same\s*copy|100\s*%\s*copy|exact\s*copy|identical|image\s*1.*image\s*2|same\s*prompt|lock100)\b",
    re.IGNORECASE,
)

SAME_COPY_RULE = (
    " CRITICAL CONSISTENCY LOCK: Output ONE identical image generation prompt "
    "meant to produce Image 1 and Image 2 as an exact 100% copy of each other. "
    "Lock subject identity, face, hair, expression, outfit, colors, pose, lens, "
    "lighting, shadows, background, and framing. No Option 1/Option 2."
)


def expand_text(text: str) -> str:
    if _external_expand is not None:
        try:
            return _external_expand(text)
        except Exception as exc:
            print(f"expand_prompt_codes runtime error: {exc}")
    return _FALLBACK_CODE_RE.sub(lambda m: m.group(0).upper(), text)


def is_yorespot_prompt(prompt: str) -> bool:
    return bool(YORESPOT_ROUTE_PATTERN.search(prompt))


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    user_id = update.effective_user.id
    user_states.setdefault(user_id, "chatting")

    keyboard = [
        [InlineKeyboardButton("Prompt Port", callback_data="menu_prompt")],
        [InlineKeyboardButton("Image Creations", callback_data="menu_image")],
        [InlineKeyboardButton("Roleplay", callback_data="menu_roleplay")],
        [InlineKeyboardButton("Chatting", callback_data="menu_chat")],
    ]
    await update.message.reply_text(
        "Welcome! Choose a mode (use /news for daily news):",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    topic = " ".join(context.args).strip() or "India & world"
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    summary = fetch_daily_news(client, TEXT_MODEL, NEWS_API_KEY, topic)
    await update.message.reply_text(summary[:4000])


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "menu_roleplay":
        reset_roleplay_history(user_id)

    mode_map = {
        "menu_prompt": ("prompt_port", "Prompt Port active. Send your prompt or codes."),
        "menu_image": ("image_creator", "Image Creations active. Send an image prompt."),
        "menu_roleplay": ("roleplay", "Roleplay active. Try vibe: mix | hot | deep | raw"),
        "menu_chat": ("chatting", "Chatting active. Ask anything."),
    }
    state, msg = mode_map.get(data, ("chatting", "Chatting active. Ask anything."))
    user_states[user_id] = state
    await query.edit_message_text(msg)


async def img_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    raw_prompt = " ".join(context.args).strip()
    if not raw_prompt:
        await update.message.reply_text("Usage: /img <prompt>")
        return
    await send_generated_image(update, context, expand_text(raw_prompt))


def generate_yorespot_image(prompt: str) -> bytes | None:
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
        if "image/" in resp.headers.get("Content-Type", "").lower():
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


def generate_gemini_image(prompt: str) -> bytes | None:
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


def route_image_generation(prompt: str) -> tuple[bytes | None, str]:
    if is_yorespot_prompt(prompt):
        return generate_yorespot_image(prompt), "YoReSpot"
    return generate_gemini_image(prompt), "Gemini"


async def send_generated_image(
    update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str
) -> None:
    if not update.message:
        return
    use_yorespot = is_yorespot_prompt(prompt)
    if use_yorespot and (not YORESPOT_API_KEY or not YORESPOT_API_URL):
        await update.message.reply_text("YORESPOT_API_KEY or YORESPOT_API_URL is missing.")
        return
    if not use_yorespot and client is None:
        await update.message.reply_text("GEMINI_API_KEY is missing.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="upload_photo")
    image_bytes, provider = route_image_generation(prompt)
    if not image_bytes:
        await update.message.reply_text(f"Image generation failed via {provider}.")
        return

    stream = io.BytesIO(image_bytes)
    stream.name = "image.jpg"
    await update.message.reply_photo(photo=stream, caption=f"Generated via {provider}.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    raw_text = update.message.text.strip()
    if not raw_text:
        return

    user_id = update.effective_user.id
    current_state = user_states.get(user_id, "chatting")
    expanded_text = expand_text(raw_text)
    wants_same_copy = bool(SAME_COPY_RE.search(expanded_text))
    last_prompt = user_last_prompts.get(user_id, "")

    effective_input = expanded_text
    if wants_same_copy and last_prompt:
        effective_input = (
            f"Reuse this exact base prompt verbatim without changing details: {last_prompt}\n"
            f"User request: {expanded_text}"
        )

    try:
        if current_state == "image_creator":
            await send_generated_image(update, context, effective_input)
            return

        if current_state == "roleplay" and parse_vibe_command is not None:
            vibe = parse_vibe_command(user_id, raw_text)
            if vibe:
                await update.message.reply_text(f"Roleplay vibe set to: {vibe}")
                return

        wants_image_prompt = bool(IMAGE_PROMPT_INTENT_RE.search(effective_input))
        if (
            current_state == "roleplay"
            and not wants_image_prompt
            and generate_roleplay_reply is not None
            and client is not None
        ):
            await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
            reply = generate_roleplay_reply(
                client,
                TEXT_MODEL,
                user_id,
                effective_input,
                same_copy_rule=SAME_COPY_RULE if wants_same_copy else "",
                clean_rule=CLEAN_PLAIN_TEXT_RULE,
            )
            await update.message.reply_text(clean_telegram_text(reply)[:4000])
            return

        if client is None:
            await update.message.reply_text("GEMINI_API_KEY is missing.")
            return

        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
        reply_text, is_prompt_mode = generate_chat_or_prompt_reply(
            client,
            TEXT_MODEL,
            effective_input,
            current_state,
            same_copy_rule=SAME_COPY_RULE if wants_same_copy else "",
        )
        if is_prompt_mode:
            user_last_prompts[user_id] = reply_text
        await update.message.reply_text(reply_text[:4000])
    except Exception as exc:
        await update.message.reply_text(f"Error: {str(exc)[:300]}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    err = context.error
    if err and "Conflict" in str(err):
        print("Polling conflict: another bot instance is using TELEGRAM_TOKEN.")
        return
    print(f"Bot error: {err}")


def main() -> None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN missing")

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("news", news_command))
    app.add_handler(CommandHandler("img", img_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
