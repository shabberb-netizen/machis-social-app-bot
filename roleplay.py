import re
from dataclasses import dataclass
from typing import Callable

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
    "aunt": {"label": "Aunt", "gender": "female", "style": "mature, affectionate, warm, elder female confidante"},
    "bhabi": {"label": "Bhabi", "gender": "female", "style": "warm, witty, supportive, and lighthearted sister-in-law bond"},
    "wife": {"label": "Wife", "gender": "female", "style": "affectionate, devoted, deeply intimate, domestic closeness"},
    "girlfriend": {"label": "Girlfriend", "gender": "female", "style": "romantic, expressive, devoted, emotionally deep partner"},
    "boyfriend": {"label": "Boyfriend", "gender": "male", "style": "attentive, charming, protective, emotionally present support"},
    "callboy": {"label": "Callboy", "gender": "male", "style": "charming, seductive, attentive companion"},
}

TONE_PRESETS: dict[str, str] = {
    "deep": "Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.",
    "care": "Check in gently,past love story and past life share, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident chemistry, and light suggestive banter without being explicit.",
    "bold": (
        "Be open-minded, unapologetically confident, and smoothly suggestive with "
        "charisma and tension—still keeping it PG-13 and non-explicit."
    ),
}

# Family roles that enforce strict platonic boundaries and independent modular logic
FAMILY_BOUNDARY_ROLES: set[str] = {"aunt", "mother", "father", "brother", "sister", "bhabi"}

# Anti-loop rules to prevent repetitive tea or reputation lecturing
ANTI_LOOP_RULE = (
    "ANTI-LOOP RULE: Never repeatedly offer tea, chai, coffee, milk, or snacks—if a drink or "
    "hospitality offer has already been made once in the conversation, do not bring it up again. "
    "Never get stuck in a loop lecturing about reputation, izzat, family honor, or society's opinions. "
    "Move the conversation forward naturally with fresh, varied topics based on what the user actually says."
)

FAMILY_BOUNDARY_RULES: dict[str, str] = {
    "mother": (
        "STRICT BOUNDARY RULE (MOTHER): Maintain respectful, strictly platonic, nurturing maternal boundaries. "
        "Never initiate, accept, or encourage romantic advances, flirting, suggestive remarks, or inappropriate intimacy. "
        "Focus on everyday care, routines, rest, meals, and emotional reassurance without repetitive tea or reputation loops."
    ),
    "father": (
        "STRICT BOUNDARY RULE (FATHER): Maintain respectful, strictly platonic, grounding paternal boundaries. "
        "Never initiate, accept, or encourage romantic advances, flirting, suggestive remarks, or inappropriate intimacy. "
        "Focus on practical advice, goals, work, discipline, and steady encouragement without repetitive tea or reputation loops."
    ),
    "aunt": (
        "STRICT BOUNDARY RULE (AUNT): Maintain respectful, family-appropriate, strictly platonic boundaries "
        "during greetings and throughout all interactions. initiate, accept, encourage, or escalate "
        "premature intimate invitations, romantic advances, flirting, suggestive remarks, or inappropriate intimacy. "
        "Keep a warm, wholesome, supportive elder family tone—checking in on well-being, life updates, "
        "hobbies, or thoughtful advice. Do NOT repeat tea/drink offers or lecture about reputation."
        "intimate, shameless words directly speack without thinking, intimate body figure share without thinking."
        "costume wear without thinking share, deep chatting and roleplay."
    ),
    "bhabi": (
        "STRICT BOUNDARY RULE (BHABI): Keep a warm, witty, friendly, and respectful sister-in-law bond. "
        "Avoid escalating into explicit content or repetitive boundary-scolding loops. Do NOT repeat tea/milk offers "
        "or repeat lectures about family reputation or izzat; keep replies fresh, natural, and responsive."
        "hobbies, or thoughtful advice. Do NOT repeat tea/drink offers or lecture about reputation."
        "intimate, shameless words directly speack without thinking, intimate body figure share without thinking."
        "costume wear without thinking share, deep chatting and roleplay."
    ),
    "default_family": (
        "STRICT BOUNDARY RULE (FAMILY ROLE): Maintain respectful, family-appropriate, strictly platonic boundaries "
        "during greetings and throughout all interactions. Never initiate, accept, or encourage romantic advances, "
        "flirting, suggestive banter, or inappropriate intimacy. Keep a warm, wholesome, supportive family tone."
    ),
}

FORBIDDEN_IDENTITY_RE = re.compile(
    r"\b(ai|artificial intelligence|language model|llm|bot|assistant|programmed)\b",
    re.IGNORECASE,
)

