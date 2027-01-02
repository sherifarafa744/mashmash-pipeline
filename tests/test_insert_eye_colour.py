"""A cat drawn into a detail insert has no eye colour to hold it (main 2027-01-02).

The 2027-01-02 18Z long, 2026-12-31 18Z and the night before all showed a green-eyed orange cat
at the same clue insert around 21s. A detail insert is prompted from the STILL block, which
carries no character block at all - so when flux ignores "no cat" and draws one, nothing in the
prompt says AMBER. The check reported only "a cat in an object insert", so the redraw instruction
never named the eyes either. This file holds the three places the colour is now stated.
"""
import json
import os
import pathlib
import shutil
import sys
import types

os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import charcheck  # noqa: E402
import character  # noqa: E402
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/insert_eye_colour_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 4):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
gi.ROOT = TMP

GREEN_CAT = {"coat": "orange", "eyes": "green", "eyes_count": 2, "legs": 4, "scarf": True,
             "muzzle": "cream", "belly": "cream", "fur": "cartoon"}
AMBER_CAT = dict(GREEN_CAT, eyes="amber")

state = {"gen": []}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    state["gen"].append((sn, extra))


def install(seq):
    q = {sn: list(v) for sn, v in seq.items()}

    def vision_rows(imgs, surprise=""):
        out = []
        for sn, _ in imgs:
            cats = q[sn].pop(0) if q.get(sn) else []
            out.append({"scene": sn, "cats": cats, "orange_cats": len(cats)})
        return out

    charcheck.vision_rows = vision_rows


EP = {"silent": True,
      "scenes": [{"caption": "c", "shot": "detail", "image_prompt": "p"} for _ in range(3)]}
sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
gi.QuotaOut = QuotaOut
gi.gen_one = gen_one


def run(seq):
    state["gen"] = []
    for i in range(1, 4):
        (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
    install(seq)
    gi.character_fix(EP, 0)
    saved = json.loads((TMP / "scenes" / "character_state.json").read_text(encoding="utf-8"))
    return [sn for sn, _ in state["gen"]], saved


# 1. the insert prompt itself states the eye colour
p = character.build_prompt("the bag on a tram seat", 0, still=True)
ok("AMBER" in p, "the detail-insert prompt does not state the eye colour")

# 2. a green-eyed cat in an insert: the verdict names the eyes, and the redraw names them back
draws, saved = run({2: [[GREEN_CAT], [GREEN_CAT], []]})
ok("eyes=green" in str(saved.get("second_redraw", {}).get("2")),
   f"the insert verdict does not name the eyes: {saved.get('second_redraw')}")
first = [e for sn, e in state["gen"] if sn == 2][0]
ok("AMBER" in first, f"the insert redraw does not state the eye colour: {first!r}")
ok(draws.count(2) >= 2, f"the green-eyed insert was not drawn again: {draws}")
second = [e for sn, e in state["gen"] if sn == 2][-1]
ok("AMBER" in second and "green" in second.lower(),
   f"the second insert draw does not name the eyes: {second!r}")

# 3. an amber-eyed cat in an insert is still only the object defect, not an eye one
draws, saved = run({2: [[AMBER_CAT], [AMBER_CAT], []]})
ok(saved.get("second_redraw", {}).get("2") == "detail: a cat in an object insert",
   f"an amber-eyed insert cat got an eye verdict: {saved.get('second_redraw')}")

# 4. a clean insert is never redrawn
draws, saved = run({})
ok(draws == [], f"a clean insert set was redrawn: {draws}")

print("insert eye colour: 7 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
