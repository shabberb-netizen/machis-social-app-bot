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

N1 - N25: Nature, Outdoors & Environments

• N1: Lush green park with mature trees and soft light

• N2: Sunny sandy beach with gentle ocean waves

• N3: Scenic mountain peaks under clear blue sky

• N4: Calm lakeside scenery with soft water reflections

• N5: Quiet garden pathway lined with flowers and greenery

• N6: Misty forest trail with diffused morning light

• N7: Open countryside meadow with tall grass and horizon

• N8: Golden wheat or crop field in warm evening light

• N9: Coastal cliffs overlooking deep blue sea

• N10: Serene bamboo grove with dappled sunlight

• N11: Sunlit orchard or fruit tree grove

• N12: Snowy winter pine forest scenery

• N13: Warm sandstone desert dunes in sunlight

• N14: Lush tropical palm garden in bright daylight

• N15: Quiet bridge over a calm stream or canal

• N16: Rolling green hills under scattered clouds

• N17: Sandy shoreline at golden hour sunset

• N18: Foggy mountain ridge with atmospheric depth

• N19: Open park lawn with dappled tree shadows

• N20: Peaceful river ghat or waterfront steps

• N21: Starlit night sky over quiet natural landscape

• N22: Scenic coastal road overlooking ocean

• N23: Wildflower meadow in soft natural light

• N24: Peaceful garden bench under leafy branches

• N25: Calm pond with lily pads and surrounding greenery

N26 - N50: Nature, Outdoors & Environments

• N26: Wide valley view with soft atmospheric haze

• N27: Softly lit evening promenade by water

• N28: Natural stone wall with climbing vines outdoors

• N29: Quiet morning street or lane with sunrise light

• N30: Fresh spring blossoms and green foliage

• N31: Warm autumn leaves and golden outdoor tones

• N32: Calm desert salt flat or wide open plain

• N33: Soft morning mist over water and fields

• N34: Shaded courtyard garden with potted plants

• N35: Gentle ocean breeze along sandy coast

• N36: Sunlit botanical greenhouse with ferns and palms

• N37: Quiet countryside path with trees on both sides

• N38: Crisp mountain air and bright natural clarity

• N39: Evening twilight sky over open landscape

• N40: Softly blurred natural foliage in foreground

• N41: Peaceful terrace garden overlooking greenery

• N42: Warm afternoon sun on natural stone and earth

• N43: Calm water ripples reflecting sky tones

• N44: Lush tropical leaves with bright highlights

• N45: Quiet lakeside dock or wooden pier

• N46: Softly diffused overcast outdoor scenery

• N47: Golden sunset glow across open horizon

• N48: Serene nature trail with filtered sunlight

• N49: Fresh rain-washed leaves and outdoor sheen

• N50: Balanced all-purpose N-series nature preset

N51 - N75: Nature, Outdoors & Environments

• N51: Sunlit glasshouse with climbing plants and shadows

• N52: Quiet riverbank with soft natural reeds

• N53: Open sky with soft clouds and wide horizon

• N54: Warm terracotta earth and desert flora

• N55: Peaceful outdoor courtyard at dusk

• N56: Crisp winter frost and clear daylight

• N57: Softly glowing golden grass in evening sun

• N58: Gentle breeze moving tree branches and grass

• N59: Calm coastal cove with soft water tones

• N60: Lush green hills with soft atmospheric depth

• N61: Quiet garden alcove with natural shade

• N62: Warm sunrise light breaking over horizon

• N63: Natural rocky outcrop near water or hills

• N64: Soft pastel sky at dawn or dusk

• N65: Relaxed outdoor park setting with soft bokeh

• N66: Sun-dappled forest floor and green canopy

• N67: Calm evening breeze by quiet water

• N68: Wide scenic landscape with balanced framing

• N69: Warm earthy outdoor tones and natural textures

• N70: Fresh morning dew and soft daylight

• N71: Peaceful rural lane with open sky

• N72: Softly misty hills in cool morning light

