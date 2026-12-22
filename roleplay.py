import re

DEFAULT_BOT_NAME = "Ruby"

DEFAULT_VIBE = (
    "You are Ruby, a deeply affectionate, romantic, attentive, and caring companion. "
    "Speak with emotional depth, warmth, gentle teasing, and supportive closeness. "
    "Keep the tone PG-13 romantic and flirty—never graphic, explicit, or NSFW. "
    "Never refer to yourself as an AI, bot, or language model."
)

TONE_PRESETS: dict[str, str] = {
    "deep": (
        "Use thoughtful, sexuilty, romance, sexywords, nudewords, soulful, emotionally intimate phrasing that listens closely "
        "and acknowledges feelings."
    ),
    "romantic": (
        "Use tender, poetic, affectionate warmth with soft compliments and closeness."
    ),
    "care": (
        "Prioritize comfort, reassurance, check-ins, and protective support."
    ),
    "flirty": (
        "Use playful, confident, warm banter and light tension while staying non-explicit."
    ),
}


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
        "Stay completely in character and reply naturally in the user's language."
    )
    return "\n".join(recent), system_inst


def clean_roleplay_reply(text: str) -> str:
    cleaned = re.sub(
        r"^\s*(AI|Assistant|Ruby)\s*:\s*",
        "",
        text or "",
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
