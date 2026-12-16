"""The art-style lock must survive future edits (main 2026-12-15).

Episode HSN5BT0lW5c shipped five styles in forty seconds because two REPAIR prompts carried
style words of their own: the content-filter retry asked for "flat children's-book illustration"
and the insert reframe asked for a "macro product photograph". Both were invisible in review and
neither failed a test. This file exists so the next edit cannot quietly reintroduce one.

Run: python3 tests/test_style_lock.py   (from the repo root; no network, no API keys)
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import os
# gen_images reads its credentials at import time; the check needs none of them.
os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")

import character  # noqa: E402
import gen_images  # noqa: E402

FAILS = []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)


# 1. Every prompt is assembled in one place, and that place appends the locked style verbatim.
for idx in range(len(character.STYLES)):
    style = character.style_text(idx)
    for still in (False, True):
        for extra in ("", "Basbusa is the only cat in this frame.", "Only the object, no characters."):
            p = character.build_prompt("a cat on a ferry", idx, extra=extra, still=still)
            ok(p.count(style) == 1,
               f"style {idx} still={still} extra={bool(extra)}: the locked style appears "
               f"{p.count(style)} times, not once")
            ok(p.rstrip().endswith(style + "."),
               f"style {idx} still={still} extra={bool(extra)}: the prompt does not END with the "
               "locked style, so a later instruction can override it")
            if not still:
                ok(p.count(character.CHARACTER) == 1,
                   f"style {idx}: the character descriptor does not appear exactly once")

# 2. build_prompt and image_prompt agree when there is nothing extra, so no caller gets a
#    differently shaped prompt by choosing the other door.
for idx in range(len(character.STYLES)):
    for still in (False, True):
        ok(character.build_prompt("a key on sand", idx, still=still) ==
           character.image_prompt("a key on sand", idx, still=still),
           f"build_prompt and image_prompt disagree for style {idx} still={still}")

# 3. No repair instruction may carry style words of its own. Every string constant gen_images
#    hands to a draw is checked; add a new one and it is covered automatically.
BANNED = ("photograph", "photo of", "watercolor", "vector cartoon", "cel shading",
          "3d render", "children's-book", "illustration style", "studio light", "depth of field")
for name in dir(gen_images):
    if name.isupper() and isinstance(getattr(gen_images, name), str):
        text = getattr(gen_images, name).lower()
        for word in BANNED:
            ok(word not in text,
               f"gen_images.{name} carries its own style words ({word!r}); pass the instruction "
               "and let build_prompt append the locked style")

# 4. Only character.py may index STYLES directly: anywhere else is a second style source.
for path in sorted((ROOT / "pipeline").glob("*.py")):
    if path.name == "character.py":
        continue
    src = path.read_text(encoding="utf-8")
    hits = re.findall(r"STYLES\[", src)
    ok(not hits, f"{path.name} indexes STYLES directly; call character.style_text() instead")

# 5. The draws all go through build_prompt.
gi = (ROOT / "pipeline" / "gen_images.py").read_text(encoding="utf-8")
ok("prompt = build_prompt(" in gi, "gen_images.gen_one no longer assembles its prompt with build_prompt")
ok("safe_prompt = build_prompt(" in gi,
   "the content-filter retry no longer assembles its prompt with build_prompt")

if FAILS:
    print(f"{len(FAILS)} style-lock failures")
    for f in FAILS:
        print("  FAIL:", f)
    sys.exit(1)
print("style lock holds: one style source, appended last, in every draw")

# 6. the numbers get a vote of their own (main 2026-12-16)
# Tonight's Aswan build scored {flat_cartoon: 10} from the labels while its own stats ranged
# flatness 0.03-0.45 and colour count 1384-7889. These are those numbers.
import consistency  # noqa: E402

_aswan = {
    1: {"flat": 0.03, "colours": 7889}, 2: {"flat": 0.09, "colours": 6339},
    3: {"flat": 0.22, "colours": 4726}, 4: {"flat": 0.45, "colours": 1384},
    5: {"flat": 0.12, "colours": 6322}, 6: {"flat": 0.19, "colours": 4460},
    7: {"flat": 0.22, "colours": 2961}, 8: {"flat": 0.26, "colours": 3888},
    9: {"flat": 0.05, "colours": 6880}, 10: {"flat": 0.11, "colours": 5940},
}
# The review put the drift at both ends - painted cat at 6.5 s, soft close-up at 21.5 s - so the
# rule must name both ends of this set and nothing in between.
ok(consistency.numeric_outliers(_aswan, {}) == [1, 4],
   f"the Aswan numbers do not name scenes 1 and 4: {consistency.numeric_outliers(_aswan, {})}")
_mild = {n: dict(r) for n, r in _aswan.items()}
_mild[2] = {"flat": 0.09, "colours": 6100}
ok(2 not in consistency.numeric_outliers(_mild, {}),
   "a scene 30% off the median colour count was flagged - the rule is too eager")
ok(consistency.numeric_outliers(_aswan, {4: "detail"}) == [],
   "a detail insert was flagged by the numeric vote - inserts are legitimately flatter")
_tight = {n: {"flat": 0.15 + 0.01 * (n % 3), "colours": 5000 + 100 * n} for n in range(1, 11)}
ok(consistency.numeric_outliers(_tight, {}) == [],
   f"a consistent set was flagged: {consistency.numeric_outliers(_tight, {})}")
ok(consistency.numeric_outliers({1: {"flat": 0.1, "colours": 5000}}, {}) == [],
   "fewer than four scenes should not produce an outlier")

