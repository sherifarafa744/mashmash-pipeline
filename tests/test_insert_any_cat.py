"""A cat in a detail insert is a character, whatever colour it is (main 2026-12-25).

The 2026-12-25 09Z Short shipped its scene 4 insert as a grey green-eyed cat wearing the blue
scarf, and the log said "insert check: every detail insert shows the object alone": the insert
check counted `orange_cats`, and a grey cat is not an orange one. The object path therefore never
touched the frame. Any cat in an object still life is the defect the insert pass exists for.
"""
import json
import os
import pathlib
import shutil
import sys

os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import charcheck  # noqa: E402
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/insert_any_cat_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in (2, 4):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
gi.ROOT = TMP

GREY = {"coat": "grey", "eyes": "green", "scarf": True, "muzzle": "cream",
        "belly": "cream", "fur": "cartoon"}
ORANGE = {"coat": "orange", "eyes": "amber", "scarf": True, "muzzle": "cream",
          "belly": "cream", "fur": "cartoon"}
SHOTS = {1: "wide", 2: "detail", 3: "detail", 4: "detail", 5: "low-angle"}


def stub(rows):
    charcheck.vision_rows = lambda imgs, surprise="": [
        r for r in rows if any(sn == r["scene"] for sn, _ in imgs)]


# 1. a grey cat in an insert is a character in an object frame
stub([{"scene": 2, "cats": [GREY], "orange_cats": 0, "people_or_hands": 0},
      {"scene": 4, "cats": [], "orange_cats": 0, "people_or_hands": 0}])
ok(gi._inserts_with_a_character_or_person(SHOTS, [(2, TMP / "scenes" / "scene2.png")]) == [2],
   "a grey cat in a detail insert was read as a clean object still life")

# 2. the orange cat is still caught (the old behaviour did not regress)
stub([{"scene": 2, "cats": [ORANGE], "orange_cats": 1, "people_or_hands": 0}])
ok(gi._inserts_with_a_character_or_person(SHOTS, [(2, TMP / "scenes" / "scene2.png")]) == [2],
   "an orange cat in a detail insert is no longer caught")

# 3. a row that only carries orange_cats still works (older vision answers)
stub([{"scene": 4, "orange_cats": 1, "people_or_hands": 0}])
ok(gi._inserts_with_a_character_or_person(SHOTS, [(4, TMP / "scenes" / "scene4.png")]) == [4],
   "a row without a cats list stopped being read")

# 4. a clean insert stays clean, and a hand still counts
stub([{"scene": 2, "cats": [], "orange_cats": 0, "people_or_hands": 0},
      {"scene": 4, "cats": [], "orange_cats": 0, "people_or_hands": 1}])
ok(gi._inserts_with_a_character_or_person(
    SHOTS, [(2, TMP / "scenes" / "scene2.png"), (4, TMP / "scenes" / "scene4.png")]) == [4],
   "a clean insert was flagged, or a hand stopped being a defect")

# 5. no vision answer never invents a defect
stub([])
ok(gi._inserts_with_a_character_or_person(SHOTS, [(2, TMP / "scenes" / "scene2.png")]) is None,
   "an unavailable vision call was read as a clean set")

if fails:
    print(f"{len(fails)} insert-any-cat assertion(s) failed")
    raise SystemExit(1)
print("insert any cat: a cat of any colour is a character in an object insert")
