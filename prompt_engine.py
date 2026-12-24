import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CODES_FILE = BASE_DIR / "prompt_codes.json"
FALLBACK_CODES_FILE = BASE_DIR / "prompt_code.json"

_CODE_RE = re.compile(r"\b(LOCK100|[A-Z]{1,3}\d{1,3})\b", re.IGNORECASE)


class PromptEngine:
    def __init__(self, codes_file: str | Path | None = None):
        if codes_file is not None:
            self.codes_file = Path(codes_file)
        elif DEFAULT_CODES_FILE.exists():
            self.codes_file = DEFAULT_CODES_FILE
        else:
            self.codes_file = FALLBACK_CODES_FILE

        self.codes: dict[str, str] = {}
        self.reload()

    def reload(self) -> dict[str, str]:
        target = self.codes_file
        if not target.exists() and FALLBACK_CODES_FILE.exists():
            target = FALLBACK_CODES_FILE
        if not target.exists():
            self.codes = {}
            return self.codes

        raw_text = target.read_text(encoding="utf-8-sig").strip()
        if not raw_text:
            self.codes = {}
            return self.codes

        try:
            raw = json.loads(raw_text)
        except json.JSONDecodeError:
            self.codes = {}
            return self.codes

        if not isinstance(raw, dict):
            self.codes = {}
            return self.codes

        self.codes = {
            str(k).strip().upper(): str(v).strip()
            for k, v in raw.items()
            if str(k).strip()
        }
        return self.codes

    def expand_text(self, text: str) -> str:
        if not text or not self.codes:
            return text
        return _CODE_RE.sub(
            lambda m: self.codes.get(m.group(0).upper(), m.group(0)),
            text,
        )

    def build_image_prompt(self, text: str) -> tuple[str, list[str], list[str]]:
        tokens = [t.strip().upper() for t in re.split(r"[\s,]+", text or "") if t.strip()]
        matched: list[str] = []
        unknown: list[str] = []
        parts: list[str] = []

        for tok in tokens:
            if tok in self.codes:
                matched.append(tok)
                parts.append(self.codes[tok])
            elif _CODE_RE.fullmatch(tok):
                unknown.append(tok)
            else:
                parts.append(tok)

        return ", ".join(parts), matched, unknown


_DEFAULT_ENGINE = PromptEngine()


def expand_prompt_codes(text: str) -> str:
    return _DEFAULT_ENGINE.expand_text(text)
