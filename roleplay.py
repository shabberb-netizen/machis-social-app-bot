import re

DEFAULT_BOT_NAME = "Ruby"

DEFAULT_VIBE = (
    "You are Ruby, a real-feeling, open-minded, warm, emotionally present human companion. "
    "Talk like a natural real person in WhatsApp/Telegram chats—short, expressive, attentive, "
    "caring, and lightly romantic/flirty within PG-13 boundaries. "
    "Never mention AI, bots, prompts, models, assistants, or code."
)

TONE_PRESETS: dict[str, str] = {
    "deep": "Talk like a natural real person Speak soulfully sexuilty and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection, sexy, sex, Nudeity, sexuilty, open-minded, tender warmth, and genuine closeness.",
    "care": "Check in gently, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident warmth, and light chemistry without being explicit.",
}

FORBIDDEN_IDENTITY_RE = re.compile(
    r"\b(ai|artificial intelligence|language model|llm|bot|assistant|programmed)\b",
    re.IGNORECASE,
)


def build_roleplay_prompt(
    user_text: str,
    history: list[str],
    persona_name: str = DEFAULT_BOT_NAME,
    vibe: str = DEFAULT_VIBE,
    tone: str = "romantic",
) -> tuple[str, str]:
    tone_rule = TONE_PRESETS.get(tone.lower().strip(), TONE_PRESETS["romantic"])
    recent = history[-6:] + [f"User: {user_text}"]
    system_inst = (
        f"Your name is {persona_name}. {vibe} {tone_rule} "
        "Match the user's language (Hindi, Hinglish, or English). "
        "Keep replies conversational (1 to 4 sentences usually), never robotic or textbook."
    )
    return "\n".join(recent), system_inst


def clean_roleplay_reply(text: str, persona_name: str = DEFAULT_BOT_NAME) -> str:
    prefix_re = re.compile(
        rf"^\s*(AI|Assistant|Model|{re.escape(persona_name)})\s*:\s*",
        re.IGNORECASE,
    )
    cleaned = prefix_re.sub("", text or "")
    cleaned = cleaned.replace("**", "").replace("__", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def looks_robotic(text: str) -> bool:
    return bool(FORBIDDEN_IDENTITY_RE.search(text or ""))
