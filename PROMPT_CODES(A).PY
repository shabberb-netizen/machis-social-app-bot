import re
A_CODE={
A1 - A25: Angles, Framing & Actions
• A1: Eye-level straight-on portrait view

• A2: Close-up facial expression shot

• A3: Medium waist-up portrait framing

• A4: Full-length head-to-toe shot

• A5: Side profile silhouette or angle

• A6: Three-quarter turn pose looking slightly away

• A7: Over-the-shoulder glance back

• A8: Low-angle heroic upward perspective

• A9: High-angle top-down perspective

• A10: Dynamic walking motion shot

• A11: Seated relaxed posture on chair or bench

• A12: Leaning casually against wall or railing

• A13: Candid mid-laugh or natural smile moment

• A14: Calm contemplative gaze into distance

• A15: Dramatic tilted Dutch-angle framing

• A16: Wide environmental scene with small subject

• A17: Tight macro detail of hands, jewelry, or fabric

• A18: Spinning or flowing fabric motion capture

• A19: Looking directly into camera lens

• A20: Softly blurred foreground framing object

• A21: Standing confidently with hands on hips

• A22: Gentle hand gesture or adjusting hair/scarf

• A23: Back view walking away toward horizon

• A24: Diagonal dynamic leading-line composition

• A25: Symmetrical centered framing

A26 - A50: Angles, Framing & Actions
• A26: Kneeling or crouching low-level shot

• A27: Looking up through trees or architecture

• A28: Reflection shot in water, glass, or mirror

• A29: Frame-within-a-frame doorway or window view

• A30: Crisp shallow depth-of-field subject focus

• A31: Deep focus sharp background scenery

• A32: Subtle motion blur in background crowd or traffic

• A33: Turned torso with head angled back

• A34: Relaxed crossed-arms or relaxed hands pose

• A35: Reaching out or holding a prop naturally

• A36: Side-step stride in urban or outdoor setting

• A37: Soft chin-rest or thoughtful hand near face

• A38: Off-center rule-of-thirds composition

• A39: Dramatic rim-lit edge framing

• A40: Sunlit lens-flare edge angle

• A41: Bird's-eye elevated overview shot

• A42: Worm's-eye ground-level perspective

• A43: Casual sitting on steps or stairs

• A44: Gentle head tilt with warm expression

• A45: Motion freeze of jumping or dynamic movement

• A46: Quiet reading or holding a cup/book pose

• A47: Looking sideways out of window or frame

• A48: Dramatic chiaroscuro half-lit face angle

• A49: Expansive panoramic wide view

• A50: Intimate close-up with soft bokeh background

A51 - A75: Angles, Framing & Actions
• A51: Natural mid-conversation expressive pose

• A52: Standing near entrance or archway

• A53: Soft wind-swept hair and attire motion

• A54: Focused working or crafting action shot

• A55: Relaxed lounge or recline position

• A56: Crisp telephoto compressed background perspective

• A57: Wide-angle dynamic foreground distortion

• A58: Looking down subtly with serene expression

• A59: Energetic turn with flowing outfit movement

• A60: Quiet standing pose in open space

• A61: Half-body angled studio stance

• A62: Captured through foliage or light beams

• A63: Slow-motion floating or drifting feel

• A64: Direct front-facing editorial stance

• A65: Subtle over-the-arm backward look

• A66: Casual hands-in-pockets stance

• A67: Dramatic shadow-play across subject

• A68: Elevated balcony or rooftop angle

• A69: Close-up profile with soft rim light

• A70: Natural stride along path or corridor

• A71: Poised upright posture with calm expression

• A72: Playful candid peek from behind cover

• A73: Long-lens portrait with creamy background blur

• A74: Architectural symmetry with centered subject

• A75: Low-light night street candid framing

A76 - A100: Angles, Framing & Actions
• A76: Warm golden-hour backlit silhouette edge

• A77: Casual seated turn toward camera

• A78: Dynamic diagonal step forward

• A79: Softly framed portrait with natural vignette

• A80: Looking slightly upward toward light source

• A81: Relaxed outdoor stroll in natural light

• A82: Crisp editorial three-quarter full shot

• A83: Subtle motion trail in fast action shot

• A84: Quiet seated reflection by water or window

• A85: Bold close-up crop focusing on eyes

• A86: Wide scenic shot blending subject and sky

• A87: Natural poise with one foot forward

• A88: Softly angled indoor window-light shot

• A89: Dramatic high-contrast side-lit angle

• A90: Candid pause mid-walk with gentle smile

• A91: Layered foreground, midground, and background depth

• A92: Minimalist negative-space composition

• A93: Expressive hand-to-chin thoughtful angle

• A94: Dynamic street-level tracking perspective

• A95: Serene wide-shot in open landscape

• A96: Classic portrait framing with clean margin

• A97: Spontaneous joyful reaction moment

• A98: Moody low-angle architectural framing

• A99: Balanced all-purpose portrait angle preset

• A100: Custom / special angle or action preset
}
ALL_CODES = {}
ALL_CODES.update(A_CODES)

# A1 से A100 तक मैच करने के लिए (बाकी लेटर्स जैसे B, C जोड़ने हों तो यहीं बढ़ाएँ)
_CODE_PATTERN = re.compile(r"\b(A(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def expand_prompt_codes(text: str) -> str:
    """Replace prompt code tags (like A1-A100) with their descriptions."""
    return _CODE_PATTERN.sub(
        lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
