import re
B_CODES = {
• B1: Lush green outdoor park with trees and soft natural light

• B2: Clean studio backdrop with subtle neutral tone

• B3: Modern city street with soft depth of field

• B4: Sunny sandy beach with gentle ocean waves

• B5: Cozy modern living room with natural window light

• B6: Classic stone courtyard or heritage architecture

• B7: Quiet garden pathway surrounded by flowers and greenery

• B8: Minimalist concrete or plaster architectural wall

• B9: Warm wooden cafe interior with soft ambient lighting

• B10: Scenic mountain landscape under clear sky

• B11: Evening city street with warm streetlamps and lights

• B12: Traditional Indian courtyard or festive decor setting

• B13: Sunlit glass conservatory or indoor plant studio

• B14: Calm lakeside or riverbank scenery with reflections

• B15: Urban rooftop overlooking city skyline

• B16: Soft pastel studio background with gentle gradients

• B17: Dark moody studio backdrop for dramatic portraits

• B18: Charming European-style cobblestone street

• B19: Open countryside meadow with tall grass and horizon

• B20: Contemporary minimalist office or studio space

• B21: Rain-slicked street reflecting neon and city lights

• B22: Peaceful temple or heritage corridor with soft shadows

• B23: Golden wheat field or rural landscape at dusk

• B24: Bright white cyclorama studio wall

• B25: Vintage library or warm wood-paneled room

B26 - B50: Backgrounds & Settings
• B26: Misty forest trail with soft diffused light

• B27: Luxury hotel lobby or marble interior

• B28: Bustling outdoor market with colorful stalls

• B29: Quiet wooden pier or dock over calm water

• B30: Sandstone desert dunes with warm sunlight

• B31: Modern glass and steel building exterior

• B32: Cozy bedroom morning light with linen textures

• B33: Botanical greenhouse filled with ferns and palms

• B34: Art gallery space with neutral walls and soft spotlights

• B35: Coastal cliffs overlooking blue sea

• B36: Shaded veranda or balcony with plants

• B37: Classic brick wall in natural daylight

• B38: Nighttime festival lights and warm bokeh background

• B39: Serene bamboo grove with filtered sunlight

• B40: Sleek dark slate or charcoal studio surface

• B41: Quiet train station or vintage platform

• B42: Sunlit orchard or fruit tree grove

• B43: Contemporary boutique interior with warm lighting

• B44: Open sky and clouds horizon backdrop

• B45: Rustic farmhouse or country porch setting

• B46: Softly blurred fountain or plaza background

• B47: Indoor staircase with natural side light

• B48: Snowy winter pine forest scenery

• B49: Warm terracotta wall with desert plants

• B50: Clean gradient studio background in muted tones

B51 - B75: Backgrounds & Settings
• B51: Quiet bridge over a calm stream or canal

• B52: Stylish apartment balcony at sunset

• B53: Textured stucco wall in warm afternoon sun

• B54: Minimalist exhibition hall with clean lines

• B55: Lush tropical palm garden in bright daylight

• B56: Cozy reading nook by a tall window

• B57: Urban underpass or industrial concrete texture

• B58: Calm desert salt flat or wide open plain

• B59: Traditional wooden doorway or carved archway

• B60: Softly lit evening restaurant terrace

• B61: Rolling green hills under scattered clouds

• B62: Clean studio backdrop with subtle fabric drape

• B63: Sunny floral terrace or rooftop garden

• B64: Quiet museum corridor with soft lighting

• B65: Sandy shoreline at golden hour sunset

• B66: Modern kitchen or counter space in soft daylight

• B67: Shaded stone archway in warm Mediterranean light

• B68: Foggy mountain ridge with atmospheric depth

• B69: Classic theatre or grand hall interior

• B70: Open park lawn with dappled tree shadows

• B71: Contemporary studio with warm oak accents

• B72: Peaceful river ghat or waterfront steps

• B73: Softly blurred street cafe seating area

• B74: Crisp architectural concrete steps

• B75: Starlit night sky over quiet landscape

B76 - B100: Backgrounds & Settings
• B76: Warm clay and earth-toned studio backdrop

• B77: Sunlit indoor hallway with patterned shadows

• B78: Scenic coastal road overlooking ocean

• B79: Quiet courtyard with potted plants and shade

• B80: Dark obsidian or deep navy studio backdrop

• B81: Lush meadow with wildflowers in soft light

• B82: Modern coworking or creative studio loft

• B83: Evening twilight sky over city rooftops

• B84: Textured linen or canvas studio backdrop

• B85: Peaceful garden bench under leafy branches

• B86: Bright airy indoor studio with sheer curtains

• B87: Historic fort or stone wall background

• B88: Calm pond with lily pads and greenery

• B89: Warm golden-lit interior room with soft shadows

• B90: Minimalist white and grey geometric backdrop

• B91: Outdoor patio with warm string lights

• B92: Wide valley view with soft atmospheric haze

• B93: Classic tailoring or craft workshop setting

• B94: Softly lit evening promenade by water

• B95: Natural stone wall with climbing vines

• B96: Clean commercial studio sweep background

• B97: Quiet morning street with soft sunrise light

• B98: Warm amber-lit indoor lounge area

• B99: Balanced all-purpose background preset

• B100: Custom / special background preset
}
ALL_CODES = {}
ALL_CODES.update(B_CODES)

# B1 से B100 तक मैच करने के लिए (बाकी लेटर्स जैसे B, C जोड़ने हों तो यहीं बढ़ाएँ)
_CODE_PATTERN = re.compile(r"\b(B(?:100|[1-9][0-9]?))\b", re.IGNORECASE)


def expand_prompt_codes(text: str) -> str:
    """Replace prompt code tags (like B1-B100) with their descriptions."""
    return _CODE_PATTERN.sub(
        lambda m: ALL_CODES.get(m.group(0).upper(), m.group(0)),
        text,
    )
