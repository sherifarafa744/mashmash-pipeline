"""The second character draw covers any named defect, and names it (main 2026-12-29).

"نفّذ توسيع المحاولة التانية لأي عيب مُسمّى (العيون وغيرها)، والتعليمات تسمّي العيب نفسه."
Tonight's 18Z long published scene 6 with green eyes while 0.97s, 13.0s and the cover were amber:
the one redraw had been spent and the second draw only ever ran for a cat count, so the defect was
reported and never repaired. The controls are unchanged: a failed draw restores the original, the
second draws are recorded for the report, and the slot is never delayed.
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
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/character_second_redraw_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 4):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
gi.ROOT = TMP

ONE = [{"coat": "orange", "eyes": "amber", "eyes_count": 2, "legs": 4, "scarf": True,
        "muzzle": "cream", "belly": "cream", "fur": "cartoon"}]
GREEN = [dict(ONE[0], eyes="green")]
THREE_EYES = [dict(ONE[0], eyes_count=3)]

state = {"gen": [], "fail_second": False}
counts = {}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    counts[sn] = counts.get(sn, 0) + 1
    state["gen"].append((sn, extra))
    if state["fail_second"] and counts[sn] >= 2:
        (TMP / "scenes" / f"scene{sn}.png").write_bytes(b"half-drawn")
        raise RuntimeError("model died mid-draw")


def install(seq):
    """seq[scene] = the cat list each successive look at that scene returns."""
    q = {sn: list(v) for sn, v in seq.items()}

    def vision_rows(imgs, surprise=""):
        out = []
        for sn, _ in imgs:
            cats = q[sn].pop(0) if q.get(sn) else ONE
            out.append({"scene": sn, "cats": cats, "orange_cats": len(cats)})
        return out

    charcheck.vision_rows = vision_rows


EP = {"silent": True,
      "scenes": [{"caption": "c", "shot": "wide", "image_prompt": "p"} for _ in range(3)]}
sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
gi.QuotaOut = QuotaOut
gi.gen_one = gen_one


def run(seq, fail_second=False):
    state["gen"] = []
    state["fail_second"] = fail_second
    counts.clear()
    for i in range(1, 4):
        (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
    install(seq)
    gi.character_fix(EP, 0)
    saved = json.loads((TMP / "scenes" / "character_state.json").read_text(encoding="utf-8"))
    return [sn for sn, _ in state["gen"]], saved


# 1. green eyes come back green on the one redraw, so the second draw runs and names the eyes
draws, saved = run({1: [GREEN, GREEN, ONE]})
ok(draws.count(1) == 2, f"the green-eyed scene was not drawn twice: {draws}")
second = [e for sn, e in state["gen"] if sn == 1][-1]
ok("AMBER" in second, f"the second draw does not name the eyes: {second!r}")
ok("green" in second.lower(), f"the second draw does not name what it saw: {second!r}")
ok(saved.get("verdicts", {}).get("1") == "clean",
   f"the repaired scene did not end up clean: {saved.get('verdicts')}")

# 2. the second draw is recorded for the report
ok(saved.get("second_redraw", {}).get("1") == "off-model: eyes=green",
   f"the second draw is not in the state file: {saved.get('second_redraw')}")
ok(1 in saved.get("redrawn", []), f"the redrawn scene is missing from redrawn: {saved.get('redrawn')}")

# 3. a failed second draw restores the original image and keeps the flag
draws, saved = run({1: [GREEN, GREEN, GREEN]}, fail_second=True)
ok((TMP / "scenes" / "scene1.png").read_bytes() == b"x",
   "a failed second draw did not restore the original image")
ok("eyes=green" in str(saved.get("verdicts", {}).get("1")),
   f"a failed second draw lost the flag: {saved.get('verdicts')}")

# 4. any named defect counts, not only a crowd: a three-eyed cat is drawn again too
draws, saved = run({2: [THREE_EYES, THREE_EYES, ONE]})
ok(draws.count(2) == 2, f"the three-eyed scene was not drawn twice: {draws}")
second = [e for sn, e in state["gen"] if sn == 2][-1]
ok("TWO eyes" in second, f"the second draw does not name the eye count: {second!r}")

# 5. the second draws stay capped, so a bad night cannot run the image quota dry
draws, saved = run({1: [GREEN, GREEN, GREEN], 2: [GREEN, GREEN, GREEN], 3: [GREEN, GREEN, GREEN]})
twice = sorted(sn for sn in (1, 2, 3) if draws.count(sn) >= 2)
ok(len(twice) == 2, f"the second draws are not capped at two scenes: {draws}")
ok(sorted(saved.get("second_redraw", {})) == ["1", "2"],
   f"the wrong scenes got the second draw: {saved.get('second_redraw')}")

# 6. a clean set is never drawn again
draws, saved = run({})
ok(draws == [], f"a clean set was redrawn: {draws}")

print("character second redraw: 9 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
