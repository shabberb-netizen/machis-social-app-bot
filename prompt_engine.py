import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CODES_FILE = BASE_DIR / "prompt_codes.json"


class PromptEngine:
    def __init__(self, codes_file: str | Path | None = None):
        self.codes_file = Path(codes_file) if codes_file else DEFAULT_CODES_FILE
        self.presets: dict[str, str] = {}
        self.reload()
        
def reload_codes() -> dict[str, str]:
    return prompt_engine.reload()

    def reload(self) -> dict[str, str]:
        if not self.codes_file.exists():
            self.presets = {}
            return self.presets
        raw_text = self.codes_file.read_text(encoding="utf-8-sig").strip()
        if not raw_text:
            self.presets = {}
            return self.presets
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            self.presets = {}
            return self.presets
        if not isinstance(data, dict):
            self.presets = {}
            return self.presets
        self.presets = {
            str(k).strip().lower(): str(v).strip()
            for k, v in data.items()
            if str(k).strip() and str(v).strip()
        }
        return self.presets

    def build_text_prompt(self, text: str) -> tuple[str, list[str]]:
        clean = (text or "").strip().lower()
        if not clean:
            return "", []

        matched_keys: list[str] = []
        parts: list[str] = []

        # Pehle exact phrase / keyword match
        for key, desc in self.presets.items():
            key_words = key.replace("_", " ")
            if key in clean or key_words in clean:
                matched_keys.append(key)
                parts.append(desc)

        # Agar kuch bhi match nahi hua to user ka raw text hi clean prompt banega
        if not parts:
            return text.strip(), []

        # User ki extra details bhi preserve rakho
        final_prompt = f"{text.strip()}, " + ", ".join(parts)
        return final_prompt, matched_keys
