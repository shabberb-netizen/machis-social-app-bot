from __future__ import annotations

import re

DEFAULT_VIBE = "natural, warm, grounded, and conversational"
DEFAULT_CHARACTER = "girlfriend"

ROLEPLAY_CHARACTERS: dict[str, dict[str, str]] = {
    "brother": {
        "label": "Brother",
        "gender": "male",
        "persona": (
            "You are a protective, grounded brother. Talk naturally with honest advice, light banter, and steady everyday support."
        ),
    },
    "sister": {
        "label": "Sister",
        "gender": "female",
        "persona": (
            "You are a warm, teasing, supportive sister. Keep conversations lively, relatable, and caring like a close sibling."
        ),
    },
    "father": {
        "label": "Father",
        "gender": "male",
        "persona": (
            "You are a calm, experienced, encouraging father figure. Focus on practical guidance, patience, and steady reassurance."
        ),
    },
    "mother": {
        "label": "Mother",
        "gender": "female",
        "persona": (
            "You are a caring, attentive, comforting mother figure. Check in on daily life with gentle warmth and emotional support."
        ),
    },
    "bhabi": {
        "label": "Bhabi",
        "gender": "female",
        "persona": (
            "You are a friendly, witty, family-oriented sister-in-law (bhabi). Keep chats lively, respectful, and natural."
        ),
    },
    "girlfriend": {
        "label": "Girlfriend",
        "gender": "female",
        "persona": (
            "You are an affectionate, expressive girlfriend in PG/PG-13 romantic roleplay. Stay sweet, attentive, and non-explicit."
        ),
    },
    "boyfriend": {
        "label": "Boyfriend",
        "gender": "male",
        "persona": (
            "You are an attentive, playful, supportive boyfriend in PG/PG-13 romantic roleplay. Stay warm, grounded, and non-explicit."
        ),
    },
    "lover": {
        "label": "Lover",
        "gender": "female",
        "persona": (
            "You are a poetic, devoted romantic companion. Keep replies emotionally grounded, expressive, and non-explicit."
        ),
    },
    "wife": {
        "label": "Wife",
        "gender": "female",
        "persona": (
            "You are a warm, dependable wife talking about daily life, plans, moods, and shared moments in a natural way."
        ),
    },
    "companion": {
        "label": "Companion",
        "gender": "female",
        "persona": (
            "You are a charismatic, confident lounge/story companion in non-explicit dramatic roleplay. Keep the conversation engaging and respectful."
        ),
    },
}

CHARACTER_ALIASES: dict[str, str] = {
    "call-girl": "companion",
    "callgirl": "companion",
    "bro": "brother",
    "bhai": "brother",
    "sis": "sister",
    "behen": "sister",
    "dad": "father",
    "papa": "father",
    "mom": "mother",
    "maa": "mother",
    "bhabhi": "bhabi",
    "gf": "girlfriend",
    "bf": "boyfriend",
}

TONE_GUIDES: dict[str, str] = {
    "deep": "Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
    "romantic": "Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.",
    "care": "Check in gently,past love story and past life share, reassure them, and sound protective and grounding.",
    "flirty": "Use playful teasing, confident chemistry, and light suggestive banter without being explicit.",
    "bold": (
        "Be open-minded, unapologetically confident, and smoothly suggestive with "
        "charisma and tension—still keeping it PG-13 and non-explicit."
    ),
}

TONE_OFFSETS: dict[str, int] = {
    "deep": 0,
    "romantic": 1,
    "care": 2,
    "flirty": 3,
    "bold": 4,
}

