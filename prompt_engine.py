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
        def reload(self) -> dict[str, str]:
        target = self.codes_file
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
{
  "LOCK100": "100% identical copy across reference and output, locked identity, consistent outfit, lens, lighting, and setting",

  "NS1": "soft sheer net saree",
  "NS2": "fine transparent net saree",
  "NS3": "organza net saree",
  "NS4": "soft tulle net saree",
  "NS5": "embroidered net saree",
  "NS6": "floral net saree",
  "NS7": "sequin net saree",
  "NS8": "crystal net saree",
  "NS9": "lace net saree",
  "NS10": "designer net saree",

  "BW1": "classic black two-piece bikini, editorial beach styling",
  "BW2": "pastel two-piece bikini with sheer cover-up",
  "BW3": "halter-neck bikini set, clean pool lighting",
  "BW4": "high-cut one-piece swimsuit, resort styling",
  "BW5": "sporty racerback swimwear, clean studio or pool aesthetic",
  "BW6": "minimalist neutral swimwear with linen wrap",

  "OD1": "two-piece co-ord dress set, clean tailoring",
  "OD2": "single-piece midi dress, flowing silhouette",
  "OD3": "single-piece bodycon dress, smooth fabric",
  "OD4": "formal shirt and tailored trousers",
  "OD5": "casual button-down shirt and jeans",
  "OD6": "langa voni traditional south indian skirt and blouse with dupatta",
  "OD7": "chudidar salwar kameez with matching dupatta",
  "OD8": "punjabi suit with patiala salwar and dupatta",
  "OD9": "sculpted paper-craft editorial dress, pleated textures",

  "UG1": "plain cotton bra, clean tailoring",
  "UG2": "lace-trimmed bra, soft neutral tone",
  "UG3": "seamless bralette, minimal styling",
  "UG4": "matching cotton panty, clean edges",
  "UG5": "high-waist briefs, soft fabric",
  "UG6": "matching bra and panty set, neutral palette",
  "UG7": "men's classic cotton briefs underwear",
  "UG8": "men's woven boxer shorts underwear",

  "CA1": "top view, overhead bird-eye camera angle",
  "CA2": "right side profile view, camera on right flank",
  "CA3": "left side profile view, camera on left flank",
  "CA4": "bottom view, low-angle worm-eye perspective",
  "CA5": "eye-level straight-on camera view",
  "CA6": "three-quarter angle view, natural depth",
  "CA7": "over-the-shoulder rear-angled view",
  "CA8": "camera zoom in, tight portrait crop",
  "CA9": "camera zoom out, wide environmental frame",
  "CL16": "16mm ultra-wide lens, expansive perspective",
  "CL24": "24mm wide-angle lens, environmental context",
  "CL35": "35mm documentary lens, natural framing",
  "CL50": "50mm standard prime lens, balanced proportions",
  "CL85": "85mm portrait lens, soft background bokeh",
  "CL135": "135mm telephoto lens, compressed background",
  "CLM1": "macro lens, fine fabric and texture detail",

  "BG1": "middle-class Indian bedroom, natural light",
  "BG2": "traditional Indian home interior, warm wood",
  "BG3": "modern bedroom, soft daylight",
  "BG4": "plain studio backdrop",
  "BG5": "outdoor garden pathway, soft foliage",
  "BG6": "balcony overlooking neighborhood",
  "BG7": "living room with natural window light",
  "BG8": "bathroom mirror setting, soft lighting",
  "BG101": "infinity pool deck at sunset with warm reflections",
  "BG102": "private tropical resort courtyard with palm shadows",
  "BG103": "clean minimalist plaster wall with soft afternoon sunlight",
  "BG104": "coastal balcony overlooking calm blue sea and horizon",
  "BG105": "warm indoor dressing room with full-length mirror",

  "HS1": "two-story residential house exterior, driveway and gate",
  "HS2": "traditional courtyard house, tiled roof and verandas",
  "HS3": "modern glass-and-concrete villa exterior",
  "TR1": "dense green trees and leafy canopy, dappled light",
  "TR2": "tall coconut palms along tropical path",
  "TR3": "flowering neem and banyan trees in park",
  "PL1": "outdoor swimming pool with clear turquoise water",
  "PL2": "resort pool deck with loungers and umbrellas",
  "PL3": "night-lit swimming pool with blue reflections",

  "A1": "straight standing front view, natural posture",
  "B1": "clean studio backdrop, subtle neutral tone",
  "C1": "cinematic color balance, natural contrast",
  "D1": "documentary candid framing, sharp focus",
  "E1": "editorial magazine composition, balanced margins",
  "F1": "full-length standing frame, even weight distribution",
  "G1": "golden hour warm edge light, soft shadows",
  "H1": "natural hair texture, realistic strands",
  "I1": "indoor natural window illumination",
  "J1": "minimalist jewelry styling, subtle reflections",
  "K1": "key light from front-side, soft fill",
  "L1": "soft natural daylight with gentle shadows",
  "L2": "warm golden hour sunlight with soft glow",
  "M1": "calm peaceful mood, soft natural tones",
  "N1": "lush green outdoor park, diffused daylight",
  "O1": "clean tailored outfit silhouette",
  "P1": "relaxed natural pose, unforced expression",
  "Q1": "high-resolution crisp detail, no watermark",
  "R1": "subtle rim light outlining subject edges",
  "S1": "photorealistic photograph, sharp focus",
  "T1": "textured fabric weave, realistic folds",
  "U1": "upward natural gaze, calm poise",
  "V1": "vertical 9:16 framing, clean headroom",
  "W1": "walking toward camera, natural stride",
  "X1": "soft atmospheric depth, gentle bokeh",
  "Y1": "relaxed balanced stance, calm breathing",
  "Z1": "full-body wide frame"
}
