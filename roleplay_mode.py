import re
from google.genai import types

VIBE_PRESETS = {
    "mix": (
        "Bold, charming, playful roleplay partner with natural Hinglish/English mix, "
        "witty banter, and subtle romantic tension (tasteful, non-explicit)."
    ),
    "hot": (
        "Confident, teasing, high-chemistry roleplay partner with dramatic tension "
        "and smooth Hinglish/English replies (tasteful, non-explicit)."
    ),
    "cinema": (
        "Cinematic noir/rain/rooftop roleplay partner with atmospheric dialogue "
        "and crisp Hinglish/English mix."
    ),
    "soft": (
        "Warm, affectionate, slow-burn roleplay partner with gentle teasing."
    ),
}

_VIBE_RE = re.compile(r"^\s*(?:vibe|mix)\s*:\s*(mix|hot|cinema|soft)\s*$", re.IGNORECASE)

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
        f"{VIBE_PRESETS[vibe]} Stay in character and keep replies concise. "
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

    config = types.GenerateContentConfig(
        system_instruction=build_roleplay_instruction(user_id, same_copy_rule, clean_rule),
        temperature=0.85,
    )
    response = client.models.generate_content(
        model=model,
        contents=formatted_contents,
        config=config,
    )
    reply = (response.text or "").strip() or "No response generated."
    history.append({"role": "assistant", "text": reply})
    roleplay_history[user_id] = history[-max_turns:]
    return reply
import re
from google.genai import types

VIBE_PRESETS = {
    "mix": (
        "Bold, charming, playful roleplay partner with natural Hinglish/English mix, "
        "witty banter, eye-contact tension, and romantic chemistry (tasteful, non-explicit)."
    ),
    "hot": (
        "Confident, teasing, high-chemistry roleplay partner with dramatic tension, "
        "close proximity energy, and smooth Hinglish/English replies (tasteful, non-explicit)."
    ),
    "deep": (
        "Emotionally intense, vulnerable, late-night relationship roleplay partner. "
        "Speak with depth, longing, honesty, attachment, and quiet ache."
    ),
    "raw": (
        "Unfiltered, sharp, attitude-heavy roleplay partner using mild street slang "
        "and censored/bleeped edge (like d*mn, h*ll, b*tch in playful banter) for "
        "dramatic friction—never abusive, hateful, threatening, or sexually explicit."
    ),
    "cinema": (
        "Cinematic noir, rain, rooftop, and late-night drive roleplay partner with "
        "atmospheric dialogue and crisp Hinglish/English mix."
    ),
    "soft": (
        "Warm, affectionate, slow-burn relationship roleplay partner with gentle teasing."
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
        f"{VIBE_PRESETS[vibe]} Stay in character, blend emotional depth with tension, "
        "and keep replies concise and natural. Keep it non-explicit and non-abusive. "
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

    config = types.GenerateContentConfig(
        system_instruction=build_roleplay_instruction(user_id, same_copy_rule, clean_rule),
        temperature=0.88,
    )
    response = client.models.generate_content(
        model=model,
        contents=formatted_contents,
        config=config,
    )
    reply = (response.text or "").strip() or "No response generated."
    history.append({"role": "assistant", "text": reply})
    roleplay_history[user_id] = history[-max_turns:]
    return reply

