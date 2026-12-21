import json
import re
from pathlib import Path

_DATA_FILE = Path(__file__).with_name("prompt_codes.json")

def _load_codes() -> dict[str, str]:
    if not _DATA_FILE.exists():
        return {}
    data = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return {str(k).upper(): str(v) for k, v in data.items()}

ALL_CODES: dict[str, str] = _load_codes()

# Matches codes like A1, B12, C2, NS1, PF10, BP3, WF4, Z100
_CODE_RE = re.compile(r"\b([A-Z]{1,2}(?:100|[1-9][0-9]?))\b", re.IGNORECASE)

def expand_prompt_codes(text: str) -> str:
    if not text or not ALL_CODES:
        return text
    return _CODE_RE.sub(
        lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
L1 - L25: Lighting, Shadows & Color Tones
• L1: Soft natural daylight with gentle shadows

• L2: Warm golden hour sunlight with soft glow

• L3: Dramatic moody lighting with deep shadows

• L4: Bright clean studio softbox lighting

• L5: Soft diffused window light indoors

• L6: Vibrant neon lights and colorful evening glow

• L7: Cool blue hour twilight lighting

• L8: Crisp rim light outlining subject edges

• L9: Warm candlelit or lantern amber glow

• L10: Overcast sky soft diffused illumination

• L11: High-contrast chiaroscuro dramatic light

• L12: Sunbeams filtering through foliage or blinds

• L13: Warm vintage film color tone

• L14: Crisp sharp subject focus with soft bokeh

• L15: Dreamy soft glow with gentle highlight bloom

• L16: Rich jewel-toned color grading

• L17: Soft pastel airy lighting palette

• L18: High-contrast black and white monochrome

• L19: Warm earthy terracotta and bronze tones

• L20: Cool cyan and teal cinematic color grade

• L21: Soft morning mist light diffusion

• L22: Direct retro camera flash lighting

• L23: Gentle breeze and warm sunlight edges

• L24: Fine fabric, jewelry, and surface light detail

• L25: Balanced natural light and calm contrast

L26 - L50: Lighting, Shadows & Color Tones
• L26: Bold dramatic shadow patterns across scene

• L27: Bright sunlit outdoor clarity

• L28: Cozy warm indoor lamp lighting

• L29: Soft misty rays with ethereal light

• L30: Sleek modern editorial light polish

• L31: Soft dappled sunlight through leaves

• L32: Deep dark studio light with subtle sheen

• L33: Crisp architectural light and shadow lines

• L34: Romantic warm sunset glow

• L35: Playful vibrant festival color tones

• L36: Quiet minimalist neutral color harmony

• L37: Subtle rain reflections and wet light sheen

• L38: Classic fine-art natural tonal balance

• L39: Warm honey and amber highlights

• L40: Cool winter morning crisp light

• L41: Soft vignette framing the subject

• L42: Rich royal gold and crimson color accents

• L43: Clean commercial studio clarity

• L44: Nostalgic faded postcard color tone

• L45: Spotlight beam through light haze

• L46: Natural unedited daylight snapshot look

• L47: Soft pastel sunrise light and reflections

• L48: Dynamic high-energy contrast lighting

• L49: Gentle outdoor light with soft shadows

• L50: Balanced natural skin and fabric tones

L51 - L75: Lighting, Shadows & Color Tones
• L51: Warm afternoon sun on textured surfaces

• L52: Calm peaceful evening lighting

• L53: Crisp telephoto depth and light balance

• L54: Wide-angle spatial light and openness

• L55: Subtle metallic and satin light reflections

• L56: Soft diffused beauty studio lighting

• L57: Moody storm-cloud slate light tones

• L58: Fresh spring morning brightness

• L59: Warm antique sepia color finish

• L60: Glowing edge backlight silhouette mood

• L61: Rich autumn warm foliage color tones

• L62: Clean gallery-like neutral lighting

• L63: Softly blurred foreground light elements

• L64: Expressive natural facial warmth

• L65: Subtle cinematic halation around highlights

• L66: Deep night starlight cool tones

• L67: Bright tropical sunlight and lush greens

• L68: Gentle indoor side-light sculpting

• L69: Crisp macro surface and weave light detail

• L70: Relaxed candid natural light energy

• L71: Warm amber string-light ambiance

• L72: Soft misty horizon light haze

• L73: Bold graphic contrast and clean edges

• L74: Calm zen-like airy illumination

• L75: Rich cultural festive warm lighting

L76 - L100: Lighting, Shadows & Color Tones
• L76: Soft pearl and ivory light tones

• L77: Dynamic motion freeze with sharp subject light

• L78: Warm golden-brown vintage grading

• L79: Clean minimalist negative-space lighting

• L80: Dramatic low-key rim and key lighting

• L81: Sunlit glasshouse dappled brightness

• L82: Smooth painterly light transitions

• L83: Crisp daylight street clarity

• L84: Cozy evening lounge warmth

• L85: Soft lavender and blush color cast

• L86: Strong diagonal light beams

• L87: Natural documentary light realism

• L88: Subtle lens flare from side light

• L89: Rich emerald and forest color depth

• L90: Gentle overcast portrait softness

• L91: Crisp studio product-grade sharpness

• L92: Warm desert sun and sand glow

• L93: Quiet reflective water light ambiance

• L94: Classic editorial magazine lighting

• L95: Softly graded pastel dreaminess

• L96: Balanced indoor-outdoor light transition

• L97: Authentic candid joy and warm light

• L98: Refined architectural shadow play

• L99: Balanced all-purpose L-code lighting preset

• L100: Custom / special lighting, shadow, or color preset

M1 - M25: Moods, Atmosphere & Finishes
• M1: Calm peaceful mood with soft natural light

• M2: Warm golden hour mood with inviting glow

• M3: Dramatic moody atmosphere with rich shadows

• M4: Bright cheerful mood with clean daylight

• M5: Cozy warm indoor mood with soft lamp light

• M6: Romantic dreamy atmosphere with gentle softness

• M7: Sleek modern editorial mood, refined and crisp

• M8: Nostalgic vintage mood with warm film tones

• M9: Vibrant energetic mood with lively colors

• M10: Serene minimalist mood with uncluttered calm

• M11: Bold high-contrast dramatic atmosphere

• M12: Soft pastel aesthetic mood, light and airy

• M13: Mysterious quiet mood with subtle shadows

• M14: Festive celebratory mood with warm lights

• M15: Crisp fresh morning mood with clear light

• M16: Relaxed unhurried weekend mood, natural ease

• M17: Rich royal heritage mood with warm depth

• M18: Cool evening twilight mood, calm blue hour

• M19: Ethereal misty mood with soft atmospheric haze

• M20: Authentic candid documentary mood, raw and real

• M21: Warm earthy terracotta and bronze atmosphere

• M22: Clean gallery-like calm mood with balanced light

• M23: Playful lighthearted mood with bright energy

• M24: Deep contemplative mood, quiet and reflective

• M25: Balanced all-purpose M-series mood preset

M26 - M50: Moods, Atmosphere & Finishes
• M26: Sun-drenched summer mood with bright warmth

• M27: Soft rain-kissed evening mood with reflections

• M28: Classic fine-art mood with natural tonal balance

• M29: Warm amber candlelit mood, intimate and soft

• M30: Crisp winter daylight mood, cool and clean

• M31: Rich jewel-toned luxury mood, deep and vibrant

• M32: Softly glowing golden edge mood

• M33: Quiet garden sanctuary mood, green and peaceful

• M34: Dynamic street-energy mood with natural motion

• M35: Softly shaded studio mood with gentle contrast

• M36: Warm nostalgic postcard mood, faded and gentle

• M37: High-fashion runway mood, sharp and bold

• M38: Peaceful waterside mood with calm reflections

• M39: Subtle cyberpunk neon night mood, vivid glow

• M40: Soft ivory and cream calm mood, gentle light

• M41: Rich autumn foliage mood, warm rust and gold

• M42: Clean commercial lifestyle mood, bright and friendly

• M43: Softly diffused overcast mood, smooth and even

• M44: Dramatic chiaroscuro mood, strong light and shadow

• M45: Warm cultural festive mood with traditional charm

• M46: Quiet reading nook mood, cozy and focused

• M47: Softly blended painterly mood, artistic and smooth

• M48: Crisp architectural mood with clean shadow lines

• M49: Gentle breeze outdoor mood, open and fresh

• M50: Reliable everyday portrait mood preset

M51 - M75: Moods, Atmosphere & Finishes
• M51: Warm honey and bronze glow mood

• M52: Deep night starlight mood, quiet and cool

• M53: Softly tinted blush and rose mood

• M54: Bold graphic poster mood, high contrast

• M55: Calm zen-like mood with soft airy light

• M56: Rich velvet-toned dark studio mood

• M57: Bright tropical daylight mood, lush and vivid

• M58: Softly blurred dreamy background mood

• M59: Warm family or friendly gathering mood

• M60: Crisp telephoto portrait mood, intimate and sharp

• M61: Soft morning mist mood over landscape

• M62: Classic monochrome black-and-white mood

• M63: Warm terracotta and clay earthy finish

• M64: Gentle twilight sky mood over rooftops

• M65: Softly lit evening lounge mood, warm and relaxed

• M66: Crisp daylight street clarity mood

• M67: Subtle filmic halation and soft highlight glow

• M68: Rich emerald and forest tone mood

• M69: Softly graded pastel dreamscape mood

• M70: Authentic natural skin and fabric finish

• M71: Dramatic low-angle heroic mood

• M72: Warm golden-brown vintage finish

• M73: Quiet reflective window-light mood

• M74: Vibrant cultural celebration mood

• M75: Balanced M-series atmosphere preset

M76 - M100: Moods, Atmosphere & Finishes
• M76: Soft pearl and cream light finish

• M77: Crisp studio beauty light mood

• M78: Warm sunset horizon mood with golden glow

• M79: Clean minimalist negative-space mood

• M80: Subtle mist and spotlight beam mood

• M81: Relaxed coastal or beachside breeze mood

• M82: Rich burgundy and antique gold tone mood

• M83: Softly lit evening terrace mood

• M84: Crisp all-around natural clarity finish

• M85: Warm amber string-light evening mood

• M86: Calm meditative inward-focus mood

• M87: Playful bright color-pop mood

• M88: Subtle sepia antique finish

• M89: Softly diffused glasshouse light mood

• M90: Refined editorial polish and balance

• M91: Quiet countryside horizon mood

• M92: Warm inviting indoor hospitality mood

• M93: Crisp sharp detail and clean finish

• M94: Soft dreamlike light diffusion mood

• M95: Balanced indoor-outdoor light mood

• M96: Serene timeless portrait mood

• M97: Warm nostalgic memory mood

• M98: Clean modern visual finish

• M99: Balanced all-purpose M-code preset

• M100: Custom / special mood, atmosphere, or finish preset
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
