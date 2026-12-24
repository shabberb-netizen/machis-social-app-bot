import json
import re
from pathlib import Path

RAW_FILE = Path("raw_codes.txt")
OUT_FILE = Path("prompt_codes.json")

codes: dict[str, str] = {}

# 1. Core / override codes
codes["LOCK100"] = (
    "100% identical copy across image 1 and image 2, locked face identity, "
    "exact same outfit, pose, camera lens, lighting, background, zero variation"
)
codes["C2"] = "traditional silk saree with subtle gold border"
codes["S1"] = "photorealistic photograph, natural daylight, sharp focus"

# 2. Parse all lines like "• A1: ...", "1. W1 – ...", "NS1 – ...", "CL1 – ..."
if RAW_FILE.exists():
    text = RAW_FILE.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?:^|\n)\s*(?:\d+\.\s*)?[•*-]?\s*([A-Z]{1,4}\d{1,3})\s*[:\-–—]+\s*(.+)",
        re.IGNORECASE,
    )
    for key, val in pattern.findall(text):
        k = key.strip().upper()
        v = val.strip().rstrip(",")
        if k and v and not v.lower().startswith("http"):
            codes[k] = v

# 3. Extra categories you asked for earlier (BW, OD, UG, CA, CL-lens, HS, TR, PL)
extra = {
    "BW1": "classic black two-piece bikini, editorial beach styling",
    "BW2": "pastel two-piece bikini with sheer cover-up",
    "BW3": "halter-neck bikini set, clean pool lighting",
    "BW4": "high-cut one-piece swimsuit, resort styling",
    "BW5": "sporty racerback swimwear, clean studio or pool aesthetic",
    "OD1": "two-piece co-ord dress set, clean tailoring",
    "OD2": "single-piece midi dress, flowing silhouette",
    "OD4": "formal shirt and tailored trousers",
    "OD6": "langa voni traditional south indian skirt and blouse with dupatta",
    "OD7": "chudidar salwar kameez with matching dupatta",
    "OD8": "punjabi suit with patiala salwar and dupatta",
    "OD9": "sculpted paper-craft editorial dress, pleated textures",
    "CA1": "top view, overhead bird-eye camera angle",
    "CA2": "right side profile view, camera on right flank",
    "CA3": "left side profile view, camera on left flank",
    "CA4": "bottom view, low-angle worm-eye perspective",
    "CA8": "camera zoom in, tight portrait crop",
    "CA9": "camera zoom out, wide environmental frame",
    "CL35": "35mm documentary lens, natural framing",
    "CL50": "50mm standard prime lens, balanced proportions",
    "CL85": "85mm portrait lens, soft background bokeh",
    "CL135": "135mm telephoto lens, compressed background",
    "HS1": "two-story residential house exterior, driveway and gate",
    "TR1": "dense green trees and leafy canopy, dappled light",
    "PL1": "outdoor swimming pool with clear turquoise water",
    "BG101": "infinity pool deck at sunset with warm reflections",
    "BG105": "warm indoor dressing room with full-length mirror",
}
for k, v in extra.items():
    codes.setdefault(k, v)

OUT_FILE.write_text(
    json.dumps(codes, indent=2, ensure_ascii=False),
    encoding="utf-8",
)
print(f"Done! Wrote {len(codes)} codes to {OUT_FILE}")
