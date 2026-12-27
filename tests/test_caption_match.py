"""A caption may name only what its final frame shows (main 2026-12-24).

The 2026-12-24 09Z Short published with "الغراب يطير بأجنحة ورقية ماسك السندوتش في منقاره" over a
close-up of Basbusa's face: the caption review compares the caption to the image_prompt, and the
prompt did name the crow. This covers the check against the frame that ships - rewrite the silent
caption, redraw the narrated slot's frame, flag whatever is left - with the vision call stubbed.
"""
import json
import os
import pathlib
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import capmatch  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


def build(scenes, root):
    (root / "scenes").mkdir(parents=True, exist_ok=True)
    for i in range(1, len(scenes) + 1):
        (root / "scenes" / f"scene{i}.png").write_bytes(b"png")
    return {"scenes": scenes}


def run(ep, rows_seq, *, speaking=False, rewrite=None, root=None):
    """Drive fix() with a scripted vision call, a scripted rewrite and a counted redraw."""
    seq = list(rows_seq)
    calls = {"redraw": [], "rewrite": []}
    capmatch.ROOT = root
    capmatch.STATE = root / "scenes" / "caption_match_state.json"
    capmatch._rows = lambda imgs, scenes: (seq.pop(0) if seq else [])
    capmatch._text_call = lambda user: (rewrite(user) if rewrite else "not json")
    capmatch._redraw = lambda sn, e, s, extra: calls["redraw"].append((sn, extra))
    sys.modules["mode"] = types.SimpleNamespace(is_speaking=lambda: speaking)
    state = capmatch.fix(ep, 0)
    return state, calls


# 1. a caption that names only what its frame shows is left alone
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "بسبوسة شافت الريشة في الدرج"}], root)
state, calls = run(ep, [[{"scene": 1, "named": ["ريشة"], "missing": [], "shows": "a feather"}]], root=root)
ok(state.get("rewritten") == [] and state.get("redrawn") == [] and not calls["redraw"],
   f"a clean caption was repaired: {state} {calls}")
ok(ep["scenes"][0]["caption"] == "بسبوسة شافت الريشة في الدرج", "a clean caption was rewritten")

# 2. silent slot: the caption is rewritten to describe the frame that shipped
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "الغراب يطير بأجنحة ورقية ماسك السندوتش في منقاره"}], root)
rows = [[{"scene": 1, "named": ["الغراب", "السندوتش"], "missing": ["الغراب"], "shows": "Basbusa's shocked face"}],
        [{"scene": 1, "named": ["بسبوسة"], "missing": [], "shows": "Basbusa's shocked face"}]]
state, calls = run(ep, rows, root=root,
                   rewrite=lambda user: json.dumps({"caption": "بسبوسة فتحت عينيها من الخضة",
                                                    "caption_en": "Basbusa's eyes went wide"}))
ok(state.get("rewritten") == [1], f"the silent caption was not rewritten: {state}")
ok(ep["scenes"][0]["caption"] == "بسبوسة فتحت عينيها من الخضة", "the rewritten caption did not land")
ok(ep["scenes"][0]["caption_en"] == "Basbusa's eyes went wide", "the English line did not land")
saved = json.loads((root / "episode.json").read_text(encoding="utf-8"))
ok(saved["scenes"][0]["caption"] == "بسبوسة فتحت عينيها من الخضة",
   "the rewrite never reached episode.json, so assemble.py would burn the old line")
ok(saved["scenes"][0].get("narration") in (None, "بسبوسة فتحت عينيها من الخضة"),
   "a stale narration line was left on disk")
ok(not calls["redraw"], f"the frame was redrawn although the caption could be re-cut: {calls}")
ok(state.get("still_off") == [], f"a repaired scene stayed flagged: {state}")

# 3. silent slot, the rewrite is not a whole sentence: the frame moves instead
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "الغراب يطير بأجنحة ورقية ماسك السندوتش في منقاره"}], root)
rows = [[{"scene": 1, "named": ["الغراب"], "missing": ["الغراب"], "shows": "Basbusa's face"}],
        [{"scene": 1, "named": ["الغراب"], "missing": ["الغراب"], "shows": "Basbusa's face"}]]
state, calls = run(ep, rows, root=root, rewrite=lambda user: json.dumps({"caption": "الغراب"}))
ok([sn for sn, _ in calls["redraw"]] == [1], f"no redraw after an unusable rewrite: {calls}")
ok("الغراب" in calls["redraw"][0][1], f"the redraw does not name the subject: {calls['redraw']}")
ok(state.get("still_off") == [1], f"a scene that still lies was not flagged: {state}")

