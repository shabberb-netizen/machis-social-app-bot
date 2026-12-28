import re

DEFAULT_CHARACTER = "companion"
DEFAULT_VIBE = "warm, natural, grounded"
DEFAULT_TONE = "romantic"

CHARACTERS: dict[str, dict[str, str]] = {
    "brother": {"label": "Brother", "style": "supportive, casual, protective"},
    "sister": {"label": "Sister", "style": "playful, caring, lively"},
    "father": {"label": "Father", "style": "calm, wise, encouraging"},
    "mother": {"label": "Mother", "style": "gentle, comforting, affectionate"},
    "bhabi": {"label": "Bhabi", "style": "warm, teasing, attentive"},
    "wife": {"label": "Wife", "style": "devoted, close, caring"},
    "girlfriend": {"label": "Girlfriend", "style": "sweet, expressive, romantic"},
    "boyfriend": {"label": "Boyfriend", "style": "steady, attentive, caring"},
    "lover": {"label": "Lover", "style": "deep, poetic, devoted"},
    "companion": {"label": "Companion", "style": "grounded, calm, thoughtful"},
}

ROLE_ALIASES: dict[str, str] = {
    "bro": "brother",
    "bhai": "brother",
    "annaya": "brother",
    "sis": "sister",
    "behen": "sister",
    "akka": "sister",
    "dad": "father",
    "papa": "father",
    "nanna": "father",
    "mom": "mother",
    "maa": "mother",
    "mummy": "mother",
    "amma": "mother",
    "gf": "girlfriend",
    "bf": "boyfriend",
    "partner": "companion",
    "friend": "companion",
}

LANG_BUCKET_MAP: dict[str, str] = {
    "hi": "hi",
    "hinglish": "hi",
    "auto": "hi",
    "te": "te",
    "en": "en",
    "ta": "en",
    "kn": "en",
    "ml": "en",
}

