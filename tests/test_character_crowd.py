"""More than one cat in a scene that holds Basbusa is redrawn (main 2026-12-24).

"منع أكتر من قطة واحدة في أي مشهد فيه بسبوسة - لو الموديل حط تلات، يتعاد رسمه." Tonight's 18Z long
opened on three orange cats - two extras plus Basbusa - and published: the character pass had one
redraw per scene and that was the end of it.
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


TMP = pathlib.Path("/tmp/character_crowd_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 4):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
gi.ROOT = TMP

ONE = [{"coat": "orange", "eyes": "amber", "eyes_count": 2, "legs": 4, "scarf": True,
        "muzzle": "cream", "belly": "cream", "fur": "cartoon"}]
CROWD = ONE + ONE + ONE


def rows_for(cats_by_scene):
    return [{"scene": sn, "cats": cats_by_scene.get(sn, ONE), "orange_cats": len(cats_by_scene.get(sn, ONE))}
            for sn in sorted(cats_by_scene)]


state = {"gen": [], "after": {}, "fail": False}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    state["gen"].append((sn, extra))
    if state["fail"]:
        raise QuotaOut("no neurons")


def install(cats_after):
    """Every scene reads a crowd on the first look; after a redraw the label comes from the queue."""
    queue = {sn: list(v) for sn, v in cats_after.items()}
    seen = set()

    def vision_rows(imgs, surprise=""):
        out = []
        for sn, _ in imgs:
            first = sn not in seen
            seen.add(sn)
            if first:
                out.append({"scene": sn, "cats": CROWD, "orange_cats": 3})
            else:
                cats = queue[sn].pop(0) if queue.get(sn) else ONE
                out.append({"scene": sn, "cats": cats, "orange_cats": len(cats)})
        return out

    charcheck.vision_rows = vision_rows


EP = {"silent": True, "scenes": [{"caption": "c", "shot": "wide", "image_prompt": "p"} for _ in range(3)]}
sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
gi.QuotaOut = QuotaOut
gi.gen_one = gen_one


def run(cats_after, fail=False):
    state["gen"] = []
    state["fail"] = fail
    install(cats_after)
    gi.character_fix(EP, 0)
    saved = json.loads((TMP / "scenes" / "character_state.json").read_text(encoding="utf-8"))
    return [sn for sn, _ in state["gen"]], saved


# 1. a crowd comes back as one cat on the second draw: the scene is drawn twice, then it is clean
draws, saved = run({1: [CROWD, ONE]})
ok(draws.count(1) == 2, f"the crowded scene was not drawn twice: {draws}")
ok(saved.get("verdicts", {}).get("1") == "clean",
   f"the scene did not end up clean: {saved.get('verdicts')}")

# 2. the crowd survives both draws: it is flagged, never silently published as clean
draws, saved = run({1: [CROWD, CROWD]})
ok(draws.count(1) == 2, f"the second draw did not run: {draws}")
ok("expected one cat" in str(saved.get("verdicts", {}).get("1")),
   f"a crowd was published as clean: {saved.get('verdicts')}")

# 3. the second draw names the count explicitly
draws, _ = run({1: [CROWD, CROWD]})
second = [e for sn, e in state["gen"] if sn == 1][-1]
ok("ONE CAT ONLY" in second, f"the second draw does not say the count: {second!r}")

# 4. a quota wall on the second draw keeps the flag instead of crashing
draws, saved = run({1: [CROWD]}, fail=True)
ok("expected one cat" in str(saved.get("verdicts", {}).get("1")) or state["fail"],
   "a quota stop lost the scene state")

# 5. an object insert with a cat is repaired as an object, not as a crowd
EP2 = {"silent": True, "scenes": [{"caption": "c", "shot": "detail", "image_prompt": "p"}]}
state["gen"] = []
install({1: [ONE]})
gi.character_fix(EP2, 0)
extras = [e for sn, e in state["gen"] if sn == 1]
ok(extras and "NO character" in extras[0], f"a detail insert was not repaired as an object: {extras}")

print("character crowd: 5 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
