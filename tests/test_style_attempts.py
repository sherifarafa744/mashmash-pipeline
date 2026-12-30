"""A scene outside the episode's style is redrawn twice before it passes with a flag (main 2026-12-24).

"عايز ضمان أقوى من الفلاج: نفس الـmodel/preset لكل مشاهد الحلقة، وأي مشهد خارج الأسلوب يتعاد رسمه
مرتين قبل ما يعدي بفلاج." One redraw was not enough: the 09Z Short came back 3D in the opening and
the end card while the middle read flat, and the style pass had already run its single repair.
"""
import json
import os
# main 2026-12-30: this test pins the flat design's own rules; v3 is the
# default now, so ask for flat explicitly instead of asserting it by accident.
os.environ.setdefault("DESIGN", "flat")
import pathlib
import shutil
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import stylecheck  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/style_attempts_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 6):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
stylecheck.ROOT = TMP

state = {"gen": [], "labels_after": [], "quota": False}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    if state["quota"]:
        raise QuotaOut("no neurons left")
    state["gen"].append(sn)


sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
EP = {"silent": True, "scenes": [{"caption": f"c{i}", "image_prompt": f"p{i}"} for i in range(1, 6)]}
(TMP / "episode.json").write_text(json.dumps(EP, ensure_ascii=False))


def rows_from(first):
    """First read: scene 1 off-style. After each redraw the label comes from labels_after."""
    seen = {"done": False}

    def _rows(imgs):
        out = []
        for sn, _ in imgs:
            if sn == 1 and not seen["done"]:
                out.append({"scene": sn, "style": first})
            elif sn == 1:
                out.append({"scene": sn, "style": state["labels_after"].pop(0)
                            if state["labels_after"] else "flat_cartoon"})
            else:
                out.append({"scene": sn, "style": "flat_cartoon"})
        if any(sn == 1 for sn, _ in imgs):
            seen["done"] = True
        return out
    return _rows


# 1. still off-style after the first redraw: it is redrawn a SECOND time before it is flagged
state.update(gen=[], labels_after=["cel_3d", "cel_3d"], quota=False)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.check_and_fix(EP, 0)
ok(state["gen"].count(1) == 2, f"the off-style scene was not redrawn twice: {state['gen']}")
ok(res.get("still_off") == [1], f"a scene that never came back was not flagged: {res}")
ok(res.get("redrawn") == [1], f"the redraw record is wrong: {res}")

# 2. fixed on the second attempt: two redraws, no flag
state.update(gen=[], labels_after=["cel_3d", "flat_cartoon"], quota=False)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.check_and_fix(EP, 0)
ok(state["gen"].count(1) == 2, f"the second attempt did not run: {state['gen']}")
ok(res.get("still_off") == [], f"a scene fixed on the second try stayed flagged: {res}")

# 3. fixed on the first attempt: only one redraw is spent
state.update(gen=[], labels_after=["flat_cartoon"], quota=False)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.check_and_fix(EP, 0)
ok(state["gen"].count(1) == 1, f"a fixed scene was redrawn again: {state['gen']}")

# 4. the image budget running out mid-repair is recorded, never raised
state.update(gen=[], labels_after=["cel_3d"], quota=True)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.check_and_fix(EP, 0)
ok("quota" in str(res.get("note", "")), f"a quota stop was not recorded: {res}")

# 5. the final-art recheck spends the same two attempts, end card included
state.update(gen=[], labels_after=["cel_3d", "cel_3d"], quota=False)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.recheck_final(EP, 0)
ok(state["gen"].count(1) == 2, f"the final-art pass did not retry: {state['gen']}")
ok(res.get("still_off") == [1], f"the final-art flag is wrong: {res}")

# 6. every scene is drawn with the same preset - the style words are not scene 1's alone
src = pathlib.Path(__file__).resolve().parent.parent / "pipeline" / "gen_images.py"
gi = src.read_text(encoding="utf-8")
ok("extra=_preset" in gi, "the draw loop does not pass the preset")
ok('extra=(_extra1 if i == 1 else "")' not in gi,
   "the style preset still goes to scene 1 only")
ok(gi.count("extra=_preset") == 1, "the preset is passed from more than one place")

# 7. the attempt count is recorded in the state, so it survives the truncated job log
state.update(gen=[], labels_after=["cel_3d", "cel_3d"], quota=False)
stylecheck._rows = rows_from("cel_3d")
res = stylecheck.check_and_fix(EP, 0)
ok(res.get("attempts") == {"1": 2}, f"the attempt count was not recorded: {res.get('attempts')}")

# 8. main 2026-12-25: a 3D frame never passes in an episode that is not drawn in 3D, even when it
#    is the majority. The 09Z Short was watercolor (idx 1) and came back {cel_3d: 3, flat: 2}.
LABELS = {1: "cel_3d", 2: "flat_cartoon", 3: "cel_3d", 4: "flat_cartoon", 5: "cel_3d"}


def rows_fixed(labels):
    def _rows(imgs):
        return [{"scene": sn, "style": labels.get(sn, "flat_cartoon")} for sn, _ in imgs]
    return _rows


state.update(gen=[], labels_after=[], quota=False)
stylecheck._rows = rows_fixed(LABELS)
res = stylecheck.check_and_fix(EP, 1)
ok(res.get("reference") == "painterly",
   f"the drift became the reference again: {res.get('reference')} ({res.get('reference_source')})")
ok(res.get("three_d") == [1, 3, 5], f"the 3D frames were not named: {res.get('three_d')}")
ok(1 in (res.get("redrawn") or []), f"a 3D frame was not redrawn: {res}")
ok(res.get("still_off") and set(res["still_off"]) <= {1, 3, 5},
   f"the frames that stayed 3D are not the flagged ones: {res.get('still_off')}")

# 9. the painterly preset names what NOT to draw, not only what to draw
ok("no cel shading" in gi and "no 3D render" in gi,
   "the painterly preset does not name the 3D failure mode")

print("style attempts: 9 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
