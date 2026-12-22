"""A Short is never fewer than six pieces, and a set of scenes has to look different.

From Sherif's review of 803PEr-xRlI on 2026-12-21: five scenes in 17.8 seconds read as two
pictures, and the art style changed three or four times in the same clip. He asked for at least
six shots, one consistent style, and said more shots matter more if the two cannot both be done.

Two of the three levers are deterministic and cost nothing: the assembler cuts the same stills
sooner (no extra image, nothing that can delay a slot), and the script is asked for framing and
picture variety. The third - the style - is measured on a palette histogram, because flatness and
colour count both passed a set whose reviewer saw three renderings.

Run: python3 tests/test_shot_floor.py
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import assemble as a  # noqa: E402
import consistency as c  # noqa: E402
import standalone as st  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the floor exists and a Short reaches it
ok(a.MIN_SHOTS == 6, f"the Short floor is {a.MIN_SHOTS}, not 6")
ks = a.piece_counts([2.0, 2.0, 2.0, 2.0, 2.0], [False] * 5)
ok(sum(ks) >= 6, f"five 2s scenes were cut into {sum(ks)} pieces")
ok(len(ks) == 5, f"the top-up changed the number of scenes: {ks}")

# 2. the top-up prefers the longest scene, and never splits a held beat
#    (five scenes already reach the floor on their own, so the top-up is tested on three)
ks = a.piece_counts([2.0, 3.5, 2.0], [False] * 3)
ok(sum(ks) >= 6, f"three scenes were cut into {sum(ks)} pieces")
ok(ks[1] == 3, f"the longest scene was not the one cut further: {ks}")
ks = a.piece_counts([3.2, 2.0, 2.0], [False, True, False])
ok(sum(ks) >= 6, f"the floor was not reached around a held scene: {ks}")
ok(ks[1] == 1, f"a held scene was split by the top-up: {ks}")

# 3. the long still has one piece plan per scene, with no piece over two seconds.
ds = [2.0, 6.3, 8.8]
ks = a.piece_counts(ds, [False, True, True], long_slot=True)
ok(len(ks) == len(ds) and max(d / k for d, k in zip(ds, ks)) < 2.0,
   f"the long slot keeps a piece longer than two seconds: {ks}")

# 4. framing variety is asked for, softly
same = [{"shot": "wide", "image_prompt": "a cat stands in a long mirror hall with a lamp above her"} for _ in range(5)]
probs = st.variety_problems(same)
ok(any("different shots" in p for p in probs), f"five identical framings were accepted: {probs}")
ok(any("nearly the same picture" in p for p in probs), f"five identical pictures were accepted: {probs}")
ok(all("(soft)" in p for p in probs), f"a variety problem is not soft: {probs}")

varied = [
    {"shot": "wide", "image_prompt": "a cat stands in a long mirror hall, a lamp glowing above her"},
    {"shot": "close-up", "image_prompt": "her face fills the frame, eyes wide, a crack in the mirror"},
    {"shot": "detail", "image_prompt": "the broken frame alone on the floor, dust in the light"},
    {"shot": "low-angle", "image_prompt": "the crow on a high beam looking down at her"},
    {"shot": "reaction", "image_prompt": "she gasps at a doorway that leads back to the same hall"},
]
ok(st.variety_problems(varied) == [], f"a varied set was flagged: {st.variety_problems(varied)}")

# 5. the palette histogram is a real measurement
from PIL import Image
import tempfile, pathlib  # noqa: E402

tmp = tempfile.mkdtemp()
try:
    def blocks(path, base, accent, flip=False):
        im = Image.new("RGB", (256, 256), base)
        for i in range(6):
            x = 20 + i * 34
            box = [x, 30 + i * 30, x + 26, 240 - i * 12]
            if flip:
                box = [256 - box[2], box[1], 256 - box[0], box[3]]
            im.paste(Image.new("RGB", (box[2] - box[0], box[3] - box[1]), accent), (box[0], box[1]))
        im.save(path)

    warm = [pathlib.Path(os.path.join(tmp, f"w{i}.png")) for i in range(3)]
    cold = pathlib.Path(os.path.join(tmp, "c.png"))
    for i, p in enumerate(warm):
        blocks(p, (200, 150, 60), (240, 210, 120))
    blocks(cold, (40, 70, 160), (90, 130, 220))

    r_warm = c.stats(warm[0])
    ok(isinstance(r_warm.get("hist"), list) and len(r_warm["hist"]) == 64,
       f"the histogram is not 64 bins: {type(r_warm.get('hist'))}")
    ok(abs(sum(r_warm["hist"]) - 1.0) < 0.05, f"the histogram is not normalised: {sum(r_warm['hist'])}")
    d_warm = sum(abs(r_warm["hist"][i] - c.stats(warm[1])["hist"][i]) for i in range(64))
    d_cold = sum(abs(r_warm["hist"][i] - c.stats(cold)["hist"][i]) for i in range(64))
    ok(d_cold > d_warm * 2, f"the palette does not separate warm from cold: {d_warm:.3f} vs {d_cold:.3f}")

    rows = {1: c.stats(warm[0]), 2: c.stats(warm[1]), 3: c.stats(warm[2]), 4: c.stats(cold)}
    shots = {1: "wide", 2: "close-up", 3: "reaction", 4: "low-angle"}
    flagged = c.numeric_outliers(rows, shots)
    ok(4 in flagged, f"the scene in another palette was not flagged: {flagged}")
    ok(1 not in flagged and 2 not in flagged and 3 not in flagged,
       f"a scene in the set's own palette was flagged: {flagged}")

    rows_same = {1: c.stats(warm[0]), 2: c.stats(warm[1]), 3: c.stats(warm[2]),
                 4: c.stats(warm[0]), 5: c.stats(warm[1])}
    ok(c.numeric_outliers(rows_same, {n: "wide" for n in rows_same}) == [],
       "a uniform set was flagged")
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print(f"{len(fails)} shot-floor assertion(s) failed")
    raise SystemExit(1)
print("shot floor: a Short reaches six pieces, the script is asked for variety, the palette is measured")