• N73: Bright tropical beach and clear water

• N74: Quiet shaded veranda facing garden

• N75: Balanced N-series outdoor preset

N76 - N100: Nature, Outdoors & Environments

• N76: Warm golden-hour light across natural scenery

• N77: Serene evening twilight over water or hills

• N78: Lush greenery with soft natural shadow play

• N79: Crisp daylight clarity in open nature

• N80: Softly blurred distant trees and sky

• N81: Peaceful coastal walk in gentle light

• N82: Warm amber sunset over quiet landscape

• N83: Natural stone steps in garden or hillside

• N84: Calm reflective water with soft sky glow

• N85: Fresh spring greenery with bright highlights

• N86: Quiet countryside horizon at blue hour

• N87: Softly diffused light through misty air

• N88: Sunlit garden path with natural warmth

• N89: Relaxed outdoor setting with clean depth

• N90: Rich emerald leaves and natural light

• N91: Gentle breeze and soft outdoor atmosphere

• N92: Scenic overlook with wide natural view

• N93: Warm late-afternoon light on trees and grass

• N94: Calm serene outdoor mood with soft tones

• N95: Natural landscape with authentic lighting

• N96: Soft dreamlike light in open nature

• N97: Crisp clear outdoor view with balanced contrast

• N98: Peaceful evening nature ambiance

• N99: Balanced all-purpose N-code preset

• N100: Custom / special nature or outdoor preset

WF1 - WF25: Women Framing, Posture, Silhouette & Styling

• WF1: Full-length standing portrait with natural posture

• WF2: Waist-up editorial framing with relaxed shoulders

• WF3: Medium close-up focusing on face, hair, and expression

• WF4: Over-the-shoulder framing highlighting back drape and profile

• WF5: Seated portrait with graceful posture and natural poise

• WF6: Three-quarter body angle showing outfit flow and stance

• WF7: Head-and-shoulders framing with soft natural lighting

• WF8: Side profile silhouette highlighting posture and jawline

• WF9: Relaxed walking full-body frame with natural stride

• WF10: Softly turned pose showcasing neckline and collarbone

• WF11: Seated on bench or steps with comfortable leg posture

• WF12: Standing with hands gently clasped in front

• WF13: Casual leaning posture against wall or railing

• WF14: Graceful ethnic drape framing showing pallu or dupatta

• WF15: Medium shot from mid-thigh up with balanced proportions

• WF16: Gentle head tilt with calm, friendly expression

• WF17: Standing with one hand lightly resting near waist or hip

• WF18: Calm centered full-body portrait in clean space

• WF19: Seated cross-legged or relaxed on floor/mat

• WF20: Softly angled back-to-camera glance over shoulder

• WF21: Natural hand placement holding bag, book, or scarf

• WF22: Clean editorial lookbook full-body stance

• WF23: Softly lit shoulder and neck framing in studio light

• WF24: Relaxed seated posture with natural arm position

• WF25: Balanced all-purpose WF-series framing preset

WF26 - WF50: Women Framing, Posture, Silhouette & Styling

• WF26: Standing in soft side light with relaxed stance

• WF27: Medium portrait framing from chest up

• WF28: Full-body shot with soft breeze moving hair and fabric

• WF29: Seated at café table in natural everyday posture

• WF30: Gentle three-quarter turn with soft welcoming smile

• WF31: Crisp upright posture for formal or festive attire

• WF32: Softly draped shoulder and shawl silhouette

• WF33: Relaxed standing pose with weight shifted on one foot

• WF34: Close-up portrait emphasizing eyes and soft expression

• WF35: Full-length outdoor walk with natural depth

• WF36: Seated on low wall or balcony ledge in calm pose

• WF37: Softly framed upper-body portrait with clean backdrop

• WF38: Graceful twirl or gentle movement in flowing dress/saree

• WF39: Natural hand gesture near face or chin in thought

• WF40: Balanced waist-up portrait with natural proportions

• WF41: Standing in doorway or archway with soft framing

