"""The cover never comes from a scene the character check called off-model (main 2026-12-27).

The 27 Dec 18Z long published with a cover taken from the scene flagged "off-model: eyes=green":
the video's amber-eyed kitten appeared on the channel with green eyes. A named character defect
now disqualifies the scene; a scene the check could not verify is still allowed, because
"unverified" is the normal state of a written-design build.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import gen_thumbnail as gt  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


SHOTS = {1: "wide", 2: "detail", 3: "over-shoulder", 4: "detail", 5: "close-up",
         6: "detail", 7: "reaction", 8: "reaction", 9: "low-angle", 10: "low-angle"}
EP = {"scenes": [{"shot": SHOTS[i]} for i in range(1, 11)]}

# the real state of the 27 Dec 18Z build: every scene carries a verdict, inserts read "detail"
VERDICTS = {1: "unverified: muzzle, belly, fur", 2: "detail", 3: "unverified: muzzle, belly, fur",
            4: "detail", 5: "unverified: muzzle, belly, fur", 6: "detail",
            7: "off-model: eyes=green", 8: "unverified: muzzle, belly, fur",
            9: "unverified: muzzle, belly, fur", 10: "unverified: muzzle, belly, fur"}


def run(preferred, verdicts, labels=None):
    gt._character_verdicts = lambda: verdicts
    gt._style_labels = lambda: (labels or {})
    return gt._thumbnail_scene(EP, preferred)


# 1. the off-model scene is never the pick, even when it is the only face shot
pick = run(7, VERDICTS)
ok(pick != 7, f"the cover came from the off-model scene ({pick})")

# 2. with a clean scene available it wins over an unverified face
pick = run(7, {**VERDICTS, 3: "clean"})
ok(pick == 3, f"a clean scene lost to a flagged one ({pick})")

# 3. every scene off-model: still returns a usable scene, no crash
pick = run(1, {i: "off-model: eyes=green" for i in range(1, 11)})
ok(1 <= pick <= 10, f"an all-off-model build produced no cover scene ({pick})")

# 4. a face shot beats a wide one among the allowed scenes
pick = run(1, VERDICTS)
ok(SHOTS.get(pick) in ("close-up", "reaction"),
   f"a wide scene beat an allowed face shot ({pick} is {SHOTS.get(pick)})")

# 5. an all-clean build still prefers a face over an object insert (main 2026-12-27)
pick = run(2, {i: "clean" for i in range(1, 11)})
ok(SHOTS.get(pick) in ("close-up", "reaction"),
   f"an insert scene beat a face on a clean build ({pick})")

if fails:
    print(f"{len(fails)} cover-gate assertion(s) failed")
    raise SystemExit(1)
print("cover gate: an off-model scene never becomes the cover")