# 4. narrated slot: the caption is the recorded voice, so it is never rewritten - the frame moves
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "الغراب يطير بالسندوتش"}], root)
rows = [[{"scene": 1, "named": ["الغراب"], "missing": ["الغراب"], "shows": "Basbusa's face"}],
        [{"scene": 1, "named": ["الغراب"], "missing": [], "shows": "the crow flying"}]] 
state, calls = run(ep, rows, speaking=True, root=root,
                   rewrite=lambda user: (_ for _ in ()).throw(AssertionError("rewrote the voice")))
ok(ep["scenes"][0]["caption"] == "الغراب يطير بالسندوتش", "the narrated line was rewritten")
ok([sn for sn, _ in calls["redraw"]] == [1], f"the narrated frame did not move: {calls}")
ok(state.get("still_off") == [], f"the redrawn frame stayed flagged: {state}")

# 4b. an object insert is never redrawn for its caption: the redraw would invent a character in a
# shot that has none to hold on to (tonight's key insert came back with a grey green-eyed cat)
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "مفتاح الفرن الحديدي الصدئ يتوهج وسط الجمر", "shot": "detail"}], root)
rows = [[{"scene": 1, "named": ["المفتاح"], "missing": ["المفتاح"], "shows": "a key in embers"}]]
state, calls = run(ep, rows, speaking=True, root=root,
                   rewrite=lambda user: (_ for _ in ()).throw(AssertionError("rewrote the voice")))
ok(not calls["redraw"], f"an object insert was redrawn for its caption: {calls}")
ok(state.get("still_off") == [1], f"an object insert that still lies was not flagged: {state}")

# 4c. a frame redraw carries the character lock with it
ok("one cat only" in capmatch.REDRAW.lower() and "blue scarf" in capmatch.REDRAW.lower(),
   "the caption redraw does not lock the character")
ok("{things}" in capmatch.REDRAW, "the redraw text lost its subject placeholder")

# 5. the redraw budget is bounded, like the style and character passes
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "جملة كاملة عن حاجة مش موجودة"} for _ in range(5)], root)
rows = [[{"scene": i, "named": ["حاجة"], "missing": ["حاجة"], "shows": "something else"} for i in range(1, 6)],
        [{"scene": i, "named": ["حاجة"], "missing": ["حاجة"], "shows": "something else"} for i in (1, 2)]]
state, calls = run(ep, rows, speaking=True, root=root)
ok(len(calls["redraw"]) == capmatch.MAX_REDRAW, f"the redraw budget was not held: {calls}")
ok(state.get("still_off") == [1, 2], f"the flagged scenes are wrong: {state}")

# 6. an outage never costs the slot and never raises
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "بسبوسة شافت الريشة في الدرج"}], root)
state, calls = run(ep, [None], root=root)
ok(state.get("unavailable") is True, f"an outage was not reported as unavailable: {state}")
ok(not calls["redraw"], "an outage caused a redraw")

# 7. a scene with no caption is not sent to the vision call at all
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": ""}, {"caption": "بسبوسة شافت الريشة في الدرج"}], root)
seen = {}
capmatch.ROOT = root
capmatch.STATE = root / "scenes" / "caption_match_state.json"
capmatch._rows = lambda imgs, scenes: seen.setdefault("imgs", [sn for sn, _ in imgs]) and []
capmatch._text_call = lambda user: "not json"
capmatch._redraw = lambda *a, **k: None
sys.modules["mode"] = types.SimpleNamespace(is_speaking=lambda: False)
capmatch.fix(ep, 0)
# main 2026-12-26: every scene with an image is read now, so the coverage step has its frame
# description; a scene with no caption is read for what it shows, not for a caption to match.
ok(seen.get("imgs") == [1, 2], f"the captionless scene was skipped: {seen}")

# 8. the kill switch keeps the pass out of a build
os.environ["CAPTION_MATCH"] = "0"
root = pathlib.Path(tempfile.mkdtemp())
ep = build([{"caption": "الغراب يطير بالسندوتش"}], root)
capmatch.ROOT = root
capmatch._rows = lambda imgs, scenes: (_ for _ in ()).throw(AssertionError("ran with the switch off"))
ok(capmatch.fix(ep, 0).get("skipped") == "CAPTION_MATCH=0",
   "CAPTION_MATCH=0 did not disable the pass, or disabled it without recording why")
ok(json.loads(capmatch.STATE.read_text()).get("skipped") == "CAPTION_MATCH=0",
   "a disabled pass left no state - the review would read null and learn nothing")
os.environ.pop("CAPTION_MATCH")

print("caption match: 10 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