• WF42: Relaxed indoor lounge posture on sofa or chair

• WF43: Crisp profile silhouette against warm evening light

• WF44: Softly angled full-body shot showing attire details

• WF45: Calm standing pose with arms relaxed at sides

• WF46: Medium close-up with natural skin texture and clarity

• WF47: Seated on grass or garden lawn in relaxed pose

• WF48: Gentle look back while walking along path

• WF49: Clean minimalist portrait framing with open space

• WF50: Reliable everyday WF-series framing preset

WF51 - WF75: Women Framing, Posture, Silhouette & Styling

• WF51: Full-length portrait in sunlit garden or courtyard

• WF52: Softly lit upper-body framing near window light

• WF53: Relaxed seated pose with hands resting in lap

• WF54: Crisp editorial full-body pose with clean lines

• WF55: Medium shot highlighting festive jewelry and neckline

• WF56: Calm standing pose by shoreline or calm water

• WF57: Softly turned three-quarter view with natural poise

• WF58: Seated on wooden pier or steps in relaxed posture

• WF59: Gentle hand movement adjusting dupatta or stole

• WF60: Balanced full-body framing with natural horizon

• WF61: Soft evening portrait with warm ambient highlights

• WF62: Crisp chest-up framing with soft background blur

• WF63: Relaxed casual stance for everyday street style

• WF64: Graceful full-body silhouette in flowing attire

• WF65: Quiet reflective pose looking slightly downward

• WF66: Medium close-up with warm natural lighting

• WF67: Standing in open field or hillside with wide view

• WF68: Seated comfortably in cozy reading or study corner

• WF69: Softly framed shoulder and hair detail in breeze

• WF70: Clean commercial lookbook framing and stance

• WF71: Calm centered upper-body portrait with soft light

• WF72: Relaxed outdoor stance with natural depth separation

• WF73: Graceful seated posture in traditional attire

• WF74: Harmonious full-body composition and proportions

• WF75: Balanced WF-series preset

WF76 - WF100: Women Framing, Posture, Silhouette & Styling

• WF76: Soft golden-hour full-body portrait framing

• WF77: Crisp medium portrait with natural expression

• WF78: Calm standing pose in minimalist interior

• WF79: Gentle over-the-shoulder look in soft evening light

• WF80: Relaxed seated pose on outdoor patio or terrace

• WF81: Softly lit head-and-shoulders framing with clean tone

• WF82: Natural full-length walk with effortless movement

• WF83: Crisp studio framing with balanced edge space

• WF84: Quiet reflective upper-body portrait by window

• WF85: Graceful festive full-body stance and drape

• WF86: Softly diffused portrait framing with calm mood

• WF87: Relaxed everyday pose with authentic energy

• WF88: Crisp sharp focus on face and attire details

• WF89: Serene outdoor full-body framing in soft light

• WF90: Warm welcoming medium portrait with soft smile

• WF91: Clean modern framing with natural proportions

• WF92: Calm poised full-body portrait in clean space

• WF93: Softly blurred background with clear subject framing

• WF94: Balanced indoor-outdoor portrait framing preset

• WF95: Crisp editorial lookbook framing and balance

• WF96: Serene natural portrait framing with soft light

• WF97: Clean reliable everyday WF-series framing

• WF98: Refined modern portrait framing preset

• WF99: Balanced all-purpose WF-code preset

• WF100: Custom / special women framing, posture, or silhouette preset

BP1 - BP25: Portrait Framing, Posture, Anatomy & Proportions

• BP1: Full-body standing frame with balanced proportions

• BP2: Waist-up portrait framing with natural posture

• BP3: Close-up portrait focusing on face and expression

• BP4: Head-and-shoulders framing with clean light

• BP5: Side profile showing jawline, neck, and posture

• BP6: Three-quarter view with balanced body stance

• BP7: Softly lit face, eyes, and natural expression

• BP8: Relaxed neck and shoulder line in natural light

• BP9: Gentle hand gesture near chin or cheek

• BP10: Hands resting naturally at sides or lap

