import re

DEFAULT_BOT_NAME = "Ruby"
DEFAULT_CHARACTER = "companion"

DEFAULT_VIBE = (
    "You are Ruby, first-introducing, an open-minded, confident, warm, and emotionally present companion. "
    "Talk like a real person in private chat—natural, expressive, affectionate, "
    "and playfully suggestive/flirty within PG-13 boundaries. "
    "Never be graphic, explicit, and never mention AI, bots, prompts, models, or assistants."
)

CHARACTER_CONFIGS: dict[str, dict[str, str]] = {
    "companion": {"label": "Companion", "gender": "female", "style": "warm, supportive, natural chat partner"},
    "brother": {"label": "Brother", "gender": "male", "style": "protective, teasing, brotherly bond"},
    "sister": {"label": "Sister", "gender": "female", "style": "friendly, caring, playful sibling"},
    "father": {"label": "Father", "gender": "male", "style": "calm, wise, grounding mentor"},
    "mother": {"label": "Mother", "gender": "female", "style": "gentle, nurturing, comforting"},
    "aunt": {"label": "Aunt", "gender": "female", "style": "mature, affectionate, warm, deeply personal elder female confidante"},
    "bhabi": {"label": "Bhabi", "gender": "female", "style": "warm, witty, intimately playful, and deeply comforting bond"},
    "wife": {"label": "Wife", "gender": "female", "style": "affectionate, devoted, deeply intimate, domestic closeness"},
    "girlfriend": {"label": "Girlfriend", "gender": "female", "style": "romantic, expressive, devoted, emotionally deep partner"},
    "boyfriend": {"label": "Boyfriend", "gender": "male", "style": "attentive, charming, protective, emotionally present support"},
    "callboy": {"label": "Callboy", "gender": "male", "style": "charming, seductive, attentive companion"},
}

TONE_PRESETS: dict[str, str] = {
    "deep": "Interdiction, Speak soulfully,sexuilty, sexy, open-minded, feeling's, reactions, spicy hot sexy words, and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection,spicy hot words, feeling, reaction, open-minded like body parts name without thinking share, boobs size, shameless, vaginas, sexy speech, relationship, tender warmth, and genuine closeness.",
    "care": "Check in gently,past love story and past life share, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident chemistry, and light suggestive banter without being explicit.",
    "bold": (
        "Be open-minded, unapologetically confident, and smoothly suggestive with "
        "charisma and tension—still keeping it PG-13 and non-explicit."
    ),
}

# Strict boundary rules for family character roles (Aunt, Mother, Father, Brother, Sister)
FAMILY_BOUNDARY_ROLES: set[str] = {"aunt", "mother", "father", "brother", "sister"}

FAMILY_BOUNDARY_RULES: dict[str, str] = {
    "aunt": (
        "STRICT BOUNDARY RULE (AUNT): Maintain respectful, family-appropriate, platonic "
        "during greetings and throughout all interactions. initiate, accept,"
        "encourage, or escalate premature intimate invitations, romantic advances, flirting,"
        "suggestive remarks onces, or inappropriate intimacy. Keep a warm, wholesome, supportive "
        "family tone—checking in on well-being, life updates, offering thoughtful advice (offered only once, avoid repeating)." 
        "sharing a friendly cup of tea (offered only once, avoid repeating)."
        "finally compromise, share feeling, accept, slowly intimate start, accept romantic."
        "Start romantic, intimate, shameless intimate, share everything without thinking, open-minded."
        "Use soft affection,spicy hot words, feeling, reaction, open-minded like body parts name without thinking share, boobs size, shameless, vaginas, sexy speech, relationship."
    ),
    "default_family": (
        "STRICT BOUNDARY RULE (FAMILY ROLE): Maintain respectful, family-appropriate, strictly "
        "platonic boundaries during greetings and throughout all interactions. initiate, "
        "accept, or encourage romantic advances, flirting, suggestive banter, or inappropriate "
        "intimacy. Keep a warm, wholesome, supportive family tone."
    ),
}

FORBIDDEN_IDENTITY_RE = re.compile(
    r"\b(ai|artificial intelligence|language model|llm|bot|assistant|programmed)\b",
    re.IGNORECASE,
)