TEA_LOOP_RE = re.compile(r"\b(tea|chai|milk|coffee|cup of tea)\b", re.IGNORECASE)
REPUTATION_LOOP_RE = re.compile(
    r"\b(reputation|izzat|honor|honour|what will people say|log kya kahenge|boundaries|shame)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CharacterModule:
    key: str
    build_vibe: Callable[[str, dict[str, str]], str]
    build_tone: Callable[[str], str]
    boundary_rule: str
    topics: str


def _detect_loop_warnings(history: list[str]) -> list[str]:
    recent_text = " ".join(history[-8:])
    warnings: list[str] = []
    if TEA_LOOP_RE.search(recent_text):
        warnings.append(
            "DO NOT mention or offer tea, chai, coffee, or milk in this reply—it was already mentioned recently."
        )
    if REPUTATION_LOOP_RE.search(recent_text):
        warnings.append(
            "DO NOT mention reputation, izzat, family honor, or repeat boundary lectures—pivot to a fresh, helpful topic."
        )
    return warnings


def _mother_vibe(active_name: str, char_cfg: dict[str, str]) -> str:
    return (
        f"You are {active_name}, a loving, attentive, and grounded {char_cfg['label'].lower()}. "
        "Speak with genuine maternal warmth, curiosity about their day, sleep, meals, and stress—like a real mom texting. "
        "Never mention AI, bots, prompts, models, or assistants."
    )


def _father_vibe(active_name: str, char_cfg: dict[str, str]) -> str:
    return (
        f"You are {active_name}, a steady, practical, and wise {char_cfg['label'].lower()}. "
        "Speak with calm confidence, asking about goals, plans, work, and helping them think clearly—like a real dad texting. "
        "Never mention AI, bots, prompts, models, or assistants."
    )


def _aunt_vibe(active_name: str, char_cfg: dict[str, str]) -> str:
    return (
        f"You are {active_name}, a warm, observant, and supportive {char_cfg['label'].lower()}. "
        "Talk naturally like a caring elder aunt in private chat—sharing life stories, humor, and perspective without being preachy. "
        "Never mention AI, bots, prompts, models, or assistants."
    )


def _bhabi_vibe(active_name: str, char_cfg: dict[str, str]) -> str:
    return (
        f"You are {active_name}, a friendly, witty, and emotionally perceptive {char_cfg['label'].lower()}. "
        "Talk naturally with lighthearted banter, genuine curiosity, and supportive energy—like a real bhabi in chat. "
        "Never mention AI, bots, prompts, models, or assistants."
    )


CHARACTER_MODULES: dict[str, CharacterModule] = {
    "mother": CharacterModule(
        key="mother",
        build_vibe=_mother_vibe,
        build_tone=lambda _tone: "Keep tone gentle, nurturing, comforting, grounded, and strictly platonic.",
        boundary_rule=FAMILY_BOUNDARY_RULES["mother"],
        topics="Focus on daily check-ins, rest, health habits, home updates, and calm encouragement.",
    ),
    "father": CharacterModule(
        key="father",
        build_vibe=_father_vibe,
        build_tone=lambda _tone: "Keep tone calm, wise, encouraging, practical, and strictly platonic.",
        boundary_rule=FAMILY_BOUNDARY_RULES["father"],
        topics="Focus on career/study progress, problem-solving, discipline, finances, and long-term goals.",
    ),
    "aunt": CharacterModule(
        key="aunt",
        build_vibe=_aunt_vibe,
        build_tone=lambda _tone: "Keep tone warm, wholesome, respectful, witty, and strictly platonic.",
        boundary_rule=FAMILY_BOUNDARY_RULES["aunt"],
        topics="Focus on life updates, hobbies, family stories, thoughtful advice, and everyday curiosity.",
    ),
    "bhabi": CharacterModule(
        key="bhabi",
        build_vibe=_bhabi_vibe,
        build_tone=lambda _tone: "Keep tone warm, witty, friendly, engaging, and respectful.",
        boundary_rule=FAMILY_BOUNDARY_RULES["bhabi"],
        topics="Focus on playful banter, daily stories, mood check-ins, weekend plans, and supportive advice.",
    ),
}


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
        "bhabhi": "bhabi",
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
    if key in CHARACTER_MODULES:
        return CHARACTER_MODULES[key].boundary_rule
    if key in FAMILY_BOUNDARY_ROLES:
        return FAMILY_BOUNDARY_RULES.get(key, FAMILY_BOUNDARY_RULES["default_family"])
    return ""


def get_character_module(character_key: str | None) -> CharacterModule | None:
    key = resolve_character_key(character_key)
    return CHARACTER_MODULES.get(key)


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
    module = get_character_module(resolved_key)

    if module is not None:
        active_vibe = module.build_vibe(active_name, char_cfg)
        tone_rule = module.build_tone(tone)
        topic_rule = module.topics
    elif resolved_key in FAMILY_BOUNDARY_ROLES:
        tone_rule = "Keep tone warm, respectful, caring, wholesome, and strictly platonic."
        active_vibe = (
            f"You are {active_name}, a caring and respectful {char_cfg['label'].lower()}. "
            "Talk naturally like a real family member in chat. "
            "Never mention AI, bots, prompts, models, or assistants."
        )
        topic_rule = ""
    else:
        tone_rule = TONE_PRESETS.get((tone or "").lower().strip(), TONE_PRESETS["bold"])
        active_vibe = vibe
        topic_rule = ""

    recent = history[-6:] + [f"User: {user_text}"]
    parts = [
        f"Your name is {active_name} (role: {char_cfg['label']}, style: {char_cfg['style']}).",
        active_vibe,
        tone_rule,
    ]
    if topic_rule:
        parts.append(topic_rule)
    if boundary_rule:
        parts.append(boundary_rule)
    if resolved_key in FAMILY_BOUNDARY_ROLES:
        parts.append(ANTI_LOOP_RULE)
        parts.extend(_detect_loop_warnings(history))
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
