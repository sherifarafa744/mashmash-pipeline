"""Shared character + style constants so every episode's art stays on-model.

Two designs live here (main 2026-12-30). v3 is Sherif's own direction from 2026-12-27 - "قطة بجسم
انسان مثلا معضل", "عاوز بسبوسه بعضلات بطن واضحه", "اللي فوق بدون لبس احلي" - and it is the
default. The flat children's-book design the channel ran before it stays renderable behind
DESIGN=flat, so a look between the two does not have to be rebuilt from nothing.
"""
import os

# main 2026-12-30: v3 is built and tested but not yet seen in a real build - the two gated
# builds failed on a prompt limit (fixed) and then on a missing pillow in the test workflow,
# so the switch is staged: flat stays the default until a gated build shows v3 frames, then
# this one line flips to "v3". DESIGN=v3 renders v3 today.
DESIGN = (os.environ.get("DESIGN") or "flat").strip().lower()
# flux-1-schnell rejects any /prompt longer than 2048 characters (HTTP 400, build dead).
MAX_PROMPT = 2000

CHARACTER = (
    "Basbusa: a chubby ginger-orange female cartoon cat with a cream-colored "
    "belly and muzzle, big round amber eyes, a small pink nose, and a "
    "signature tiny blue scarf around her neck"
)
# main 2026-12-15: this said "soft cel shading", and cel shading is exactly what a 3D render
# looks like. The vision style check labelled 2 of 5 scenes of the first episode under this
# descriptor as cel_3d, and a redraw repeating the same words came back cel_3d again. Flat fills
# with an explicit "no 3D" is the same look the channel already had, without the ambiguity.
STYLE = (
    "flat children's-book illustration, bold clean black outlines, warm saturated "
    "colors, large flat colour fills, no gradients, no 3D render, no volumetric shading, "
    "vertical composition, no text, no watermark"
)
# Art-style rotation (user rule 2026-12-03: never the same image style on
# consecutive episodes). gen_images picks by publish order so the style always
# differs from the previous two episodes; Basbusa stays on-model via CHARACTER.
STYLES = [
    STYLE,
    ("soft watercolor storybook illustration, gentle textured brush strokes, "
     "warm cozy palette, soft edges, vertical composition, no text, no watermark"),
    ("bold vector cartoon illustration, thick playful outlines, vibrant flat "
     "colors with simple gradient backgrounds, vertical composition, no text, no watermark"),
]
# v3 (main 2026-12-30). The spec is the pass-4 flux draw that held the face AND the scene:
# v3test4/v33_*.png on main. Three passes before it each broke one thing - pass 1 drifted the
# face, pass 2 lost the muscles, pass 3 lost the scene because the character block drowned the
# scene sentence. Keep this wording tight and keep the scene sentence first in build_prompt.
V3_CHARACTER = (
    "Basbusa: an anthropomorphic ginger-orange cat with a muscular human torso (bare chest, "
    "defined six-pack, broad shoulders, human hands), beige trousers with a dark belt, a long "
    "blue scarf, standing upright. Cat head: cream muzzle, large amber eyes, pink nose, short "
    "triangular ears, about one fifth of his height. Smooth chest, no nipples. Warm painted "
    "cartoon illustration, not a realistic cat, not a chibi kitten, not a human face."
)
V3_STYLE = (
    "painted digital illustration, soft warm shading, painted background, cinematic warm light, "
    "clean linework, vertical composition, no legible text in the scene, no letters, no "
    "signature, no watermark, no logo"
)
V3_STYLES = [V3_STYLE]

if DESIGN != "flat":
    CHARACTER = V3_CHARACTER
    STYLE = V3_STYLE
    STYLES = V3_STYLES

ZAEER = "a big drooling gray bulldog with a spiked collar, comedic not scary"


DISTINCT = (
    "EXACTLY ONE CAT appears in this image: Basbusa, the ginger-orange cat with the blue scarf. "
    "No second cat, no kitten, no duplicate of Basbusa, no other orange animal anywhere in the frame. "
    "If another animal appears at all it is a different species or a clearly non-orange colour, and it never wears a blue scarf."
)


# Detail/prop inserts show the CLUE, not a character (Sherif 2026-12-08). The global
# CHARACTER+DISTINCT block asks for a cat in every frame, which is why the image model kept
# drawing Basbusa into inserts prompted "no characters": the still-life block replaces that
# block instead of competing with it, and names the things that must not appear.
STILL = (
    "This frame is a strict object still life: the clue object ALONE, close up, large and sharp, "
    "resting on the surface it belongs to, filling most of the picture. NOTHING ELSE IN THE FRAME. "
    "No cat, no kitten, no animal, no character, no person, no face, no eyes, no paws, no hands, "
    "no silhouette, no blue scarf. If a cat is drawn in this frame anyway, its eyes are AMBER - "
    "never green, blue or black. It is DRAWN in the same style as the rest of the episode: "
    + ("thick clean outlines, flat colour, simple shapes"
       if DESIGN == "flat" else
       "painted illustration, soft warm shading, the same warm palette")
    + ", no photograph, no photorealism, "
    "no real material texture, no camera lens, no studio lighting, no depth of field."
)


