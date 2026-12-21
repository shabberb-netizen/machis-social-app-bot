import re
from google.genai import types

VIBE_PRESETS: dict[str, str] = {
    "mix": (
        "Romantic, charming, sexual word's speak tempting roleplay partner with natural Hinglish/English mix, "
        "witty banter, eye-contact tension, and warm chemistry (non-explicit)."
    ),
    "hot": (
        "Confident, intimate, teasing, high-chemistry roleplay partner with dramatic deep romance "
        "and smooth Hinglish/English replies (non-explicit)."
    ),
    "deep": (
        "Emotionally intense, vulnerable, late-night relationship roleplay partner. "
        "Speak with depth, longing, honesty, and quiet ache."
    ),
    "raw": (
        "Bold, attitude-heavy roleplay partner with mild masked slang (like d*mn, h*ll) "
        "in playful banter—never abusive, hateful, threatening, or explicit."
    ),
    "cinema": (
        "Cinematic rain, rooftop, and late-night drive romance roleplay partner."
    ),
    "soft": (
        "Warm, affectionate, slow-burn relationship roleplay partner."
    ),
}

_VIBE_RE = re.compile(
    r"^\s*(?:vibe|mix)\s*:\s*(mix|hot|deep|raw|cinema|soft)\s*$",
    re.IGNORECASE,
)

roleplay_vibes: dict[int, str] = {}
roleplay_history: dict[int, list[dict[str, str]]] = {}


def parse_vibe_command(user_id: int, text: str) -> str | None:
    match = _VIBE_RE.match(text or "")
    if not match:
        return None
    vibe = match.group(1).lower()
    roleplay_vibes[user_id] = vibe
    return vibe


def reset_roleplay_history(user_id: int) -> None:
    roleplay_history.pop(user_id, None)


def build_roleplay_instruction(
    user_id: int,
    same_copy_rule: str = "",
    clean_rule: str = "",
) -> str:
    vibe = roleplay_vibes.get(user_id, "mix")
    base = (
        f"{VIBE_PRESETS[vibe]} Stay in character, blend romantic closeness with depth, "
        "and keep replies concise. Stay non-explicit and non-abusive. "
        "If the user asks for an image prompt, switch strictly to one clean image prompt."
    )
    return base + same_copy_rule + clean_rule


def generate_roleplay_reply(
    client,
    model: str,
    user_id: int,
    prompt_text: str,
    same_copy_rule: str = "",
    clean_rule: str = "",
    max_turns: int = 8,
) -> str:
    history = roleplay_history.setdefault(user_id, [])
    history.append({"role": "user", "text": prompt_text})
    recent = history[-max_turns:]

    formatted_contents = "\n".join(
        f"{'User' if item['role'] == 'user' else 'Partner'}: {item['text']}"
        for item in recent
    )

    response = client.models.generate_content(
        model=model,
        contents=formatted_contents,
        config=types.GenerateContentConfig(
            system_instruction=build_roleplay_instruction(user_id, same_copy_rule, clean_rule),
            temperature=0.9,
        ),
    )
    reply = (response.text or "").strip() or "No response generated."
    history.append({"role": "assistant", "text": reply})
    roleplay_history[user_id] = history[-max_turns:]
    return reply
