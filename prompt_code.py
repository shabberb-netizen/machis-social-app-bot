import json
import re
from pathlib import Path

_DATA_FILE = Path(__file__).with_name("prompt_codes.json")

FALLBACK_CODES: dict[str, str] = {
    "L1": "Soft natural daylight with gentle shadows",
    "NS1": "soft sheer net saree",
    "NS5": "embroidered net saree",
    "Z1": "full-body wide frame",
    "Y1": "mountain pose",
    "W1": "walking toward camera",
}


def _load_codes() -> dict[str, str]:
    codes = dict(FALLBACK_CODES)
    if not _DATA_FILE.exists():
        return codes
    try:
        raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k, v in raw.items():
                codes[str(k).strip().upper()] = str(v).strip()
    except Exception as exc:
        print(f"Warning: failed to load prompt_codes.json ({exc})")
    return codes


ALL_CODES: dict[str, str] = _load_codes()
PROMPT_CODES: dict[str, str] = ALL_CODES

# Matches codes like A1, B12, NS5, WF100, Q7, Z10
_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def expand_prompt_codes(text: str) -> str:
    if not text or not ALL_CODES:
        return text or ""
    return _CODE_RE.sub(
        lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