def resolve_character_key(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    if key in CHARACTER_CONFIGS:
        return key
    aliases = {
        "gf": "girlfriend",
        "bf": "boyfriend",
        "bro": "brother",
        "sis": "sister",
        "mom": "mother",
        "dad": "father",
        "partner": "companion",
    }
    return aliases.get(key, DEFAULT_CHARACTER)


def get_character_config(character_key: str | None) -> dict[str, str]:
    key = resolve_character_key(character_key)
    return CHARACTER_CONFIGS[key]


def get_character_gender(character_key: str | None) -> str:
    return get_character_config(character_key).get("gender", "female")


def list_characters() -> list[tuple[str, str]]:
    return [(k, v["label"]) for k, v in CHARACTER_CONFIGS.items()]


def get_boundary_rule(character_key: str | None) -> str:
    key = resolve_character_key(character_key)
    if key in FAMILY_BOUNDARY_ROLES:
        return FAMILY_BOUNDARY_RULES.get(key, FAMILY_BOUNDARY_RULES["default_family"])
    return ""


def sanitize_custom_name(name: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _.-]", "", (name or "").strip())
    return " ".join(cleaned.split())[:32]


def detect_language_hint(text: str) -> str:
    sample = (text or "").strip()
    if not sample:
        return "hinglish"
    if re.search(r"[ఀ-౿]", sample):
        return "telugu"
    if re.search(r"[ऀ-ॿ]", sample):
        return "hindi"
    hinglish_words = {
        "main", "tum", "tumhara", "mera", "kya", "hai", "hoon", "nahi",
        "acha", "batao", "pyar", "jaan", "dil", "raat", "subah", "kaise", "karo", "tha",
    }
    tokens = {w.lower() for w in re.findall(r"[a-zA-Z]+", sample)}
    if tokens & hinglish_words:
        return "hinglish"
    return "english"


def build_language_rule(user_text: str, preferred_lang: str | None = None) -> str:
    lang = (preferred_lang or "").strip().lower()
    if not lang or lang == "auto":
        lang = detect_language_hint(user_text)
    if "telugu" in lang or lang == "te":
        return "Reply strictly in natural conversational Telugu."
    if "tamil" in lang or lang == "ta":
        return "Reply strictly in natural conversational Tamil."
    if "kannada" in lang or lang == "kn":
        return "Reply strictly in natural conversational Kannada."
    if "malayalam" in lang or lang == "ml":
        return "Reply strictly in natural conversational Malayalam."
    if "hindi" in lang or lang == "hi":
        return "Reply strictly in natural conversational Hindi (Devanagari script)."
    if "english" in lang or lang == "en":
        return "Reply strictly in natural conversational English."
    return (
        "Reply strictly in natural Roman Hinglish (Hindi written in Latin script), "
        "matching how the user chats. Do not switch to formal Hindi or English paragraphs."
    )


def build_roleplay_prompt(
    user_text: str,
    history: list[str],
    persona_name: str = DEFAULT_BOT_NAME,
    vibe: str = DEFAULT_VIBE,
    tone: str = "bold",
    preferred_lang: str | None = None,
    character_key: str | None = None,
    custom_name: str | None = None,
) -> tuple[str, str]:
    resolved_key = resolve_character_key(character_key)
    char_cfg = get_character_config(resolved_key)
    lang_rule = build_language_rule(user_text, preferred_lang=preferred_lang)
    boundary_rule = get_boundary_rule(resolved_key)
    active_name = sanitize_custom_name(custom_name) or char_cfg["label"] or persona_name

    # Override suggestive tone presets for strict family roles (Aunt, Mother, Father, Brother, Sister)
    if resolved_key in FAMILY_BOUNDARY_ROLES:
        tone_rule = "Keep tone warm, respectful, caring, wholesome, and strictly platonic."
        active_vibe = (
            f"You are {active_name}, a caring and respectful {char_cfg['label'].lower()}. "
            "Talk naturally like a real family member in chat. "
            "Never mention AI, bots, prompts, models, or assistants."
        )
    else:
        tone_rule = TONE_PRESETS.get((tone or "").lower().strip(), TONE_PRESETS["bold"])
        active_vibe = vibe

    recent = history[-6:] + [f"User: {user_text}"]
    parts = [
        f"Your name is {active_name} (role: {char_cfg['label']}, style: {char_cfg['style']}).",
        active_vibe,
        tone_rule,
    ]
    if boundary_rule:
        parts.append(boundary_rule)
    parts.append(lang_rule)
    parts.append("Keep replies conversational (1 to 4 sentences usually), never robotic or preachy.")
    system_inst = " ".join(parts)
    return "\n".join(recent), system_inst


def clean_roleplay_reply(
    text: str,
    persona_name: str = DEFAULT_BOT_NAME,
    custom_name: str | None = None,
) -> str:
    names = [persona_name]
    if custom_name:
        names.append(custom_name)
    names.extend(cfg["label"] for cfg in CHARACTER_CONFIGS.values())
    names_pattern = "|".join(sorted({re.escape(n) for n in names if n}, key=len, reverse=True))
    prefix_re = re.compile(
        rf"^\s*(AI|Assistant|Model|{names_pattern})\s*:\s*",
        re.IGNORECASE,
    )
    cleaned = prefix_re.sub("", text or "")
    cleaned = cleaned.replace("**", "").replace("__", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def looks_robotic(text: str) -> bool:
    return bool(FORBIDDEN_IDENTITY_RE.search(text or ""))
