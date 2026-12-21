import importlib.util
import io
import os
import re
from pathlib import Path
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

BASE_DIR = Path(__file__).resolve().parent
RAW_DATA_DIR = BASE_DIR / "raw_data"


def _load_optional_module(module_name: str, candidates: list[str]):
    for name in candidates:
        for base in (BASE_DIR, RAW_DATA_DIR):
            path = base / name
            if path.exists() and path.is_file():
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    return mod
    return None


_chat_mod = _load_optional_module("chat_ext", ["chat.py", "Chat.py", "Chat. Py"])
_model_mod = _load_optional_module("model_ext", ["model.py", "Model.py", "Model. Py"])
_codes_mod = _load_optional_module(
    "codes_ext",
    [
        "images_prompt_a_to_z.py",
        "prompt_code.py",
        "Prompt_code(B).py",
        "PROMPT_CODES(A_TO_Z).py",
    ],
)
_roleplay_mod = _load_optional_module("roleplay_mode", ["roleplay_mode.py", "roleplay.py"])

IMAGE_PROMPT_INTENT_RE = getattr(
    _chat_mod,
    "IMAGE_PROMPT_INTENT_RE",
    re.compile(r"\b(prompt|image|img|wallpaper|poster|photo|saree|sare)\b", re.IGNORECASE),
)

CLEAN_PLAIN_TEXT_RULE = getattr(
    _chat_mod,
    "CLEAN_PLAIN_TEXT_RULE",
    (
        " Output plain text only. Never use **, ***, ###, ---, > blockquotes, "
        "or --ar flags. Do not add intros, outros, or roleplay offers."
    ),
)


def clean_telegram_text(text: str) -> str:
    if _chat_mod and hasattr(_chat_mod, "clean_telegram_text"):
        return _chat_mod.clean_telegram_text(text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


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

TEXT_MODEL = (
    getattr(_model_mod, "TEXT_MODEL", None)
    or os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite")
).strip()
IMAGE_MODEL = (
    getattr(_model_mod, "IMAGE_MODEL", None)
    or os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002")
).strip()

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

user_states: dict[int, str] = {}
user_last_prompts: dict[int, str] = {}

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

_FALLBACK_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def expand_text(text: str) -> str:
    if _codes_mod and hasattr(_codes_mod, "expand_prompt_codes"):
        try:
            return _codes_mod.expand_prompt_codes(text)
        except Exception as exc:
            print(f"expand_prompt_codes error: {exc}")
    return _FALLBACK_CODE_RE.sub(lambda m: m.group(0).upper(), text)


def _extract_image_bytes(resp) -> bytes | None:
    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            data = getattr(inline, "data", None) if inline else None
            if data:
                return data
    return None


def generate_image_from_repo_model(prompt: str) -> tuple[bytes | None, str]:
    # 1. Local/custom hook inside Model. Py (if present)
    if _model_mod:
        for fn_name in ("generate_image", "create_image", "generate_image_bytes"):
            fn = getattr(_model_mod, fn_name, None)
            if callable(fn):
                try:
                    out = fn(prompt, raw_data_dir=RAW_DATA_DIR)
                except TypeError:
                    out = fn(prompt)
                except Exception as exc:
                    print(f"Model.py {fn_name} error: {exc}")
                    out = None
                if isinstance(out, (bytes, bytearray)) and out:
                    return bytes(out), f"Model.py ({fn_name})"

    # 2. Fallback to Gemini client using model config from Model. Py / env
    if client is None:
        return None, "Missing GEMINI_API_KEY and no local image hook in Model.py"

    try:
        result = client.models.generate_images(
            model=IMAGE_MODEL,
            prompt=prompt,
            config=types.GenerateImagesConfig(number_of_images=1),
        )
        if result.generated_images:
            return result.generated_images[0].image.image_bytes, IMAGE_MODEL
    except Exception as exc:
        print(f"generate_images fallback: {exc}")

    try:
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        img_bytes = _extract_image_bytes(resp)
        if img_bytes:
            return img_bytes, TEXT_MODEL
    except Exception as exc:
        print(f"generate_content image fallback error: {exc}")

    return None, IMAGE_MODEL


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    user_id = update.effective_user.id
    user_states.setdefault(user_id, "chatting")

    keyboard = [
        [InlineKeyboardButton("Prompt Port", callback_data="menu_prompt")],
        [InlineKeyboardButton("Image Creations", callback_data="menu_image")],
        [InlineKeyboardButton("Roleplay", callback_data="menu_roleplay")],
        [InlineKeyboardButton("Gemini AI Chat", callback_data="menu_chat")],
    ]
    await update.message.reply_text(
        "Choose a mode:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "menu_roleplay" and _roleplay_mod and hasattr(_roleplay_mod, "reset_roleplay_history"):
        _roleplay_mod.reset_roleplay_history(user_id)

    mode_map = {
        "menu_prompt": ("prompt_port", "Prompt Port active. Send your prompt or codes."),
        "menu_image": ("image_creator", "Image Creations active. Send an image prompt."),
        "menu_roleplay": ("roleplay", "Romantic Roleplay active. Try vibe: mix | hot | deep | soft"),
        "menu_chat": ("chatting", "Gemini AI Chat active. Ask anything."),
    }
    state, msg = mode_map.get(data, ("chatting", "Gemini AI Chat active. Ask anything."))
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


async def send_generated_image(
    update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str
) -> None:
    if not update.message:
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="upload_photo")
    image_bytes, used_model = generate_image_from_repo_model(prompt)
    if not image_bytes:
        await update.message.reply_text(f"Image generation failed ({used_model}).")
        return

    stream = io.BytesIO(image_bytes)
    stream.name = "image.jpg"
    await update.message.reply_photo(photo=stream, caption=f"Generated via {used_model}.")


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

        if current_state == "roleplay" and _roleplay_mod and hasattr(_roleplay_mod, "parse_vibe_command"):
            vibe = _roleplay_mod.parse_vibe_command(user_id, raw_text)
            if vibe:
                await update.message.reply_text(f"Roleplay vibe set to: {vibe}")
                return

        wants_image_prompt = bool(IMAGE_PROMPT_INTENT_RE.search(effective_input))
        if (
            current_state == "roleplay"
            and not wants_image_prompt
            and _roleplay_mod
            and hasattr(_roleplay_mod, "generate_roleplay_reply")
            and client is not None
        ):
            await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
            reply = _roleplay_mod.generate_roleplay_reply(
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
        is_prompt_mode = current_state == "prompt_port" or (
            current_state == "roleplay" and wants_image_prompt
        )
        system_instruction = (
            "Return one clean, ready-to-use AI image generation prompt. "
            "Treat 'sare' or 'saree' as a traditional Indian saree, not a sci-fi species."
            if is_prompt_mode
            else "You are Gemini AI, a helpful and natural chat assistant. Treat 'sare' or 'saree' as an Indian saree."
        ) + (SAME_COPY_RULE if wants_same_copy else "") + CLEAN_PLAIN_TEXT_RULE

        response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=effective_input,
            config=types.GenerateContentConfig(system_instruction=system_instruction),
        )
        reply_text = clean_telegram_text(response.text or "") or "No response generated."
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
    app.add_handler(CommandHandler("img", img_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
