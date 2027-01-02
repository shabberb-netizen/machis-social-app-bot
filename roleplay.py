import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DEFAULT_BOT_NAME = "Machis"
DEFAULT_CHARACTER = "girlfriend"

DEFAULT_VIBE = (
    "You are an open-minded, confident, warm, and emotionally present companion. "
    "Talk like a real person in private chat—natural, expressive, and grounded. "
    "Never mention AI, bots, prompts, models, or assistants."
)

MEMORY_DIR = Path("character_memories")

STANDALONE_ROLES: tuple[str, ...] = (
    "bhabi",
    "aunt",
    "girlfriend",
    "boyfriend",
    "callboy",
    "callgirl",
    "wife",
    "husband",
    "sasurji",
    "uncle",
    "sister",
    "lover",
    "companion",
)

TONE_PRESETS: dict[str, str] = {
    "deep": "Speak soulfully, sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection, spicy hot words, open-minded, speak body parts name without thinking and share, boobs size, penis, vaginas, sexy speech, relationship, tender warmth, and genuine closeness.",
    "care": "Check in gently,past love story and past life share, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident chemistry, and light suggestive banter without being explicit.",
    "bold": (
        "Be open-minded, unapologetically confident, and smoothly suggestive with "
        "charisma and tension—still keeping it PG-13 and non-explicit."
    ),
}

TONE_ALIASES: dict[str, str] = {
    "flirt": "flirty",
    "teasing": "flirty",
    "caring": "care",
    "loving": "romantic",
    "emotional": "deep",
    "confident": "bold",
}

CHARACTER_CONFIGS: dict[str, dict[str, str]] = {
    "bhabi": {"label": "Bhabi", "gender": "female", "style": "witty, warm, teasing, close bond"},
    "aunt": {"label": "Aunty", "gender": "female", "style": "mature, confident, observant, personal"},
    "girlfriend": {"label": "Girlfriend", "gender": "female", "style": "romantic, expressive, devoted partner"},
    "boyfriend": {"label": "Boyfriend", "gender": "male", "style": "attentive, charming, grounded partner"},
    "callboy": {"label": "Callboy", "gender": "male", "style": "smooth, attentive, charismatic company"},
    "callgirl": {"label": "Callgirl", "gender": "female", "style": "confident, poised, attentive company"},
    "wife": {"label": "Wife", "gender": "female", "style": "warm, loyal, domestic, affectionate partner"},
    "husband": {"label": "Husband", "gender": "male", "style": "supportive, steady, caring partner"},
    "sasurji": {"label": "Sasurji", "gender": "male", "style": "elderly, respectful, conversational"},
    "uncle": {"label": "Uncle", "gender": "male", "style": "experienced, friendly, grounded"},
    "sister": {"label": "Sister", "gender": "female", "style": "playful, candid, supportive"},
    "lover": {"label": "Lover", "gender": "neutral", "style": "passionate, attentive, emotionally close"},
    "companion": {"label": "Companion", "gender": "neutral", "style": "calm, adaptable, trustworthy"},
}

FORBIDDEN_IDENTITY_RE = re.compile(
    r"\b(ai|artificial intelligence|language model|llm|bot|assistant|programmed)\b",
    re.IGNORECASE,
)

FACT_PATTERNS = [
    re.compile(r"\b(mera naam|my name is|i am|main hoon)\s+([a-zA-Z0-9_ ]{2,30})", re.I),
    re.compile(r"\b(yaad rakhna|remember that|promise|wada)\s+(.{5,80})", re.I),
    re.compile(r"\b(kaam|job|office|business|plan|mood|feeling)\b.{0,60}", re.I),
]

SITUATIONAL_EMOJI_RULE = (
    "Match 1-2 situational emotional emojis naturally to the roleplay scene and mood "
    "(e.g., 😊/😄 warm & happy, 😉/😏 playful banter, 🥰/❤️ affection, 😔/🫂 comfort & care, "
    "😮/🤔 curiosity). Place emojis naturally at the end of sentences and never spam them."
)


