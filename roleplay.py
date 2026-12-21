from google import genai
from google.genai import types
from telegram import Update
from telegram.ext import ContextTypes

MAX_HISTORY_TURNS = 12
DEFAULT_ROLE = "Friendly mentor & story partner"

try:
    from chat import (
        CLEAN_PLAIN_TEXT_RULE,
        clean_telegram_text,
        generate_chat_reply,
    )
except Exception as exc:
    print(f"Warning: chat import failed ({exc}), using Gemini fallback.")

    CLEAN_PLAIN_TEXT_RULE = " Output plain text only. Never use **, ###, ---, or >."

    def clean_telegram_text(text: str) -> str:
        return (text or "").replace("**", "").replace("__", "").strip()

    def generate_chat_reply(client, model: str, prompt_text: str, mode: str, extra_rule: str = "") -> str:
        if client is None:
            return "GEMINI_API_KEY missing hai Railway Variables mein."
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt_text,
                config=types.GenerateContentConfig(
                    system_instruction="You are a helpful AI chat assistant." + extra_rule + CLEAN_PLAIN_TEXT_RULE
                ),
            )
            return clean_telegram_text(resp.text or "") or "No response generated."
        except Exception as e:
            return f"Chat API error: {e}"

def create_gemini_client(api_key: str):
    return genai.Client(api_key=api_key) if api_key else None


def get_role(context: ContextTypes.DEFAULT_TYPE) -> str:
    return context.user_data.get("role", DEFAULT_ROLE)


def reset_role(context: ContextTypes.DEFAULT_TYPE) -> str:
    context.user_data["role"] = DEFAULT_ROLE
    context.user_data["rp_history"] = []
    return DEFAULT_ROLE


def generate_roleplay_reply(
    client,
    model: str,
    role: str,
    history: list[dict],
    prompt: str,
) -> str:
    if client is None:
        return "GEMINI_API_KEY सेट नहीं है।"

    history.append({"role": "user", "text": prompt})
    trimmed = history[-MAX_HISTORY_TURNS:]

    contents = [
        types.Content(
            role="user" if item["role"] == "user" else "model",
            parts=[types.Part.from_text(text=item["text"])],
        )
        for item in trimmed
    ]

    instruction = (
        f"You are in an immersive roleplay session as: {role}. "
        "Stay in character naturally, use brief *action cues* when appropriate, "
        "keep responses engaging and safe, and reply in the user's language."
    )

    resp = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=instruction),
    )

    reply = (resp.text or "कोई जवाब नहीं मिला।").strip()
    trimmed.append({"role": "assistant", "text": reply})
    history[:] = trimmed[-MAX_HISTORY_TURNS:]
    return reply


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
    await update.message.reply_text(f"🎭 Roleplay सेट हो गया: {role_text}")


async def reset_role_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    role = reset_role(context)
    await update.message.reply_text(f"🔄 Roleplay रीसेट हो गया। डिफ़ॉल्ट रोल: {role}")