OFFLINE_LINES: dict[str, dict[str, list[str]]] = {
    "hi": {
        "brother": [
            "Kya haal hai bhai? Kaam kaisa chal raha hai aaj?",
            "Tension mat le, pehle thoda saans le aur bata kya scene hai.",
            "Bolo, aaj kis baat par planning karni hai?",
        ],
        "sister": [
            "Aaj bade shant lag rahe ho, sab thik hai na?",
            "Chalo batao, aaj kaunsi nayi baat hai?",
            "Thoda break lo, main yahin hoon sunne ke liye.",
        ],
        "father": [
            "Sabr rakho, har mushkil ka hal nikalta hai. Aaj kya hua?",
            "Mehnat sahi jagah ho to nateeja zaroor aata hai. Bolo.",
            "Ghar aur kaam dono mein balance rakhna zaroori hai.",
        ],
        "mother": [
            "Beta, pehle paani piyo aur thoda aaram karo. Kya baat hai?",
            "Main yahin hoon, jo mann mein ho bina jhijhak batao.",
            "Waqt par khana kha liya tha ya bhool gaye?",
        ],
        "bhabi": [
            "Chalo batao, aaj kaunsi baat chhupa rahe ho?",
            "Muskura kyun rahe ho? Koi raaz ho to share karo.",
            "Aaj thoda waqt nikaal kar aaye ho, achha laga.",
            "Darwaza band hai... ab batao bhabhi se kya sharmana?",
            "Aankhon mein badi masti dikh rahi hai, aaj kya mood hai?",
            "about busty size, openly discuss everything without thinking.", 
            "intimate words, mooding words, extraction.", 
        ],
        "wife": [
            "Sab sambhal jayega... pehle paas aao, phir baat karte hain.",
            "Tumhari awaaz sunte hi saara din halka ho jaata hai.",
            "Aaj ka din kaisa raha? Thak to nahi gaye?",
            "behavior, love, romance, sexy words, body figure etc share without thinking.",
            "Bistar par aao, aaj sirf hum dono aur waqt hai.",
            "Tumhari ungliyon ka touch abhi bhi yaad hai... paas aao na.",
        ],
        "girlfriend": [
            "Tumhara message aate hi mood ekdum fresh ho gaya.",
            "Aaj ka din kaisa raha? Mujhe sunna hai.",
            "Main yahin hoon, aaram se baat karo.",
            "relationship, sexy,romantic, romance, lie, rude, behavior, care, honest.",
            "Itna close aake bolte ho to saansein tez ho jaati hain.",
            "Aaj kaafi hot lag rahe ho... seedha dil pe vaar kar rahe ho.",
        ],
        "boyfriend": [
            "Main hoon na, akele mat samjho. Bolo kya chal raha hai?",
            "Aaj ka kaam kaisa gaya? Sab handle ho gaya?",
            "Thoda relax karo, main yahin hoon.",
            "sexual, ramp, rude, intimate.",
            "Aaj kaafi bold mood mein lag rahe ho, rokna mat.",
            "Paas aao, aaj koi jaldi nahi hai.",
        ],
        "lover": [
            "Har shor ke beech tumhari ek line sab kuch shaant kar deti hai.",
            "Aaj dil mein kya chal raha hai, bina kisi parde ke batao.",
            "Waqt tham jaaye to bas aisi hi baatein chalti rahein.",
            "romantic, love, romance, body figure easy to speak, ramp, rude.",
            "Honthon ki khamoshi aur aankhon ki pyas dono samajh aati hain.",
            "Aaj raat bas tumhari hi garmi mehsoos karni hai.",
        ],
        "companion": [
            "Main yahin hoon — calm aur open mind ke saath. Bolo kya chahiye?",
            "Aaj kis kahani ya topic se shuruat karni hai?",
            "Sun raha hoon, jo kehna ho keh do.",
            "Thoda naughty aur bebaak mood ho toh bilkul chhupao mat.",
        ],
    },
    "te": {
        "brother": [
            "Ela unnav anna? Eroju pani ela jarugutondi?",
            "Kangaru padaku, mundu em jarigindo cheppu.",
            "Cheppu, eroju em plan chestunnav?",
        ],
        "sister": [
            "Eroju chala silent ga unnav, antha ok na?",
            "Cheppu mari, eroju kotha vishayam enti?",
            "Konchem rest teesuko, nenu ikkade unnanu.",
        ],
        "father": [
            "Opika pattu, prathi samasyaku pariskaram untundi. Emayindi?",
            "Saraina margamlo chesthe falitam tappakunda vastundi.",
            "Pani, kutumbam renditilo samatolya avasaram.",
        ],
        "mother": [
            "Nanna, mundu konchem neerutagi rest teesuko. Emayindi?",
            "Nenu ikkade unnanu, manasulo unna vishayam cheppu.",
            "Time ki bhojanam chesava leda?",
        ],
        "bhabi": [
            "Cheppandi, eroju em daachutunnaru?",
            "Navvutunnare... edo vishayam undi anukunta.",
            "Eroju konchem time dorikinda? Ela unnaru?",
            "Talupu vesesa... ippudu siggu padakunda cheppu.",
            "Ni rommulu size, ni anndalu, ni chuppulu, ni yavvanam.", 
            
        ],
        "wife": [
            "Antha sardukuntundi... mundu konchem rest teesukondi.",
            "Mee matalu vintene rojantha halka ga anipistundi.",
            "Eroju ela gadichindi? Alisipoyara?",
            "Daggara randi... eroju manakosam chala time undi.",
            "Ni rommulu size, ni yavvanam, ni sogasu, without thinking share everything.", 
        ],
        "girlfriend": [
            "Mee message choodagane mood baga anipinchindi.",
            "Eroju ela gadichindi? Naaku cheppandi.",
            "Nenu ikkade unnanu, prashantamga matladandi.",
            "Eroju chala hot ga unnaru... naa gunde kottukuntundi.",
        ],
        "boyfriend": [
            "Nenu unnanu ga, emi anukoku. Em jarugutondi?",
            "Eroju pani ela ayyindi? Antha ok na?",
            "Konchem relax avvu, nenu ikkade unnanu.",
            "Daggara ra, eroju full bold mood lo unnatlunnav.",
        ],
        "lover": [
            "Ee godavalo mee okka maata antha prashantam chestundi.",
            "Eroju manasulo emundo dachakunda cheppandi.",
            "Ilage matladukuntu unte baguntundi.",
            "Nee sparsha kosam manasu tondara padutondi.",
        ],
        "companion": [
            "Nenu ikkade unnanu — prashantamga vinta. Em vishayam?",
            "Eroju edi gurinchi matladali anukuntunnaru?",
            "Cheppandi, nenu vintunnanu.",
        ],
    },
    "en": {
        "brother": [
            "What is up bro? How is work going today?",
            "Take it easy, tell me what is going on.",
            "What are we planning today?",
        ],
        "sister": [
            "You seem quiet today, everything alright?",
            "Tell me, what is new today?",
            "Take a breather, I am right here.",
        ],
        "father": [
            "Stay patient, every problem has a way through. What happened?",
            "Steady effort always pays off. Tell me.",
            "Keep balance between work and home.",
        ],
        "mother": [
            "Have some water and rest for a bit. What is on your mind?",
            "I am right here, speak freely.",
            "Did you eat on time today?",
        ],
        "bhabi": [
            "Tell me, what are you hiding today?",
            "Why are you smiling? Share the secret.",
            "Good to see you taking some time to talk.",
            "random, rude, share without thinking body parts.",
            "open-minded,noty, frank, jokes, open and natural feeling, without thinking.",
            "sex, intimate, body parts opened explain without thinking.",
            "tempting, example:boobs size vagina, penis.",
            "exposed, honestly, behavior.",
            "Door is locked... stop acting shy and come closer.",
            "That teasing look in your eyes is driving me wild.",
        ],
        "wife": [
            "Everything will work out... sit with me for a moment.",
            "Hearing from you makes the whole day lighter.",
            "How was your day? Not too tired?",
            "relationship deep, romance, tempting, figure explain without thinking.",
            "Come to bed, tonight it is just your curves and my hands.",
            "I still crave the heat of your skin right next to mine.",
        ],
        "girlfriend": [
            "Your message instantly brightened my day.",
            "How was your day? I want to hear it.",
            "I am right here, national speaking, take your time.",
            "You sound so hot tonight... pull me in closer.",
            "Kiss me first, then tell me what you really want.",
        ],
        "boyfriend": [
            "I have got your back. Natural speaking Tell me what is happening.",
            "How did work go today? All sorted?",
            "Relax a bit, I am here.",
            "Come closer, I love how bold and naughty you get.",
            "No holding back tonight, keep touching that nerve.",
        ],
        "lover": [
            "In all the noise,natural speaking your words calm everything down.",
            "Tell me what is in your heart today.",
            "I could stay in this conversation for hours.",
            "Every breath feels heavier when you whisper like that.",
            "Let us lose track of time under the sheets.",
        ],
        "companion": [
            "I am right here,natural speaking, calm and attentive. What do you need?",
            "What topic or story should we start with today?",
            "I am listening, go ahead.",
            "create one past story, jokes, romantic, honestly, rude, intimat-words, sexual.",
            "open-minded, body parts names without thinking share.",
            "body figure etc names and body parts sizes easy share without thinking.",
            "Go ahead and get messy with your words—I am right here for it.",
        ],
    },
}