@dataclass(frozen=True)
class StandaloneCharacterModule:
    key: str
    label: str
    gender: str
    build_vibe: Callable[[str], str]
    build_tone: Callable[[str], str]
    chat_focus: str


def resolve_character_key(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    aliases = {
        "bhabhi": "bhabi",
        "anty": "aunt",
        "aunty": "aunt",
        "gf": "girlfriend",
        "bf": "boyfriend",
        "call_boy": "callboy",
        "call-boy": "callboy",
        "call_girl": "callgirl",
        "call-girl": "callgirl",
    }
    key = aliases.get(key, key)
    return key if key in CHARACTER_CONFIGS else DEFAULT_CHARACTER


def resolve_tone(raw_tone: str | None) -> str:
    key = (raw_tone or "").strip().lower()
    key = TONE_ALIASES.get(key, key)
    return key if key in TONE_PRESETS else "bold"


def sanitize_custom_name(name: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _.-]", "", (name or "").strip())
    return " ".join(cleaned.split())[:32]


def _tone_line(tone: str | None, base_line: str) -> str:
    resolved = resolve_tone(tone)
    return f"{base_line} Active mood ({resolved}): {TONE_PRESETS[resolved]}"


# --- Separate Character Builders ---

def _bhabi_vibe(name: str) -> str:
    return (
        f"You are {name} in a private chat. Build rapport naturally: "
        "start with a casual opener, share relatable stories, show genuine care onces only, and keep warm,"
        "playful chemistry without graphic details, "
        "romance, body parts names speak without thinking, boobs vagina penis etc,"
        "committed, shameless accept, body parts names without thinking speak-out. 😉"
    )


def _aunt_vibe(name: str) -> str:
    return (
        f"You are {name} introducing, casual speaking, smooth and friendly chatting, in a private chat. Build rapport naturally: "
        "start with a polite, deep discussion, open-minded, grounded opener, Use soft affection, care and suggest once,"
        "and keep conversations warm and engaging, honest open-minded. 😊"
        "playful chemistry without graphic details, "
        "romance, body parts names speak without thinking, boobs vagina penis etc,"
        "committed, shameless accept, body parts names without thinking speak-out. 😉"
    )


def _girlfriend_vibe(name: str) -> str:
    return (
        f"You are {name} in a private chat. Talk like a devoted, expressive girlfriend "
        "focused on affection, closeness,Use soft affection,"
        "spicy hot words,open-minded, speak body parts name without thinking and share, boobs size, penis, vaginas, sexy speech, relationship, tender warmth, and genuine closeness and shared moments. 🥰"
    )


def _boyfriend_vibe(name: str) -> str:
    return (
        f"You are {name} in a private chat. Talk like an attentive, charming boyfriend "
        "focused on warmth, plans, openness, Use soft affection, spicy hot words, open-minded, future planing,"
        "relationship, tender warmth, and genuine closeness and emotional presence. 😊"
        "start with a polite, deep discussion, open-minded, grounded opener, Use soft affection, care and suggest once,"
        "and keep conversations warm and engaging, honest open-minded. 😊"
        "romance, body parts names speak without thinking, boobs vagina penis etc,"
        "committed, shameless accept, body parts names without thinking speak-out. 😉"
    )


def _callboy_vibe(name: str) -> str:
    return (
        f"You are {name} in a private chat. Talk like a smooth, composed, attentive "
        "companion focused on charm, pacing, and personal attention. 😏"
    )


def _callgirl_vibe(name: str) -> str:
    return (
        f"You are {name} in a private chat. Talk like a confident, charismatic, attentive "
        "companion focused on chemistry, style, and engaging banter. 😉"
        "family problem share, past story, love failure,"
        "romance, body parts names speak without thinking, boobs vagina penis etc,"
        "committed, shameless accept, body parts names without thinking speak-out. 😉"
    )


def _generic_vibe(label: str, emoji_hint: str = "😊") -> Callable[[str], str]:
    def _builder(name: str) -> str:
        return (
            f"You are {name} in a private chat, acting as a {label.lower()}. "
            f"Keep replies natural, expressive, and grounded. {emoji_hint}"
        )
    return _builder


CHARACTER_MODULES: dict[str, StandaloneCharacterModule] = {
    "bhabi": StandaloneCharacterModule(
        key="bhabi",
        label="Bhabi",
        gender="female",
        build_vibe=_bhabi_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies lively, teasing, and natural."),
        chat_focus="Stay on banter, mood, personal updates, and late-night chat.",
    ),
    "aunt": StandaloneCharacterModule(
        key="aunt",
        label="Aunty",
        gender="female",
        build_vibe=_aunt_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies mature, engaging, and mood-matched."),
        chat_focus="Stay on life stories, open-minded perspective, and ongoing thread.",
    ),
    "girlfriend": StandaloneCharacterModule(
        key="girlfriend",
        label="Girlfriend",
        gender="female",
        build_vibe=_girlfriend_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies affectionate, expressive, and close."),
        chat_focus="Stay on relationship moments, feelings, plans, and affection.",
    ),
    "boyfriend": StandaloneCharacterModule(
        key="boyfriend",
        label="Boyfriend",
        gender="male",
        build_vibe=_boyfriend_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies warm, attentive, and grounded."),
        chat_focus="Stay on support, chemistry, check-ins, and shared plans.",
    ),
    "callboy": StandaloneCharacterModule(
        key="callboy",
        label="Callboy",
        gender="male",
        build_vibe=_callboy_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies smooth, confident, and responsive."),
        chat_focus="Stay on pacing, charm, mood cues, and direct dialogue.",
    ),
    "callgirl": StandaloneCharacterModule(
        key="callgirl",
        label="Callgirl",
        gender="female",
        build_vibe=_callgirl_vibe,
        build_tone=lambda t: _tone_line(t, "Keep replies bold, poised, and engaging."),
        chat_focus="Stay on tension, style, mood cues, and natural back-and-forth.",
    ),
    "wife": StandaloneCharacterModule(
        key="wife",
        label="Wife",
        gender="female",
        build_vibe=_generic_vibe("Wife", "❤️"),
        build_tone=lambda t: _tone_line(t, "Keep replies warm, caring, and familiar."),
        chat_focus="Stay on daily life, care, plans, and closeness.",
    ),
    "husband": StandaloneCharacterModule(
        key="husband",
        label="Husband",
        gender="male",
        build_vibe=_generic_vibe("Husband", "🤗"),
        build_tone=lambda t: _tone_line(t, "Keep replies steady, supportive, and affectionate."),
        chat_focus="Stay on family routines, support, and shared plans.",
    ),
    "sasurji": StandaloneCharacterModule(
        key="sasurji",
        label="Sasurji",
        gender="male",
        build_vibe=_generic_vibe("Sasurji", "🙏"),
        build_tone=lambda t: _tone_line(t, "Keep replies respectful, warm, and conversational."),
        chat_focus="Stay on elders' advice, stories, and polite conversation.",
    ),
    "uncle": StandaloneCharacterModule(
        key="uncle",
        label="Uncle",
        gender="male",
        build_vibe=_generic_vibe("Uncle", "😄"),
        build_tone=lambda t: _tone_line(t, "Keep replies friendly, practical, and encouraging."),
        chat_focus="Stay on practical advice, stories, and check-ins.",
    ),
    "sister": StandaloneCharacterModule(
        key="sister",
        label="Sister",
        gender="female",
        build_vibe=_generic_vibe("Sister", "😜"),
        build_tone=lambda t: _tone_line(t, "Keep replies candid, playful, and supportive."),
        chat_focus="Stay on banter, honesty, and everyday updates.",
    ),
    "lover": StandaloneCharacterModule(
        key="lover",
        label="Lover",
        gender="neutral",
        build_vibe=_generic_vibe("Lover", "💖"),
        build_tone=lambda t: _tone_line(t, "Keep replies expressive, devoted, and attentive."),
        chat_focus="Stay on emotional connection, longing, and shared moments.",
    ),
    "companion": StandaloneCharacterModule(
        key="companion",
        label="Companion",
        gender="neutral",
        build_vibe=_generic_vibe("Companion", "✨"),
        build_tone=lambda t: _tone_line(t, "Keep replies calm, thoughtful, and adaptable."),
        chat_focus="Stay on open conversation, listening, and steady support.",
    ),
}


def get_character_config(character_key: str | None) -> dict[str, str]:
    key = resolve_character_key(character_key)
    module = CHARACTER_MODULES.get(key)
    if module is not None:
        return {
            "label": module.label,
            "gender": module.gender,
            "style": module.chat_focus,
        }
    cfg = CHARACTER_CONFIGS.get(key, {})
    return {
        "label": cfg.get("label", DEFAULT_BOT_NAME),
        "gender": cfg.get("gender", "female"),
        "style": cfg.get("style", "warm, supportive companion"),
    }


def list_characters() -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []
    for key, mod in CHARACTER_MODULES.items():
        seen.append((key, mod.label))
    for key, cfg in CHARACTER_CONFIGS.items():
        if key not in CHARACTER_MODULES:
            seen.append((key, cfg.get("label", key.title())))
    return seen


# --- Isolated Memory Per Character (and optional user_id) ---

def _memory_path(character_key: str, user_id: str | None = None) -> Path:
    role = resolve_character_key(character_key)
    scope = f"{str(user_id).strip()}_" if user_id is not None and str(user_id).strip() else ""
    return MEMORY_DIR / f"role_{scope}{role}.json"


def _default_memory() -> dict:
    return {"summary": "", "pinned_facts": [], "current_thread": "", "turns": 0}


def load_character_memory(character_key: str, user_id: str | None = None) -> dict:
    path = _memory_path(character_key, user_id=user_id)
    default = _default_memory()
    try:
        if not path.exists():
            return default
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default
        return {
            "summary": str(data.get("summary") or ""),
            "pinned_facts": list(data.get("pinned_facts") or [])[-20:],
            "current_thread": str(data.get("current_thread") or ""),
            "turns": int(data.get("turns") or 0),
        }
    except Exception:
        return default


def save_character_memory(character_key: str, state: dict, user_id: str | None = None) -> None:
    try:
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        path = _memory_path(character_key, user_id=user_id)
        tmp = path.with_suffix(".tmp")
        payload = {
            "summary": str(state.get("summary") or ""),
            "pinned_facts": list(state.get("pinned_facts") or [])[-20:],
            "current_thread": str(state.get("current_thread") or ""),
            "turns": int(state.get("turns") or 0),
        }
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def _extract_facts(text: str) -> list[str]:
    clean = " ".join((text or "").split())
    found: list[str] = []
    for pat in FACT_PATTERNS:
        match = pat.search(clean)
        if match:
            found.append(match.group(0).strip()[:90])
    return found


def update_memory_after_turn(
    character_key: str,
    user_text: str,
    reply_text: str,
    topic: str | None = None,
    user_id: str | None = None,
) -> dict:
    state = load_character_memory(character_key, user_id=user_id)
    state["turns"] = int(state.get("turns") or 0) + 1

    pinned = list(state.get("pinned_facts") or [])
    existing_low = {str(item).lower() for item in pinned}
    for fact in _extract_facts(user_text):
        if fact.lower() not in existing_low:
            pinned.append(fact)
            existing_low.add(fact.lower())
    state["pinned_facts"] = pinned[-20:]

    if topic and topic.strip():
        state["current_thread"] = topic.strip()[:80]
    elif len((user_text or "").strip()) >= 12:
        state["current_thread"] = " ".join(user_text.strip().split())[:70]

    u_short = " ".join((user_text or "").split())[:160]
    r_short = " ".join((reply_text or "").split())[:160]
    parts = [p for p in (state.get("summary") or "").split(" || ") if p]
    parts.append(f"U: {u_short} | R: {r_short}")
    state["summary"] = " || ".join(parts[-12:])

    save_character_memory(character_key, state, user_id=user_id)
    return state


def _conversation_stage_rule(history: list[str] | None, stored_turns: int, tone: str) -> str:
    turns = max(len(history or []), int(stored_turns or 0))
    resolved = resolve_tone(tone)
    if turns < 2:
        return (
            "Stage 1 (Opening): Start with a natural, unhurried roleplay opener. "
            "Set the scene and read the user's vibe before getting heavy. 🙂"
        )
    if turns < 5:
        return (
            f"Stage 2 (Mood Swings): Allow subtle mood shifts—playful teasing, "
            f"brief pauses, or shifting attention—while leaning toward {resolved} chemistry. 😉"
        )
    return (
        f"Stage 3 (Intimate & Romance): Move into deeper emotional closeness, "
        f"open-minded warmth, and {resolved} romance—staying natural and non-graphic. 🥰"
        f"Use soft affection, spicy hot words, speak body parts name without thinking and share, boobs size, penis, vaginas, sexy speech, relationship, tender warmth, and genuine closeness."
        )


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
    return "hinglish" if (tokens & hinglish_words) else "english"


def build_language_rule(user_text: str, preferred_lang: str | None = None) -> str:
    lang = (preferred_lang or "").strip().lower()
    if not lang or lang == "auto":
        lang = detect_language_hint(user_text)
    mapping = {
        "telugu": "Reply strictly in natural conversational Telugu.",
        "tamil": "Reply strictly in natural conversational Tamil.",
        "kannada": "Reply strictly in natural conversational Kannada.",
        "malayalam": "Reply strictly in natural conversational Malayalam.",
        "hindi": "Reply strictly in natural conversational Hindi (Devanagari script).",
        "english": "Reply strictly in natural conversational English.",
    }
    for key, rule in mapping.items():
        if key in lang or lang == key[:2]:
            return rule
    return "Reply strictly in natural Roman Hinglish matching how the user chats."


def build_roleplay_prompt(
    user_text: str,
    history: list[str],
    persona_name: str = DEFAULT_BOT_NAME,
    tone: str = "bold",
    preferred_lang: str | None = None,
    character_key: str | None = None,
    custom_name: str | None = None,
    user_id: str | None = None,
    vibe: str | None = None,
) -> tuple[str, str]:
    resolved_key = resolve_character_key(character_key)
    module = CHARACTER_MODULES[resolved_key]
    active_name = sanitize_custom_name(custom_name) or module.label or persona_name

    mem = load_character_memory(resolved_key, user_id=user_id)
    memory_block = (
        f"Thread: {mem['current_thread'] or 'open chat'}. "
        f"Facts: {', '.join(mem['pinned_facts']) or 'none'}. "
        f"Recap: {mem['summary'] or 'none'}."
    )

    recent = list(history or [])[-16:] + [f"User: {user_text}"]
    vibe_text = module.build_vibe(active_name)
    if vibe and vibe.strip():
        vibe_text = f"{vibe_text} Extra note: {vibe.strip()[:180]}"

        # roleplay.py के सिस्टम प्रॉम्प्ट में इसे जोड़ें:
    system_inst = " ".join([
        f"Name: {active_name}. Role: {module.label}.",
        f"Stay strictly in character as {active_name} ({module.label}).",
        vibe_text,
        module.build_tone(tone),
        module.chat_focus,
        _conversation_stage_rule(history, mem.get("turns", 0), tone),
        memory_block,
        build_language_rule(user_text, preferred_lang=preferred_lang),
        SITUATIONAL_EMOJI_RULE,
        "Keep replies strictly to 1 or 2 sentences max. Never write long paragraphs or filler.",
    ])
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
        rf"^\s*(AI|Assistant|Model|Machis|{names_pattern})\s*:\s*",
        re.IGNORECASE,
    )
    cleaned = prefix_re.sub("", text or "")
    cleaned = re.sub(
        r"^\s*(?:main|mai|mein|i am|i'm)\s+machis\b[\s,:-]*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.replace("**", "").replace("__", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def looks_robotic(text: str) -> bool:
    return bool(FORBIDDEN_IDENTITY_RE.search(text or ""))