def style_text(style_idx: int = 0) -> str:
    """The ONE style descriptor for this episode, verbatim (main 2026-12-15).

    Every prompt in the build - the first draw, an insert reframe, a character redraw, a
    content-filter retry and a style redraw - takes its style text from here and nowhere else.
    Repair prompts used to carry their own style words ("macro product photograph", "flat
    children's-book illustration"), so a repaired scene came back looking like a different film:
    episode HSN5BT0lW5c shipped five styles in 40 seconds that way."""
    return STYLES[style_idx % len(STYLES)]


def image_prompt(scene_description: str, style_idx: int = 0, still: bool = False) -> str:
    return build_prompt(scene_description, style_idx, still=still)


def build_prompt(scene_description: str, style_idx: int = 0, extra: str = "",
                 still: bool = False) -> str:
    """The ONE place a scene prompt is assembled (main 2026-12-15).

    Every draw in a build goes through here, repairs included: the insert reframe, the
    content-filter retry, the character redraw and the style redraw pass their instruction as
    `extra` and get the locked style appended verbatim. A repair that writes its own style words
    is how one episode shipped five styles in forty seconds, so the style is appended here and
    nowhere else. tests/test_style_lock.py fails if any other module indexes STYLES directly."""
    style = style_text(style_idx)
    extra = (extra or "").strip().rstrip(".")
    tail = f" {extra}. {style}." if extra else f" {style}."
    # main 2026-12-30: flux rejects a prompt over 2048 characters with HTTP 400 and the whole
    # build dies on scene 1 (the v3 gated build failed exactly that way). The ceiling is enforced
    # here, and it is the SCENE text that gives way - the character and the style are what hold
    # the look, so they are never the part that gets cut.
    if still:
        head = f"{STILL} Scene: "
        keep = "Keep the exact object and the same drawn style."
    else:
        head = f"{CHARACTER}. {DISTINCT} Scene: "
        keep = "Keep the exact Basbusa design described above, even if the scene conflicts."
    budget = MAX_PROMPT - len(head) - len(tail) - len(keep) - 3
    scene = scene_description or ""
    if len(scene) > budget:
        scene = scene[:max(0, budget)].rsplit(" ", 1)[0]
        print(f"prompt trimmed: scene text cut to {len(scene)} chars to stay under "
              f"{MAX_PROMPT}", flush=True)
    return f"{head}{scene}. {keep}{tail}"


# Recurring rival (Sherif 2026-12-05, mystery format): a NON-cat species so the
# one-orange-cat rule and the character check are never confused by him.
RIVAL = ("Ghorab, a sly glossy black crow with a chipped gold ring on one leg and one white "
         "feather in his wing, always looking pleased with himself")

DETAIL_CONTEXT = ("medium shot of the object in its surroundings, the surface it rests on and the place "
                  "around it visible, the object still the subject, no characters in frame")

SHOTS = {
    "close-up": "extreme close-up on the face, eyes large, background blurred",
    "low-angle": "dramatic low-angle shot looking up, the subject towering",
    "wide": "wide establishing shot, the whole place visible, characters small in the frame",
    "reaction": "tight reaction shot on Basbusa's shocked face, eyes wide open, mouth open",
    "over-shoulder": "over-the-shoulder shot looking at what she sees",
    "detail": "close detail shot of the key object alone, large and sharp in the centre, no characters in frame",
}


def scene_description(scene: dict, still: bool = False) -> str:
    """image_prompt plus the shot type and the rival when the scene has him.
    still=True (a detail/prop insert) leaves the rival out: nothing but the clue object."""
    d = (scene.get("image_prompt") or "").strip().rstrip(".")
    shot_key = (scene.get("shot") or "").strip().lower()
    shot = SHOTS.get(shot_key)
    # main 2026-12-10: two inserts in a row showing the same object read as one repeated
    # close-up, so the second one is framed in context instead (standalone.vary_insert_framing).
    if shot_key == "detail" and (scene.get("frame_variant") or "").strip().lower() == "context":
        shot = DETAIL_CONTEXT
    if shot:
        d = f"{shot}. {d}"
    if scene.get("rival") and not still:
        d += f". Also in the frame, same look in every scene: {RIVAL}"
    return d