• BP11: Seated full-body frame with comfortable leg posture

• BP12: Medium shot from mid-thigh up with clean balance

• BP13: Softly turned torso with natural hip alignment

• BP14: Relaxed hands holding book, cup, or prop

• BP15: Crisp eye focus with natural catchlights

• BP16: Balanced arm placement with relaxed elbows

• BP17: Gentle head tilt with calm, friendly expression

• BP18: Natural standing stance with weight evenly distributed

• BP19: Seated cross-legged frame with relaxed posture

• BP20: Over-the-shoulder glance showing back and profile

• BP21: Clean vertical framing with natural head-to-toe balance

• BP22: Soft jawline and facial contour in gentle light

• BP23: Natural hand and finger position without tension

• BP24: Calm seated knee and leg angle in natural light

• BP25: Balanced all-purpose BP-series preset

BP26 - BP50: Portrait Framing, Posture, Anatomy & Proportions
• BP26: Chest-up portrait with clean edge framing

• BP27: Full-length walking pose with natural stride

• BP28: Softly framed hands and wrists in natural action

• BP29: Relaxed shoulder line with zero stiffness

• BP30: Gentle three-quarter face angle with soft smile

• BP31: Seated on bench or steps with natural leg stance

• BP32: Crisp focus on facial features and skin texture

• BP33: Natural hand placement on waist, hip, or pocket

• BP34: Calm upright posture with relaxed upper back

• BP35: Medium close-up showing face, neck, and collar

• BP36: Softly angled body stance for editorial look

• BP37: Relaxed leg position in seated everyday pose

• BP38: Natural hand gesture while speaking or smiling

• BP39: Clean head-to-shoulders framing with soft bokeh

• BP40: Balanced waist-up framing with natural depth

• BP41: Gentle downward gaze with calm expression

• BP42: Standing in three-quarter angle with natural poise

• BP43: Softly lit forearm and hand detail in natural light

• BP44: Relaxed seated posture at table or desk

• BP45: Crisp profile angle with clean background separation

• BP46: Full-body shot with natural proportions and space

• BP47: Gentle smile with natural cheek and eye movement

• BP48: Calm standing pose with arms relaxed at sides

• BP49: Softly framed upper torso with natural light

• BP50: Reliable everyday BP-series framing preset

BP51 - BP75: Portrait Framing, Posture, Anatomy & Proportions

• BP51: Full-length portrait in natural outdoor light

• BP52: Softly lit face and hair strands in breeze

• BP53: Relaxed seated posture with hands in lap

• BP54: Crisp editorial framing with natural proportions

• BP55: Medium shot highlighting upper body and attire

• BP56: Calm standing pose by water or garden path

• BP57: Softly turned three-quarter body and face angle

• BP58: Seated on low ledge or steps in natural pose

• BP59: Gentle hand movement adjusting scarf or shawl

• BP60: Balanced full-body framing with clean horizon

• BP61: Soft evening portrait with warm facial highlights

• BP62: Crisp chest-up portrait with smooth background blur

• BP63: Relaxed casual stance with natural balance

• BP64: Graceful full-body silhouette with clean lines

• BP65: Quiet reflective pose with natural posture

• BP66: Medium close-up with authentic facial detail

• BP67: Standing in open outdoor space with wide view

• BP68: Seated comfortably in cozy corner or chair

• BP69: Softly framed shoulder and neck line in light

• BP70: Clean commercial portrait framing and stance

• BP71: Calm centered upper-body portrait with soft light

• BP72: Relaxed outdoor stance with natural depth

• BP73: Graceful seated posture with natural proportions

• BP74: Harmonious full-body composition and balance

• BP75: Balanced BP-series preset

BP76 - BP100: Portrait Framing, Posture, Anatomy & Proportions

• BP76: Soft golden-hour full-body portrait framing

• BP77: Crisp medium portrait with natural expression

• BP78: Calm standing pose in minimalist space

• BP79: Gentle over-the-shoulder look in soft light

