"""Shared character + style constants so every episode's art stays on-model."""

CHARACTER = (
    "Basbusa: a chubby ginger-orange female cartoon cat with a cream-colored "
    "belly and muzzle, big round amber eyes, a small pink nose, and a "
    "signature tiny blue scarf around her neck"
)
STYLE = (
    "flat children's-book illustration, bold clean outlines, warm saturated "
    "colors, soft cel shading, vertical composition, no text, no watermark"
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


def image_prompt(scene_description: str, style_idx: int = 0) -> str:
    return f"{CHARACTER}. {DISTINCT} Scene: {scene_description}. {STYLES[style_idx % len(STYLES)]}."


# Recurring rival (Sherif 2026-12-05, mystery format): a NON-cat species so the
# one-orange-cat rule and the character check are never confused by him.
RIVAL = ("Ghorab, a sly glossy black crow with a chipped gold ring on one leg and one white "
         "feather in his wing, always looking pleased with himself")

SHOTS = {
    "close-up": "extreme close-up on the face, eyes large, background blurred",
    "low-angle": "dramatic low-angle shot looking up, the subject towering",
    "wide": "wide establishing shot, the whole place visible, characters small in the frame",
    "reaction": "tight reaction shot on Basbusa's shocked face, eyes wide open, mouth open",
    "over-shoulder": "over-the-shoulder shot looking at what she sees",
    "detail": "close detail shot of the key object, large and sharp in the centre",
}


def scene_description(scene: dict) -> str:
    """image_prompt plus the shot type and the rival when the scene has him."""
    d = (scene.get("image_prompt") or "").strip().rstrip(".")
    shot = SHOTS.get((scene.get("shot") or "").strip().lower())
    if shot:
        d = f"{shot}. {d}"
    if scene.get("rival"):
        d += f". Also in the frame, same look in every scene: {RIVAL}"
    return d
