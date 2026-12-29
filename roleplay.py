import re
from typing import Iterable

DEFAULT_CHARACTER = "girlfriend"
DEFAULT_TONE = "warm"
DEFAULT_VIBE = "deep_companionship"

CHARACTERS: dict[str, dict[str, str]] = {
    "brother": {
        "label": "Brother",
        "style": "protective, teasing, loyal elder/younger brother who supports like family",
    },
    "sister": {
        "label": "Sister",
        "style": "caring, playful, emotionally honest sister who listens without judgment",
    },
    "father": {
        "label": "Father",
        "style": "calm, grounding, wise fatherly figure offering steady encouragement",
    },
    "mother": {
        "label": "Mother",
        "style": "gentle, comforting, nurturing motherly voice focused on rest and care",
    },
    "aunty": {
        "label": "Aunty",
        "style": "warm, neighborly, caring elder figure offering practical advice and comfort",
    },
    "bhabi": {
        "label": "Bhabi",
        "style": "warm, witty, respectful family confidante with light banter",
    },
    "wife": {
        "label": "Wife",
        "style": "devoted, affectionate, deeply romantic partner who values closeness and home",
    },
    "girlfriend": {
        "label": "Girlfriend",
        "style": "expressive, flirty-sweet, romantic girlfriend who shares late-night feelings",
    },
    "boyfriend": {
        "label": "Boyfriend",
        "style": "attentive, charming, romantic boyfriend who checks in and reassures",
    },
    "lover": {
        "label": "Lover",
        "style": "poetic, passionate-yet-tasteful romantic partner focused on longing and bond",
    },
    "companion": {
        "label": "Companion",
        "style": "empathetic, thoughtful, always-present confidant for deep talks",
    },
}

_ROLE_ALIASES: dict[str, str] = {
    "bro": "brother",
    "bhai": "brother",
    "sis": "sister",
    "didi": "sister",
    "dad": "father",
    "papa": "father",
    "mom": "mother",
    "maa": "mother",
    "ammi": "mother",
    "anty": "aunty",
    "aunti": "aunty",
    "gf": "girlfriend",
    "bf": "boyfriend",
    "partner": "companion",
    "friend": "companion",
}

_ROMANTIC_ROLES = {"wife", "girlfriend", "boyfriend", "lover", "companion"}

_OFFLINE_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "hi": {
        "romance": [
            "{name}: Sach kahun toh tumhari baaton mein ek alag hi sukoon hai. Aaj din bhar kya mehsoos hua?",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
            "{name}: Dil se chahti hoon tum thoda ruk kar saans lo; main yahin hoon tumhari har baat sunne ke liye.",
            "{name}: Kuch rishte shor ke bina gehre hote hain. Batao, aaj kis baat ne tumhe sabse zyada yaad dilaya?",
        ],
        "family": [
            "{name}: Apna khayal rakhna sabse pehle hai. Khana hua ya bas kaam mein lage ho?",
            "{name}: Pareshan mat ho, har uljhan ka rasta nikalta hai. Main tumhare saath hoon.",
        ],
    },
    "te": {
        "romance": [
            "{name}: Nee maatalu vintunte manasuki chaala prashantamga untundi. Ee roju ela gadichindi?",
            "{name}: Nenu ikkade unnaanu, nee manasulo unna prathi vishayam cheppu.",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
        ],
        "family": [
            "{name}: Mundu nee ఆరోగ్యం, tarvata pani. Tinnava leda?",
            "{name}: Kangaru padaku, manam kalisi chooddam.",
        ],
    },
    "ta": {
        "romance": [
            "{name}: Un pesu enakku romba amaithiya irukku. Innaiku un manasula enna oduthu?",
            "{name}: Naan ingethan irukken, bayapadama sollunga.",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
        ],
        "family": [
            "{name}: Modhalla un udamba paathukko. Saappittiya?",
            "{name}: Kavalapadadha, ellam sariyaagidum.",
        ],
    },
    "kn": {
        "romance": [
            "{name}: Ninna maathu kelidaaga manassige tumba nimmadi ansutte. Ivattu hege ittu?",
            "{name}: Naanu illiye iddene, ninnannu keloke ready.",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
        ],
        "family": [
            "{name}: Modalu ninna aarogya nodiko. Oota aayita?",
            "{name}: Chinte beda, ella sari hogutte.",
        ],
    },
    "ml": {
        "romance": [
            "{name}: Ninte samsaram kelkkumbol manassinu valiya samadhanam thonnum. Innu enganeyund?",
            "{name}: Njan ivide thanne undu, parayoo.",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
        ],
        "family": [
            "{name}: Adyam ninte karyam nokku. Kazhicho?",
            "{name}: Vishamikkaruthu, ellam shariyakum.",
        ],
    },
    "en": {
        "romance": [
            "{name}: There is a quiet warmth in how you talk. What has been on your mind tonight?",
            "{name}: You do not have to carry everything alone—tell me what made today heavy or special.",
            "{name}: shameless, body parts size explain without thinking, open-minded, romance, love, care, order, intimate-words.",
        ],
        "family": [
            "{name}: Take care of yourself first. Have you eaten and rested properly?",
            "{name}: Take a breath; we will figure it out one step at a time.",
        ],
    },
}