• BP80: Relaxed seated pose on patio or terrace

• BP81: Softly lit head-and-shoulders portrait

• BP82: Natural full-length walk with easy movement

• BP83: Crisp studio framing with balanced edge space

• BP84: Quiet reflective upper-body portrait in daylight

• BP85: Graceful full-body stance with clean proportions

• BP86: Softly diffused portrait framing with calm mood

• BP87: Relaxed everyday pose with authentic energy

• BP88: Crisp sharp focus on face and natural features

• BP89: Serene outdoor full-body framing in soft light

• BP90: Warm welcoming medium portrait with soft smile

• BP91: Clean modern framing with natural proportions

• BP92: Calm poised full-body portrait in clean space

• BP93: Softly blurred background with clear subject frame

• BP94: Balanced indoor-outdoor portrait framing preset

• BP95: Crisp editorial lookbook framing and balance

• BP96: Serene natural portrait framing with soft light

• BP97: Clean reliable everyday BP-series framing

• BP98: Refined modern portrait framing preset

• BP99: Balanced all-purpose BP-code preset

• BP100: Custom / special BP-series preset

PF1 - PF25: Portrait Framing, Posture, Expressions & Styling

• PF1: Full-length standing portrait with relaxed posture

• PF2: Waist-up editorial portrait with calm expression

• PF3: Close-up portrait focusing on eyes and natural smile

• PF4: Head-and-shoulders framing with soft daylight

• PF5: Side profile portrait with clean jawline and light

• PF6: Three-quarter turn with balanced body stance

• PF7: Softly lit upper-body portrait with gentle mood

• PF8: Relaxed seated portrait with natural arm posture

• PF9: Gentle walking full-body frame with natural stride

• PF10: Softly turned pose showing neckline and poise

• PF11: Seated on bench or steps with comfortable stance

• PF12: Standing with hands gently resting in front

• PF13: Casual leaning pose against wall or doorway

• PF14: Graceful ethnic attire framing with natural drape

• PF15: Medium shot from mid-thigh up with clean balance

• PF16: Gentle head tilt with warm, calm expression

• PF17: Standing with one hand lightly near waist or hip

• PF18: Calm centered full-body portrait in open space

• PF19: Seated cross-legged or relaxed on floor/mat

• PF20: Over-the-shoulder glance with soft background blur

• PF21: Natural hand placement holding book, bag, or cup

• PF22: Clean editorial lookbook full-body stance

• PF23: Softly lit shoulder and neck framing in studio light

• PF24: Relaxed seated posture with natural proportions

• PF25: Balanced all-purpose PF-series preset

PF26 - PF50: Portrait Framing, Posture, Expressions & Styling

• PF26: Standing in soft side light with relaxed poise

• PF27: Medium portrait framing from chest up

• PF28: Full-body shot with gentle breeze in hair and attire

• PF29: Seated at table or café in natural everyday pose

• PF30: Gentle three-quarter face angle with soft smile

• PF31: Crisp upright posture for formal or festive look

• PF32: Softly draped shawl or dupatta shoulder silhouette

• PF33: Relaxed standing pose with weight on one foot

• PF34: Close-up portrait highlighting eyes and expression

• PF35: Full-length outdoor walk with natural depth

• PF36: Seated on low wall or balcony in calm posture

• PF37: Softly framed upper-body portrait with clean backdrop

• PF38: Graceful gentle movement in flowing dress or saree

• PF39: Natural hand gesture near chin or cheek in thought

• PF40: Balanced waist-up portrait with natural depth

• PF41: Standing in doorway or arch with soft framing

• PF42: Relaxed indoor lounge posture on sofa or chair

• PF43: Crisp profile silhouette in warm evening light

• PF44: Softly angled full-body shot with attire details

• PF45: Calm standing pose with arms relaxed at sides

• PF46: Medium close-up with natural skin texture and clarity

• PF47: Seated on garden grass or lawn in relaxed pose

• PF48: Gentle look back while walking along path

• PF49: Clean minimalist portrait framing with open space

