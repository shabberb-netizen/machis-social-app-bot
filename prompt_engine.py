import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CODES_FILE = BASE_DIR / "prompt_codes.json"


class PromptEngine:
    def __init__(self, codes_file: str | Path | None = None):
        self.codes_file = Path(codes_file) if codes_file else DEFAULT_CODES_FILE
        self.presets: dict[str, str] = {}
        self.codes: dict[str, str] = self.presets
        self.reload()

    def reload(self) -> dict[str, str]:
        if not self.codes_file.exists():
            self.presets = {}
            self.codes = self.presets
            return self.presets

        raw_text = self.codes_file.read_text(encoding="utf-8-sig").strip()
        if not raw_text:
            self.presets = {}
            self.codes = self.presets
            return self.presets

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            self.presets = {}
            self.codes = self.presets
            return self.presets

        if not isinstance(data, dict):
            self.presets = {}
            self.codes = self.presets
            return self.presets

        self.presets = {
            str(k).strip().lower(): str(v).strip()
            for k, v in data.items()
            if str(k).strip() and str(v).strip()
        }
        self.codes = self.presets
        return self.presets

    @staticmethod
    def _contains_phrase(haystack: str, phrase: str) -> bool:
        escaped = re.escape(phrase.strip())
        if not escaped:
            return False
        pattern = rf"(?<!\w){escaped}(?!\w)"
        return re.search(pattern, haystack) is not None

    def build_text_prompt(self, text: str) -> tuple[str, list[str]]:
        raw = " ".join((text or "").strip().split())
        if not raw:
            return "", []

        clean = raw.lower()
        matched_keys: list[str] = []
        parts: list[str] = []
        seen_parts: set[str] = set()

        # Lambe phrases pehle match karein taaki specific presets priority lein
        ordered_items = sorted(
            self.presets.items(),
            key=lambda item: len(item[0].replace("_", " ")),
            reverse=True,
        )

        for key, desc in ordered_items:
            key_words = " ".join(key.replace("_", " ").split())
            if self._contains_phrase(clean, key) or self._contains_phrase(clean, key_words):
                matched_keys.append(key)
                if desc not in seen_parts:
                    seen_parts.add(desc)
                    parts.append(desc)

        if not parts:
            return raw, []

        final_prompt = f"{raw}, " + ", ".join(parts)
        return final_prompt, matched_keys