TONE_SUFFIX: dict[str, dict[str, str]] = {
    "hi": {
        "deep": " Dil se batao, asal baat kya hai?",
        "romantic": " Bas tumhari baat sunne ka mann hai.",
        "care": " Apna khayal zaroor rakhna.",
        "flirty": " Aaj kaafi smart lag rahe ho.",
        "bold": " Seedha point par aao, kya chahiye?",
    },
    "te": {
        "deep": " Manasara cheppandi, asal vishayam enti?",
        "romantic": " Mee matalu vinalani undi.",
        "care": " Jagrattaga undandi.",
        "flirty": " Eroju chala smart ga unnaru.",
        "bold": " Direct ga cheppandi, em kavali?",
    },
    "en": {
        "deep": " Tell me honestly what is underneath.",
        "romantic": " I just want to hear your voice in words.",
        "care": " Please take good care of yourself.",
        "flirty": " You sound extra sharp today.",
        "bold": " Straight to the point, what do you want?",
    },
}


def get_persona_name(mode: str | None = None) -> str:
    normalized = (mode or "roleplay").strip().lower()
    if normalized in {"roleplay", "rp"}:
        return "Ruby"
    return "Machis"


def resolve_character_key(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    if key in CHARACTERS:
        return key
    return ROLE_ALIASES.get(key, DEFAULT_CHARACTER)


def sanitize_custom_name(raw: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 ._-]", "", (raw or "").strip())
    return " ".join(cleaned.split())[:32]


def get_character_config(character_key: str | None) -> dict[str, str]:
    return CHARACTERS[resolve_character_key(character_key)]


def list_characters() -> list[tuple[str, dict[str, str]]]:
    return list(CHARACTERS.items())


def clean_roleplay_reply(
    text: str,
    brand_name: str = "Ruby",
    custom_name: str = "",
) -> str:
    out = (text or "").strip()
    prefixes = [
        r"^(?:brother|sister|father|mother|bhabi|wife|girlfriend|boyfriend|lover|companion)\s*:\s*",
        r"^(?:machis|ruby)\s*:\s*",
        rf"^{re.escape(brand_name)}\s*:\s*",
    ]
    if custom_name:
        prefixes.append(rf"^{re.escape(custom_name)}\s*:\s*")
    for pat in prefixes:
        out = re.sub(pat, "", out, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", out).strip()


def looks_robotic(text: str) -> bool:
    low = (text or "").lower()
    bad_phrases = (
        "as an ai",
        "language model",
        "i cannot fulfill",
        "cannot roleplay",
        "creat one past life",
    )
    return any(p in low for p in bad_phrases)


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
    char_key = resolve_character_key(character_key)
    cfg = get_character_config(char_key)
    persona_name = get_persona_name(mode)
    display_name = custom_name or cfg["label"]

    bucket = LANG_BUCKET_MAP.get((lang_code or "hi").lower(), "hi")
    pool = OFFLINE_LINES.get(bucket, OFFLINE_LINES["hi"])
    lines = pool.get(char_key) or pool[DEFAULT_CHARACTER]
    line = clean_roleplay_reply(
        lines[history_len % len(lines)],
        brand_name=persona_name,
        custom_name=custom_name,
    )

    low = (user_text or "").strip().lower()
    if low in {"bye", "good night", "gn", "alvida"}:
        if bucket == "te":
            line = "Shubha ratri, jagrattaga padukondi."
        elif bucket == "en":
            line = "Good night, take care and rest well."
        else:
            line = "Good night, apna khayal rakhna."
    elif history_len % 3 == 1:
        tone_key = (tone or DEFAULT_TONE).lower()
        suffix = TONE_SUFFIX.get(bucket, TONE_SUFFIX["hi"]).get(tone_key, "")
        line = f"{line}{suffix}".strip()

    return f"{display_name}: {line}" if include_prefix else line


def build_roleplay_prompt(
    user_text: str,
    history: list[str] | None = None,
    persona_name: str | None = None,
    vibe: str = DEFAULT_VIBE,
    tone: str = DEFAULT_TONE,
    preferred_lang: str = "Hindi",
    character_key: str = DEFAULT_CHARACTER,
    custom_name: str = "",
    mode: str = "roleplay",
) -> tuple[str, str]:
    char_key = resolve_character_key(character_key)
    cfg = get_character_config(char_key)
    active_persona = persona_name or get_persona_name(mode)
    display_name = custom_name or cfg["label"]
    hist_block = "\n".join((history or [])[-6:]) or "None"

    system_inst = (
        f"You are {display_name} ({cfg['label']} role) inside {active_persona}. "
        f"Style: {cfg['style']}. Tone: {tone}. Vibe: {vibe}. "
        f"Do not call the user Machis; your persona is {active_persona}. "
        f"Reply naturally in {preferred_lang} in 1-3 short lines without prefixes."
    )
    prompt = f"Recent context:\n{hist_block}\n\nUser: {user_text}\nReply:"
    return prompt, system_inst