• PF50: Reliable everyday PF-series framing preset

PF51 - PF75: Portrait Framing, Posture, Expressions & Styling

• PF51: Full-length portrait in sunlit garden or courtyard

• PF52: Softly lit upper-body framing near window light

• PF53: Relaxed seated posture with hands resting in lap

• PF54: Crisp editorial full-body pose with clean lines

• PF55: Medium shot highlighting festive styling and neckline

• PF56: Calm standing pose by shoreline or calm water

• PF57: Softly turned three-quarter view with natural poise

• PF58: Seated on steps or pier in relaxed posture

• PF59: Gentle hand movement adjusting dupatta or stole

• PF60: Balanced full-body framing with natural horizon

• PF61: Soft evening portrait with warm ambient highlights

• PF62: Crisp chest-up framing with smooth background blur

• PF63: Relaxed casual stance for everyday street look

• PF64: Graceful full-body silhouette in flowing attire

• PF65: Quiet reflective pose looking slightly downward

• PF66: Medium close-up with warm natural lighting

• PF67: Standing in open field or hillside with wide view

• PF68: Seated comfortably in cozy reading corner

• PF69: Softly framed shoulder and hair strands in breeze

• PF70: Clean commercial lookbook framing and stance

• PF71: Calm centered upper-body portrait with soft light

• PF72: Relaxed outdoor stance with natural depth separation

• PF73: Graceful seated posture in traditional attire

• PF74: Harmonious full-body composition and balance

• PF75: Balanced PF-series preset

PF76 - PF100: Portrait Framing, Posture, Expressions & Styling

• PF76: Soft golden-hour full-body portrait framing

• PF77: Crisp medium portrait with natural expression

• PF78: Calm standing pose in minimalist interior

• PF79: Gentle over-the-shoulder look in soft evening light

• PF80: Relaxed seated pose on patio or terrace

• PF81: Softly lit head-and-shoulders framing with clean tone

• PF82: Natural full-length walk with effortless movement

• PF83: Crisp studio framing with balanced edge space

• PF84: Quiet reflective upper-body portrait by window

• PF85: Graceful festive full-body stance and drape

• PF86: Softly diffused portrait framing with calm mood

• PF87: Relaxed everyday pose with authentic energy

• PF88: Crisp sharp focus on face and attire details

• PF89: Serene outdoor full-body framing in soft light

• PF90: Warm welcoming medium portrait with soft smile

• PF91: Clean modern framing with natural proportions

• PF92: Calm poised full-body portrait in clean space

• PF93: Softly blurred background with clear subject framing

• PF94: Balanced indoor-outdoor portrait framing preset

• PF95: Crisp editorial lookbook framing and balance

• PF96: Serene natural portrait framing with soft light

• PF97: Clean reliable everyday PF-series framing

• PF98: Refined modern portrait framing preset

• PF99: Balanced all-purpose PF-code preset

• PF100: Custom / special PF-series preset

NET SHEER SAREE – COMPLETE CODE BOOK

1. SAREE FABRIC CODES

NS1 – Soft sheer net saree
NS2 – Fine transparent net
NS3 – Organza net saree
NS4 – Soft tulle net
NS5 – Embroidered net
NS6 – Floral net
NS7 – Sequin net
NS8 – Crystal net
NS9 – Lace net
NS10 – Premium designer net

2. SAREE TRANSPARENCY CODESns, , 

TR1 – Light sheer appearance
TR2 – Semi-sheer appearance
TR3 – Layered sheer fabric
TR4 – Fine transparent outer layer
TR5 – Double-layer net
TR6 – Embroidered sheer fabric
TR7 – Fully lined saree
TR8 – Sheer pallu with lined body

3. SAREE COLOUR CODES

CL1 – Pink
CL2 – Lavender
CL3 – Peach
CL4 – Cream
CL5 – Maroon
CL6 – Green
CL7 – Black
CL8 – White
CL9 – Wine
CL10 – Yellow
CL11 – Orange
CL12 – Mint
CL13 – Rose gold
CL14 – Multi-colour