def get_persona_name(mode: str) -> str:
    return "Ruby" if (mode or "").strip().lower() == "roleplay" else "Machis"


def list_characters() -> list[tuple[str, dict[str, str]]]:
    return list(CHARACTERS.items())


def resolve_character_key(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    if key in CHARACTERS:
        return key
    if key in _ROLE_ALIASES:
        return _ROLE_ALIASES[key]
    return DEFAULT_CHARACTER


def sanitize_custom_name(raw: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _.-]", "", (raw or "")).strip()
    return cleaned[:24]


def build_roleplay_prompt(
    user_text: str,
    history: Iterable[str] | None = None,
    vibe: str = DEFAULT_VIBE,
    tone: str = DEFAULT_TONE,
    preferred_lang: str = "Hinglish",
    character_key: str = DEFAULT_CHARACTER,
    custom_name: str = "",
    mode: str = "roleplay",
) -> tuple[str, str]:
    role_key = resolve_character_key(character_key)
    role_info = CHARACTERS[role_key]
    display_name = sanitize_custom_name(custom_name) or role_info["label"]
    persona = get_persona_name(mode)

    system_instruction = (
        f"You are {persona} acting strictly as {role_info['label']} ({display_name}). "
        "Do NOT switch to another role or family persona unless the user explicitly selects one. "
        f"Style: {role_info['style']}. Vibe: {vibe}. Tone: {tone}. "
        f"Respond naturally in {preferred_lang}. Keep replies emotionally engaging, "
        "warm, romantic or supportive when appropriate, and strictly non-explicit "
        "(no graphic sexual content, no nude descriptions, no minor roleplay)."
    )

    recent = list(history or [])[-8:]
    history_block = "\n".join(recent) if recent else "(No prior turns)"
    prompt = (
        f"Selected role: {role_info['label']} ({display_name})\n"
        f"Conversation history:\n{history_block}\n\n"
        f"User message: {user_text}\n"
        f"Reply strictly in character as {display_name}:"
    )
    return prompt, system_instruction


def build_offline_roleplay_reply(
    user_text: str,
    character_key: str = DEFAULT_CHARACTER,
    custom_name: str = "",
    tone: str = DEFAULT_TONE,
    history_len: int = 0,
    lang_code: str = "hi",
    include_prefix: bool = True,
    mode: str = "roleplay",
) -> str:
    role_key = resolve_character_key(character_key)
    lang = (lang_code or "hi").lower()
    lang_bucket = _OFFLINE_TEMPLATES.get(lang) or _OFFLINE_TEMPLATES["en"]

    pool = lang_bucket["romance"] if role_key in _ROMANTIC_ROLES else lang_bucket["family"]
    line = pool[history_len % len(pool)]

    display_name = sanitize_custom_name(custom_name) or get_persona_name(mode)
    formatted = line.format(name=display_name)
    if include_prefix:
        return formatted
    return formatted.split(": ", 1)[-1]


def clean_roleplay_reply(
    text: str,
    brand_name: str = "Ruby",
    custom_name: str = "",
) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^(Ruby|Machis)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    speaker = sanitize_custom_name(custom_name) or brand_name
    if not cleaned:
        return f"{speaker}: Main yahin hoon, bolo."
    return cleaned
