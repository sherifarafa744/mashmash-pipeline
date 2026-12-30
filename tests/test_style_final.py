"""The final art is style-checked after the character redraws, end card included (main 2026-12-23).

Today's 09Z Short read all five scenes as flat_cartoon at 05:03:06, the character pass then redrew
scenes 1, 4 and 5, and the redrawn last scene - the end card the comment question sits on - came
back a 3D render and published. The style pass had already run, so nothing looked at it again.
"""
import json, os, pathlib, shutil, sys, types

# main 2026-12-30: this test pins the flat design's own rules; v3 is the default
# now, so ask for flat explicitly instead of asserting it by accident.
os.environ.setdefault("DESIGN", "flat")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import stylecheck  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/style_final_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 6):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
(TMP / "scenes" / "character_state.json").write_text(json.dumps({"verdicts": {}, "redrawn": [1, 4, 5]}))
stylecheck.ROOT = TMP

state = {"gen": [], "after": {}, "fixed": "flat_cartoon"}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    state["gen"].append(sn)
    state["after"][sn] = state["fixed"]


sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
EP = {"silent": True, "scenes": [{"caption": f"c{i}", "image_prompt": f"p{i}"} for i in range(1, 6)]}


def rows_from(labels):
    def _rows(imgs):
        return [{"scene": sn, "style": state["after"].get(sn) or labels.get(sn)} for sn, _ in imgs]
    return _rows


# 1. the 3D end card is caught in the final art and redrawn once
state.update(gen=[], after={}, fixed="flat_cartoon")
stylecheck._rows = rows_from({1: "flat_cartoon", 4: "flat_cartoon", 5: "cel_3d"})
res = stylecheck.recheck_final(EP, 0)
# every scene is checked in the final art, not just the redrawn ones: the 18Z long had 3D
# frames in scenes 7 and 9 that the redrawn-only list would never have looked at
ok(res.get("checked") == [1, 2, 3, 4, 5], f"the whole set was not checked: {res}")
ok(res.get("redrawn") == [5], f"the end card was not redrawn: {res}")
ok(res.get("still_off") == [], f"a fixed end card stayed flagged: {res}")

# 2. a redraw that stays 3D is flagged, not hidden
state.update(gen=[], after={}, fixed="cel_3d")
stylecheck._rows = rows_from({1: "flat_cartoon", 4: "flat_cartoon", 5: "cel_3d"})
res = stylecheck.recheck_final(EP, 0)
ok(res.get("still_off") == [5], f"a 3D end card was not flagged: {res}")
saved = json.loads((TMP / "scenes" / "style_state.json").read_text())
ok(saved.get("final", {}).get("still_off") == [5], "the flag was not recorded for the review")

# 3. a clean set spends no redraw
state.update(gen=[], after={}, fixed="flat_cartoon")
stylecheck._rows = rows_from({1: "flat_cartoon", 4: "flat_cartoon", 5: "flat_cartoon"})
res = stylecheck.recheck_final(EP, 0)
ok(res.get("still_off") == [] and state["gen"] == [], f"a clean set was redrawn: {res}")

# 4. a vision outage is recorded as unchecked, never as a pass
stylecheck._rows = lambda imgs: None
res = stylecheck.recheck_final(EP, 0)
ok(res.get("unavailable") is True, f"an outage was reported as a pass: {res}")

# 4b. the reference is the style the episode is actually drawn in: a first pass that recorded
# flat_cartoon wins over a descriptor that spells out painterly (the 18Z long, 2026-12-23).
(TMP / "scenes" / "style_state.json").write_text(json.dumps({"reference": "flat_cartoon",
                                                             "counts": {"flat_cartoon": 10}}))
state.update(gen=[], after={}, fixed="flat_cartoon")
stylecheck._rows = rows_from({1: "flat_cartoon", 4: "flat_cartoon", 5: "cel_3d"})
res = stylecheck.recheck_final(EP, 1)  # style_idx 1 = painterly descriptor
# with the descriptor as the reference, the two flat scenes would be flagged as well
ok(res.get("redrawn") == [5], f"the flat set's own reference was not used: {res}")
ok(res.get("still_off") == [], f"the redraw was not accepted: {res}")

# 4c. in gen_images the recheck comes AFTER the character redraws, which is the whole point
gi_src = pathlib.Path(stylecheck.__file__).with_name("gen_images.py").read_text()
ok(gi_src.index("character_fix(ep, style_idx)") < gi_src.index("stylecheck.recheck_final(ep, style_idx)"),
   "the style recheck still runs before the character redraws")

# 5. main.py turns a still-off final result into the style flag the review reads
main_src = pathlib.Path(stylecheck.__file__).with_name("main.py").read_text()
ok('(_st.get("final") or {}).get("still_off")' in main_src,
   "main.py does not read the final style result")

if fails:
    print(f"{len(fails)} style assertion(s) failed")
    sys.exit(1)
print("style recheck: the final art, end card included, is checked after the redraws")