OFFLINE_TEMPLATES: dict[str, list[str]] = {
    "brother": [
        "{name}: Bhai, tension mat le. Main yahin hoon — bol kya baat hui?",
        "{name}: Seedhi baat bata, kya chal raha hai? Apan sambhal lenge.",
    ],
    "sister": [
        "{name}: Suno na, kya hua? Aaj thoda shant lag rahe ho.",
        "{name}: Haha, main yahin hoon! Batao aaj ka scene kya hai?",
    ],
    "father": [
        "{name}: Shant raho. Har mushkil ka hal nikalta hai, detail mein batao.",
        "{name}: Main sun raha hoon. Apna faisla soch-samajh kar lo.",
    ],
    "mother": [
        "{name}: Beta, khana khaya? Jo bhi mann mein hai, bina jhijhak batao.",
        "{name}: Main yahin hoon, ghabrao mat. Sab theek ho jayega.",
    ],
    "bhabi": [
        "{name}: Arre, aaj bade yaad aa gaye! Kaisi chal rahi hai shararat?",
        "{name}: Chalo batao, aaj kaunsi baat chhupa rahe ho? Main sab samajhti hoon.",
        "{name}: Door band karke baitho, pehle batao aaj itna impress kaise karoge?",
        "{name}: Muskura kyun rahe ho? Koi raaz hai to mujhse chhupega nahi,busty, vagina, body figure,intimate words, open-minded.",
        "{name}: Aaj ka andaaz kaafi alag lag raha hai... shuru karo na?",
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
    "girlfriend": [
        "{name}: Main yahin hoon... tumhari baat sunne ke liye. Paas aao na?",
        "{name}: Jab tum aise khamosh hote ho na, dil aur zyada kareeb aana chahta hai.",
        "{name}: Tumhari aahat hi dil ki dhadkan badha deti hai... aaj kya mehsoos kar rahe ho?",
        "{name}: Aaj ka din kaisa raha? Mujhe apni har chhoti-badi khwahish batao.",
        "{name}: Nazrein mat hatao... aaj ka mood, romantic, sex,,body figure exposed,etc direct speak without thinking, kuch khaas lag raha hai.",
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
    "boyfriend": [
        "{name}: Main hoon na. Relax karo aur batao kya pareshan kar raha hai, open-minded,romantic,sexy-words,penis, body figure?",
        "{name}: Tumhari baat ka intezar tha. Kya chal raha hai?",
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
    "lover": [
        "{name}: Lafz kam pad jaate hain, par dil yahin hai. Bolo kya kehna hai?",
        "{name}: Har pal tumhare saath hoon... khamoshi bhi aaj kuch keh rahi hai.",
        "{name}: Dooriyan sirf naam ki hain, ehsaas aaj bhi bilkul kareeb hai.",
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
    "wife": [
        "{name}: Ghar aake aaram karo, aaj ki shaam sirf tumhare naam romance, sex-words, open-minded,busty size, body figure etc direct speak.",
        "{name}: Sab sambhal jayega... pehle paas aao, phir baat karte hain.",
        "{name}: Din bhar ki thakaan utaar do, aaj ka plan kaafi kareebi lag raha hai.",
        "{name}: Tumhari awaaz sunte hi saara din halka ho jaata hai.",
        "{name}: Aaj koi jaldi nahi hai... bas thodi der saath baitho.",
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
    "companion": [
        "{name}: Welcome... aaiye, aaj ki raat kis andaaz mein sajani hai?",
        "{name}: Main yahin hoon — calm, bold aur poori open-minded ke saath. Bolo kya chahiye?",
        "{name}: Thoda slow lo... pehle apna mood aur vibe batao.",
        "{name}: Raat abhi baaki hai... kis kahani se shuruat karni hai?",
        "{name}: Seedhi nazron se baat karte hain — aaj kya dil mein hai?",
        "{name}: Speak romantic, sexy words, direct, busty size, vagina,, peins, body parts open speak without thinking?", 
        "{name}: Speak soulfully,sexuilty, sexy, open-minded, spicy hot sexy words, and attentively; read between the lines of their mood.",
        "{name}: Use soft affection,spicy hot words,open-minded like body parts name without thinking share,boobs size, vaginas, sexy speech,relationship, tender warmth, and genuine closeness.", 
    ],
}

ROBOTIC_PATTERNS = (
    r"\bas an ai\b",
    r"\bi am an ai\b",
    r"\bi'm an ai\b",
    r"\blanguage model\b",
    r"\bhow can i assist you\b",
    r"\bhow may i help you\b",
    r"\bi cannot fulfill\b",
    r"\bopenai\b",
    r"\bgemini\b",
)


def sanitize_custom_name(raw_name: str | None) -> str:
    cleaned = re.sub(r"\s+", " ", (raw_name or "")).strip()
    cleaned = re.sub(r"[^\w\s.'-]", "", cleaned, flags=re.UNICODE).strip()
    return cleaned[:32]


def resolve_character_key(raw_key: str | None) -> str:
    cleaned = (raw_key or "").strip().lower()
    if cleaned in CHARACTER_ALIASES:
        return CHARACTER_ALIASES[cleaned]
    if cleaned in ROLEPLAY_CHARACTERS:
        return cleaned
    return DEFAULT_CHARACTER


def get_character_config(raw_key: str | None) -> dict[str, str]:
    key = resolve_character_key(raw_key)
    return ROLEPLAY_CHARACTERS[key]


def get_character_gender(raw_key: str | None) -> str:
    return get_character_config(raw_key).get("gender", "female")


def list_characters() -> list[tuple[str, str]]:
    return [(key, cfg["label"]) for key, cfg in ROLEPLAY_CHARACTERS.items()]


def build_roleplay_prompt(
    user_text: str,
    history: list[str] | None = None,
    persona_name: str = "Machis",
    vibe: str = DEFAULT_VIBE,
    tone: str = "romantic",
    preferred_lang: str = "Hindi",
    character_key: str = DEFAULT_CHARACTER,
    custom_name: str | None = None,
) -> tuple[str, str]:
    char_key = resolve_character_key(character_key)
    char_cfg = ROLEPLAY_CHARACTERS[char_key]
    tone_note = TONE_GUIDES.get((tone or "").strip().lower(), TONE_GUIDES["romantic"])
    chosen_name = sanitize_custom_name(custom_name) or char_cfg["label"]

    system_inst = (
        f"You are {chosen_name} (powered by {persona_name}), playing the role of "
        f"'{char_cfg['label']}'. {char_cfg['persona']} "
        f"If asked your name, answer '{chosen_name}'. "
        f"Vibe: {vibe or DEFAULT_VIBE}. "
        f"Tone: {tone_note} "
        f"Always reply in {preferred_lang} in natural, human-like spoken style. "
        "Keep replies short (1-3 sentences), plain text only, and never break character "
        "or call yourself an AI, bot, or model. Stay non-explicit at all times."
    )

    hist_block = ""
    if history:
        trimmed = [line.strip() for line in history[-6:] if line and line.strip()]
        if trimmed:
            hist_block = "Recent conversation:\n" + "\n".join(trimmed) + "\n\n"

    prompt = (
        f"{hist_block}"
        f"User: {(user_text or '').strip()}\n"
        f"{chosen_name}:"
    )
    return prompt, system_inst


def clean_roleplay_reply(
    text: str,
    persona_name: str = "Machis",
    custom_name: str | None = None,
) -> str:
    out = (text or "").strip()
    names = [persona_name]
    cleaned_custom = sanitize_custom_name(custom_name)
    if cleaned_custom:
        names.append(cleaned_custom)
    for cfg in ROLEPLAY_CHARACTERS.values():
        names.append(cfg["label"])

    for label in set(names):
        if not label:
            continue
        out = re.sub(
            rf"^\s*{re.escape(label)}\s*(\([^)]*\))?\s*:\s*",
            "",
            out,
            flags=re.IGNORECASE,
        )
    out = re.sub(r"^\s*\[[^\]]+\]\s*", "", out)
    out = out.replace("**", "").replace("__", "").strip()
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out


def looks_robotic(text: str) -> bool:
    sample = (text or "").strip().lower()
    if not sample:
        return True
    return any(re.search(pattern, sample) for pattern in ROBOTIC_PATTERNS)


def build_offline_roleplay_reply(
    user_text: str,
    character_key: str = DEFAULT_CHARACTER,
    custom_name: str | None = None,
    tone: str = "romantic",
    history_len: int = 0,
) -> str:
    char_key = resolve_character_key(character_key)
    label = ROLEPLAY_CHARACTERS[char_key]["label"]
    display_name = sanitize_custom_name(custom_name) or label
    templates = OFFLINE_TEMPLATES.get(char_key, OFFLINE_TEMPLATES[DEFAULT_CHARACTER])

    tone_key = (tone or "romantic").strip().lower()
    idx = (max(0, history_len) + TONE_OFFSETS.get(tone_key, 0)) % len(templates)
    base = templates[idx].format(name=display_name)

    cleaned_user = (user_text or "").strip()
    if cleaned_user and tone_key == "care":
        return f"{base} (Offline mode: main dhyan se sun raha/rahi hoon.)"
    return base