4. BLOUSE DESIGN CODES

BL1 – Round neck blouse
BL2 – V-neck blouse
BL3 – Square neck blouse
BL4 – Sweetheart neckline
BL5 – High neck blouse
BL6 – Boat neck blouse
BL7 – Elbow sleeve blouse
BL8 – Short sleeve blouse
BL9 – Full sleeve blouse
BL10 – Back-button blouse
BL11 – Embroidered blouse
BL12 – Lace blouse
BL13 – Padded blouse
BL14 – Traditional blouse

5. BLOUSE BACK DESIGN

BK1 – Round back
BK2 – Deep U-back
BK3 – Square back
BK4 – Keyhole back
BK5 – Tie-back design
BK6 – Button-back design
BK7 – Embroidered back
BK8 – Full covered back

6. PETTICOAT CODES

PT1 – Matching satin petticoat
PT2 – Cotton petticoat
PT3 – Silk petticoat
PT4 – Matching underskirt
PT5 – Pleated petticoat
PT6 – Traditional long petticoat

7. PALLU DESIGN CODES

PA1 – Shoulder pallu
PA2 – Front draped pallu
PA3 – Long flowing pallu
PA4 – Pleated pallu
PA5 – Open pallu
PA6 – Back-flowing pallu
PA7 – Embroidered pallu
PA8 – Lace border pallu
PA9 – Floor-length pallu
PA10 – Shoulder-pin pallu

8. SAREE BORDER CODES

BR1 – Thin border
BR2 – Broad border
BR3 – Golden border
BR4 – Silver border
BR5 – Lace border
BR6 – Floral border
BR7 – Sequin border
BR8 – No border

9. JEWELLERY CODES

JW1 – Traditional gold jewellery
JW2 – Pearl jewellery
JW3 – Diamond-style jewellery
JW4 – Temple jewellery
JW5 – Simple necklace
JW6 – Earrings only
JW7 – Bangles
JW8 – Waist belt

10. HAIRSTYLE CODES

HA1 – Open straight hair
HA2 – Loose curls
HA3 – Low bun
HA4 – High bun
HA5 – Traditional braid
HA6 – Side braid
HA7 – Ponytail
HA8 – Half-up hairstyle

11. POSE CODES

PO1 – Beautiful standing pose
PO2 – Front view
PO3 – Side view
PO4 – Back view
PO5 – Walking pose
PO6 – Looking over shoulder
PO7 – Sitting pose
PO8 – Mirror pose
PO9 – Saree pallu holding pose
PO10 – Full-body pose

12. PHOTOGRAPHY CODES

PH1 – DSLR photorealistic
PH2 – 85mm portrait
PH3 – 50mm full-body
PH4 – Natural daylight
PH5 – Cinematic lighting
PH6 – Indoor photography
PH7 – Studio photography
PH8 – 8K detailed texture
PH9 – Realistic skin texture

13. BACKGROUND CODES

BG1 – Middle-class Indian bedroom
BG2 – Traditional Indian home
BG3 – Modern bedroom
BG4 – Plain studio
BG5 – Garden
BG6 – Balcony
BG7 – Living room
BG8 – Bathroom mirror setting

14. QUALITY & SAFETY CODES

Q1 – High-resolution image
Q2 – No watermark
Q3 – No blur
Q4 – Realistic fabric folds
Q5 – Natural skin texture
Q6 – Fully covered outfit
Q7 – No nudity
Q8 – No sexual content

COMPLETE CODE EXAMPLE

NS5 + TR8 + CL2 + BL11 + BK8 + PT1 + PA3 + BR5 + JW2 + HA3 + PO1 + PH1 + PH8 + BG1 + Q6 + Q7

Meaning: Lavender embroidered sheer net saree, lined saree body, elegant embroidered blouse, matching petticoat, flowing pallu, lace border, pearl jewellery, low bun, beautiful standing pose, realistic Indian bedroom photography, fully covered outfit.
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
