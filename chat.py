import re
from google.genai import types

try:
    from chat import (
        CLEAN_PLAIN_TEXT_RULE,
        clean_telegram_text,
        generate_chat_reply,
    )
except Exception as exc:
    print(f"Warning: chat import failed ({exc}), using inline fallback.")

    CLEAN_PLAIN_TEXT_RULE = (
        " Output plain text only. Never use **, ***, ###, ---, > blockquotes, or --ar flags."
    )

    def clean_telegram_text(text: str) -> str:
        text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text or "", flags=re.MULTILINE)
        text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
        text = text.replace("**", "").replace("__", "")
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def generate_chat_reply(
        client, model: str, prompt_text: str, mode: str, extra_rule: str = ""
    ) -> str:
        if client is None:
            return "GEMINI_API_KEY missing."
        if mode == "prompt_port":
            sys_inst = (
                "Output one clean, ready-to-use image generation prompt. "
                "Treat 'sare' or 'saree' as a traditional Indian saree."
                + extra_rule
                + CLEAN_PLAIN_TEXT_RULE
            )
        elif mode == "image_edit":
            sys_inst = (
                "Output one concise image-editing instruction preserving subject identity."
                + extra_rule
                + CLEAN_PLAIN_TEXT_RULE
            )
        else:
            sys_inst = (
                "You are a helpful AI chat assistant."
                + extra_rule
                + CLEAN_PLAIN_TEXT_RULE
            )
        resp = client.models.generate_content(
            model=model,
            contents=prompt_text,
            config=types.GenerateContentConfig(system_instruction=sys_inst),
        )
        return clean_telegram_text(resp.text or "") or "No response generated."
