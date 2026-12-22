"""Shared character + style constants so every episode's art stays on-model."""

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
ZAEER = "a big drooling gray bulldog with a spiked collar, comedic not scary"


DISTINCT = (
    "EXACTLY ONE CAT appears in this image: Basbusa, the ginger-orange cat with the blue scarf. "
    "No second cat, no kitten, no duplicate of her, no other orange animal anywhere in the frame. "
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
    "no silhouette, no blue scarf. It is DRAWN, in the same cartoon style as the rest of the "
    "episode: thick clean outlines, flat colour, simple shapes, no photograph, no photorealism, "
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
    if still:
        return f"{STILL} Scene: {scene_description}. {style_text(style_idx)}."
    return f"{CHARACTER}. {DISTINCT} Scene: {scene_description}. {style_text(style_idx)}."


def build_prompt(scene_description: str, style_idx: int = 0, extra: str = "",
                 still: bool = False) -> str:
    """The ONE place a scene prompt is assembled (main 2026-12-15).

    Every draw in a build goes through here, repairs included: the insert reframe, the
    content-filter retry, the character redraw and the style redraw pass their instruction as
    `extra` and get the locked style appended verbatim. A repair that writes its own style words
    is how one episode shipped five styles in forty seconds, so the style is appended here and
    nowhere else. tests/test_style_lock.py fails if any other module indexes STYLES directly."""
    style = style_text(style_idx)
    head = f"{STILL} Scene: {scene_description}." if still else \
        f"{CHARACTER}. {DISTINCT} Scene: {scene_description}."
    extra = (extra or "").strip().rstrip(".")
    if extra:
        return f"{head} {extra}. {style}."
    return f"{head} {style}."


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
