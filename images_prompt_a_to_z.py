import re

CODES: dict[str, str] = {
    "A1": "straight standing front view, natural posture",
    "A3": "one hand on waist, confident angle",
    "B1": "classic round-neck blouse, clean tailoring",
    "C2": "traditional silk saree with subtle gold border",
    "S1": "photorealistic photograph, natural daylight, sharp focus",
    "LOCK100": (
        "100% identical copy across image 1 and image 2, locked face identity, "
        "exact same outfit, pose, camera lens, lighting, background, zero variation"
    ),
}

_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?)|LOCK100)\b", re.IGNORECASE)


def expand_prompt_codes(text: str) -> str:
    if not text:
        return text
    return _CODE_RE.sub(
        lambda m: CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
