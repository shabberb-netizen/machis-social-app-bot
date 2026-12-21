import re

PROMPT_CODES = {
    # Saree fabric codes (NS1 - NS10)
    "NS1": "soft sheer net saree",
    "NS2": "fine transparent net saree",
    "NS3": "organza net saree",
    "NS4": "soft tulle net saree",
    "NS5": "embroidered net saree",
    "NS6": "floral net saree",
    "NS7": "sequin net saree",
    "NS8": "crystal net saree",
    "NS9": "lace net saree",
    "NS10": "premium designer net saree",
    # Zoom & framing codes (Z1 - Z10)
    "Z1": "full-body wide frame",
    "Z2": "full-body medium-distance frame",
    "Z3": "three-quarter body frame",
    "Z4": "knee-up frame",
    "Z5": "thigh-up frame",
    "Z6": "waist-up frame",
    "Z7": "chest-up frame",
    "Z8": "shoulder-up frame",
    "Z9": "face close-up",
    "Z10": "extreme face close-up",
    # Yoga & calm poses (Y1 - Y10)
    "Y1": "mountain pose",
    "Y2": "tree pose",
    "Y3": "extended side-angle pose",
    "Y4": "triangle pose",
    "Y5": "warrior one pose",
    "Y6": "warrior two pose",
    "Y7": "reverse warrior pose",
    "Y8": "standing forward fold",
    "Y9": "gentle standing stretch",
    "Y10": "hands raised overhead",
    # Walking & movement poses (W1 - W10)
    "W1": "walking toward camera",
    "W2": "walking away from camera",
    "W3": "walking from left to right",
    "W4": "walking from right to left",
    "W5": "slow graceful walking",
    "W6": "confident runway walk",
    "W7": "natural casual walk",
    "W8": "traditional saree walk",
    "W9": "walking while holding pallu",
    "W10": "walking while holding dupatta",
}

_CODE_PATTERN = re.compile(
    r"\b(NS(?:10|[1-9])|Z(?:10|[1-9])|Y(?:10|[1-9])|W(?:10|[1-9]))\b",
    re.IGNORECASE,
)


def expand_prompt_codes(text: str) -> str:
    return _CODE_PATTERN.sub(
        lambda m: PROMPT_CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
